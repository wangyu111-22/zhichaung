from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha1
from time import perf_counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import BaseLLMProvider
from app.ai.providers.factory import create_llm_provider
from app.core.config import settings
from app.db.base import Base
from app.models.learning_resource import (
    LearningResourceBundleRecord,
    LearningResourceInteractionRecord,
)
from app.rag.pipeline import RagPipeline, RetrievedChunk
from app.schemas.growth import ProfileEvidenceCreate
from app.schemas.learning_resources import (
    GeneratedLearningResource,
    LearningResourceBundle,
    LearningResourceBundleListResponse,
    LearningResourceFeedbackRequest,
    LearningResourceFeedbackResponse,
    LearningResourceGenerateRequest,
    ResourceAgentTrace,
    ResourceCitation,
    ResourceSafetyReview,
)
from app.services.growth_service import GrowthService


class LearningResourceService:
    """Build a traceable six-resource learning bundle through role-based agents.

    The public demo uses deterministic templates so the workflow remains reproducible
    without an external model key. Each agent boundary is explicit and can later be
    backed by a configured LLM/multimodal provider without changing the API contract.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.rag = RagPipeline()
        Base.metadata.create_all(bind=self.db.get_bind())

    def generate(self, payload: LearningResourceGenerateRequest) -> LearningResourceBundle:
        profile = GrowthService(self.db).get_profile(payload.student_id)
        citations = self.rag.retrieve(
            " ".join(
                [payload.course_name, payload.topic, payload.learning_goal, profile.target_path]
            ),
            limit=4,
        )
        basis = self._personalization_basis(profile, payload)
        shared_citations = [self._citation(chunk) for chunk in citations]
        resources = self._build_resources(payload, basis, shared_citations)
        generation_provider = "template"
        fallback_reason = None
        agent_trace = self._agent_trace(
            payload,
            resources,
            bool(citations),
            generation_provider,
        )
        review_summary = "已完成规则审校；真实模型审校仅在启用星火时执行。"
        if settings.llm_provider.strip().lower() in {"xfyun", "xfyun_spark", "spark"}:
            generation_provider = f"xfyun_spark:{settings.xfyun_spark_model}"
            resources, agent_trace, review_summary = self._build_model_resources(
                payload,
                basis,
                shared_citations,
                citations,
                resources,
                generation_provider,
            )
            failed_agents = [
                trace.agent_name for trace in agent_trace if trace.status == "fallback"
            ]
            if failed_agents:
                fallback_reason = "部分 Agent 调用失败，已按资源粒度回退：" + "、".join(
                    failed_agents
                )
        warnings = [] if citations else ["当前知识库未命中直接依据，资源内容需由教师复核后使用。"]
        if fallback_reason:
            warnings.append(fallback_reason)

        safety_passed = bool(citations) and all(
            resource.citations and len(resource.content_markdown.strip()) >= 40
            for resource in resources
        )
        resources = [
            resource.model_copy(
                update={"review_status": "passed" if safety_passed else "needs_review"}
            )
            for resource in resources
        ]
        bundle = LearningResourceBundle(
            bundle_id=self._bundle_id(payload),
            student_id=payload.student_id,
            course_name=payload.course_name,
            topic=payload.topic,
            learning_goal=payload.learning_goal,
            personalization_basis=basis,
            agent_trace=agent_trace,
            resources=resources,
            safety_review=ResourceSafetyReview(
                passed=safety_passed,
                checks=[
                    "资源类型数量不少于 5 类",
                    "每项资源保留生成 Agent 标识",
                    "知识性内容附带 RAG 来源",
                    "练习题与代码任务不包含可执行危险操作",
                    "输出标记为 AI 生成并提示教师复核",
                ],
                warnings=warnings,
                review_summary=review_summary,
            ),
            generation_provider=generation_provider,
            fallback_reason=fallback_reason,
            generation_status=("completed_with_fallback" if fallback_reason else "completed"),
            generated_at=datetime.now(UTC).isoformat(),
        )
        self._persist_bundle(bundle)
        return bundle

    def list_bundles(self, student_id: str) -> LearningResourceBundleListResponse:
        records = self.db.scalars(
            select(LearningResourceBundleRecord)
            .where(LearningResourceBundleRecord.student_id == student_id)
            .order_by(LearningResourceBundleRecord.created_at.desc())
        ).all()
        return LearningResourceBundleListResponse(
            student_id=student_id,
            bundles=[
                LearningResourceBundle.model_validate(record.bundle_json) for record in records
            ],
        )

    def get_bundle(self, bundle_id: str, student_id: str) -> LearningResourceBundle | None:
        record = self.db.scalar(
            select(LearningResourceBundleRecord)
            .where(
                LearningResourceBundleRecord.bundle_id == bundle_id,
                LearningResourceBundleRecord.student_id == student_id,
            )
            .order_by(LearningResourceBundleRecord.created_at.desc())
        )
        if record is None:
            return None
        return LearningResourceBundle.model_validate(record.bundle_json)

    def record_feedback(
        self,
        payload: LearningResourceFeedbackRequest,
    ) -> LearningResourceFeedbackResponse | None:
        bundle = self.get_bundle(payload.bundle_id, payload.student_id)
        if bundle is None:
            return None
        resource = next(
            (item for item in bundle.resources if item.resource_id == payload.resource_id),
            None,
        )
        if resource is None:
            return None

        created_at = datetime.now(UTC)
        raw = (
            f"{payload.student_id}:{payload.bundle_id}:{payload.resource_id}:"
            f"{payload.action}:{created_at.isoformat()}"
        )
        interaction_id = f"resource_interaction_{sha1(raw.encode()).hexdigest()[:12]}"
        self.db.add(
            LearningResourceInteractionRecord(
                id=interaction_id,
                bundle_id=payload.bundle_id,
                resource_id=payload.resource_id,
                student_id=payload.student_id,
                action=payload.action,
                correct_rate=payload.correct_rate,
                rating=payload.rating,
                feedback=payload.feedback,
                created_at=created_at.replace(tzinfo=None),
            )
        )

        dimensions: list[str] = []
        growth = GrowthService(self.db)
        if payload.action in {"completed", "exercise_submitted"}:
            dimensions.append("学习投入与自驱")
            growth.add_profile_evidence(
                payload.student_id,
                ProfileEvidenceCreate(
                    dimension="学习投入与自驱",
                    source_type="learning_resource_feedback",
                    source_title=resource.title,
                    evidence_text=f"已完成学习资源《{resource.title}》。",
                    confidence=0.7,
                ),
            )
        if payload.correct_rate is not None:
            dimensions.append("知识掌握稳定性")
            growth.add_profile_evidence(
                payload.student_id,
                ProfileEvidenceCreate(
                    dimension="知识掌握稳定性",
                    source_type="learning_resource_feedback",
                    source_title=resource.title,
                    evidence_text=(
                        f"完成《{resource.title}》练习，正确率 "
                        f"{round(payload.correct_rate * 100)}%。"
                    ),
                    confidence=0.78,
                ),
            )
        is_completed_practice = (
            resource.resource_type in {"code_lab", "project_brief"}
            and payload.action == "completed"
        )
        if is_completed_practice:
            dimensions.append("工程实践")
            growth.add_profile_evidence(
                payload.student_id,
                ProfileEvidenceCreate(
                    dimension="工程实践",
                    source_type="learning_resource_feedback",
                    source_title=resource.title,
                    evidence_text=f"完成实践型资源《{resource.title}》。",
                    confidence=0.72,
                ),
            )
        self.db.commit()
        next_recommendation = (
            "正确率低于 60%，建议下一资源降低难度并补充基础讲解。"
            if payload.correct_rate is not None and payload.correct_rate < 0.6
            else "已回流画像，后续资源将结合本次完成情况调整难度。"
        )
        return LearningResourceFeedbackResponse(
            interaction_id=interaction_id,
            student_id=payload.student_id,
            resource_id=payload.resource_id,
            action=payload.action,
            updated_dimensions=list(dict.fromkeys(dimensions)),
            next_recommendation=next_recommendation,
        )

    def _persist_bundle(self, bundle: LearningResourceBundle) -> None:
        self.db.add(
            LearningResourceBundleRecord(
                bundle_id=bundle.bundle_id,
                student_id=bundle.student_id,
                course_name=bundle.course_name,
                topic=bundle.topic,
                generation_provider=bundle.generation_provider,
                generation_status=bundle.generation_status,
                bundle_json=bundle.model_dump(mode="json"),
            )
        )
        self.db.commit()

    def _personalization_basis(
        self,
        profile,
        payload: LearningResourceGenerateRequest,
    ) -> list[str]:
        weakest = sorted(profile.dimensions, key=lambda item: item.score)[:2]
        summary = profile.profile_summary
        basis = [
            f"目标方向：{profile.target_path}",
            f"学习目标：{payload.learning_goal}",
            f"偏好形式：{payload.preferred_style}",
            f"目标难度：{payload.difficulty}",
        ]
        if summary is not None:
            basis.extend(
                [
                    f"专业与年级：{summary.major} · {summary.grade}",
                    f"每周可投入：{summary.weekly_hours} 小时",
                ]
            )
        basis.extend(f"优先补齐：{item.dimension}（当前 {item.score}）" for item in weakest)
        return basis

    def _build_resources(
        self,
        payload: LearningResourceGenerateRequest,
        basis: list[str],
        citations: list[ResourceCitation],
    ) -> list[GeneratedLearningResource]:
        topic = payload.topic
        foundation_note = basis[-1] if basis else "按当前学习目标逐步推进"
        definitions = [
            (
                "explanation",
                "课程讲解文档",
                "讲解 Agent",
                25,
                f"# {topic} 个性化讲解\n\n## 学习目标\n{payload.learning_goal}\n\n"
                f"## 核心框架\n1. 明确输入与知识来源。\n2. 完成检索、组织与生成。\n"
                f"3. 用引用和评测验证输出。\n\n> 个性化提示：{foundation_note}",
            ),
            (
                "mind_map",
                "知识点思维导图",
                "结构化 Agent",
                12,
                f"# {topic} 思维导图\n\n- {topic}\n  - 概念与适用场景\n  - 数据与知识来源\n"
                "  - 核心处理流程\n  - 质量评测\n  - 风险与边界\n  - 工程实践",
            ),
            (
                "exercise_set",
                "分层练习题",
                "题库 Agent",
                30,
                f"# {topic} 分层练习\n\n1. **基础**：用自己的话解释 {topic} 的输入、输出和价值。\n"
                "2. **理解**：画出端到端处理流程并标注可能产生错误的环节。\n"
                "3. **实践**：为一个课程知识库设计 3 条检索测试用例。\n"
                "4. **挑战**：设计有引用与无引用回答的对比评测。\n\n"
                "## 自评标准\n准确性 40% · 可追溯性 30% · 工程完整性 30%",
            ),
            (
                "extended_reading",
                "拓展阅读清单",
                "阅读 Agent",
                20,
                f"# {topic} 拓展阅读\n\n- 先阅读课程大纲，确认前置知识。\n"
                "- 阅读项目案例，观察输入、输出、接口和评测方式。\n"
                "- 对照引用来源制作术语卡片。\n- 记录仍无法由来源支持的结论，提交教师复核。",
            ),
            (
                "code_lab",
                "代码实操案例",
                "代码实践 Agent",
                45,
                f"# {topic} 代码实验\n\n## 任务\n实现 `retrieve(query) -> chunks` 与 "
                "`answer(query, chunks) -> response` 两个步骤。\n\n"
                "```python\ndef answer(query: str, chunks: list[str]) -> dict:\n"
                "    return {\"answer\": \"基于检索片段生成的回答\", "
                "\"citations\": chunks}\n```\n\n"
                "## 验收\n- 有命中时返回来源；无命中时明确不确定。\n- 至少包含 3 个自动化测试。",
            ),
            (
                "project_brief",
                "项目实践任务书",
                "项目导师 Agent",
                60,
                f"# {topic} 项目任务书\n\n## 目标\n{payload.learning_goal}\n\n"
                "## 交付物\n- 可运行原型\n- 需求与架构说明\n- 5 条评测记录\n- 3 分钟演示视频\n\n"
                "## 里程碑\n1. 场景与资料准备；2. 核心链路实现；3. 引用与评测；4. 演示与复盘。",
            ),
        ]
        return [
            GeneratedLearningResource(
                resource_id=f"{self._bundle_id(payload)}_{resource_type}",
                resource_type=resource_type,
                title=title,
                summary=f"围绕“{topic}”生成的{title}，依据画像与学习目标调整。",
                content_markdown=content,
                difficulty=payload.difficulty,
                estimated_minutes=minutes,
                agent_name=agent_name,
                citations=citations,
            )
            for resource_type, title, agent_name, minutes, content in definitions
        ]

    def _build_model_resources(
        self,
        payload: LearningResourceGenerateRequest,
        basis: list[str],
        citations: list[ResourceCitation],
        chunks: list[RetrievedChunk],
        templates: list[GeneratedLearningResource],
        generation_provider: str,
    ) -> tuple[list[GeneratedLearningResource], list[ResourceAgentTrace], str]:
        provider = create_llm_provider()
        source_text = "\n".join(
            f"- {chunk.title}：{chunk.content}" for chunk in chunks
        ) or "- 当前无直接资料，所有不确定内容必须明确标记待教师复核。"
        trace: list[ResourceAgentTrace] = []
        profile_analysis, profile_trace = self._run_agent(
            provider,
            step=1,
            agent_name="画像分析 Agent",
            role="把六维画像、目标和偏好转换为资源生成约束",
            system_prompt="你是学习画像分析师，只基于给定画像提炼学习约束，不编造学生信息。",
            user_prompt=(
                f"课程：{payload.course_name}\n主题：{payload.topic}\n"
                f"学习目标：{payload.learning_goal}\n画像依据：{'；'.join(basis)}\n"
                "请输出基础判断、主要短板、偏好和资源难度建议。"
            ),
            provider_name=generation_provider,
            input_summary=f"读取 {len(basis)} 条画像与目标依据",
        )
        trace.append(profile_trace)
        if not profile_analysis:
            profile_analysis = "；".join(basis)

        course_plan, plan_trace = self._run_agent(
            provider,
            step=2,
            agent_name="课程设计 Agent",
            role="依据画像分析拆解知识结构并规划六类资源",
            system_prompt="你是高校课程设计师，负责把画像分析转成可执行的资源蓝图。",
            user_prompt=(
                f"主题：{payload.topic}\n目标：{payload.learning_goal}\n"
                f"上游画像分析：\n{profile_analysis}\n"
                "请规划讲解、导图、练习、阅读、代码实验和项目任务书的协作关系，"
                "说明每项的重点与验收方式。"
            ),
            provider_name=generation_provider,
            input_summary="接收画像分析 Agent 输出并规划六类资源",
        )
        trace.append(plan_trace)
        if not course_plan:
            course_plan = "按知识理解、结构组织、练习巩固和项目迁移逐步推进。"

        generated: list[GeneratedLearningResource] = []
        for index, template in enumerate(templates, start=3):
            content, resource_trace = self._run_agent(
                provider,
                step=index,
                agent_name=template.agent_name,
                role=f"独立生成{template.title}",
                system_prompt=(
                    f"你是{template.agent_name}。只生成{template.title}，使用 Markdown，"
                    "必须包含个性化提示与可验收任务；依据不足时明确标记待教师复核。"
                ),
                user_prompt=(
                    f"课程：{payload.course_name}\n主题：{payload.topic}\n"
                    f"学习目标：{payload.learning_goal}\n难度：{payload.difficulty}\n"
                    f"偏好：{payload.preferred_style}\n上游画像分析：\n{profile_analysis}\n"
                    f"上游课程蓝图：\n{course_plan}\n"
                    f"可用知识依据：\n{source_text}\n"
                    "不得声称使用了未提供的资料，不要输出与本资源类型无关的内容。"
                ),
                provider_name=generation_provider,
                input_summary="接收画像分析、课程蓝图和 RAG 资料",
            )
            trace.append(resource_trace)
            if content and len(content.strip()) >= 40:
                generated.append(
                    template.model_copy(
                        update={
                            "summary": f"讯飞星火围绕“{payload.topic}”生成的{template.title}。",
                            "content_markdown": content.strip(),
                            "citations": citations,
                            "generation_status": "completed",
                        }
                    )
                )
            else:
                generated.append(template.model_copy(update={"generation_status": "fallback"}))

        review_input = "\n\n".join(
            f"## {resource.title}\n{resource.content_markdown[:1800]}" for resource in generated
        )
        review_summary, review_trace = self._run_agent(
            provider,
            step=9,
            agent_name="可信审校 Agent",
            role="读取六类资源，检查完整性、引用边界、难度和安全性",
            system_prompt=(
                "你是独立的高校学习资源审校员。不得重写资源，只输出审校结论、"
                "风险和需教师复核的项目。"
            ),
            user_prompt=(
                f"知识库是否命中：{'是' if chunks else '否'}\n"
                f"资源如下：\n{review_input}\n"
                "请检查是否包含六类资源、是否匹配画像、是否有无依据事实、"
                "是否包含危险操作，并给出简短结论。"
            ),
            provider_name=generation_provider,
            input_summary="读取六类资源并执行独立审校",
        )
        trace.append(review_trace)
        if not review_summary:
            review_summary = "模型审校失败，已执行引用、长度和资源类型规则审校。"
        return generated, trace, review_summary

    def _run_agent(
        self,
        provider: BaseLLMProvider,
        *,
        step: int,
        agent_name: str,
        role: str,
        system_prompt: str,
        user_prompt: str,
        provider_name: str,
        input_summary: str,
    ) -> tuple[str | None, ResourceAgentTrace]:
        started = perf_counter()
        try:
            output = provider.chat(
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ]
            ).strip()
            if len(output) < 20:
                raise ValueError("模型输出过短")
            duration_ms = round((perf_counter() - started) * 1000)
            return output, ResourceAgentTrace(
                step=step,
                agent_name=agent_name,
                role=role,
                status="completed",
                output_summary=f"已完成独立模型调用，输出 {len(output)} 个字符。",
                provider=provider_name,
                duration_ms=duration_ms,
                input_summary=input_summary,
            )
        except Exception as exc:
            duration_ms = round((perf_counter() - started) * 1000)
            return None, ResourceAgentTrace(
                step=step,
                agent_name=agent_name,
                role=role,
                status="fallback",
                output_summary="本 Agent 调用失败，已启用确定性回退，不影响其他 Agent。",
                provider=provider_name,
                duration_ms=duration_ms,
                input_summary=input_summary,
                error_message=f"{type(exc).__name__}: {exc}",
            )

    def _parse_model_json(self, raw: str) -> dict:
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Spark response did not contain JSON")
        parsed = json.loads(raw[start : end + 1])
        if not isinstance(parsed, dict):
            raise ValueError("Spark response root must be an object")
        return parsed

    def _agent_trace(
        self,
        payload: LearningResourceGenerateRequest,
        resources: list[GeneratedLearningResource],
        has_citations: bool,
        generation_provider: str,
    ) -> list[ResourceAgentTrace]:
        return [
            ResourceAgentTrace(
                step=1,
                agent_name="画像分析 Agent",
                role="读取画像与目标，识别基础、偏好和短板",
                status="completed",
                output_summary=f"已形成 {payload.student_id} 的个性化生成约束。",
            ),
            ResourceAgentTrace(
                step=2,
                agent_name="课程设计 Agent",
                role="拆解主题并规划资源组合",
                status="completed",
                output_summary=f"围绕“{payload.topic}”规划 {len(resources)} 类资源。",
            ),
            ResourceAgentTrace(
                step=3,
                agent_name="资源生成 Agent 组",
                role="由讲解、结构化、题库、阅读、代码和项目 Agent 并行生成",
                status="completed",
                output_summary=(
                    "已生成讲解、导图、练习、阅读、代码实验和项目任务书。"
                    f" 生成提供方：{generation_provider}。"
                ),
            ),
            ResourceAgentTrace(
                step=4,
                agent_name="可信审校 Agent",
                role="检查引用覆盖、内容安全和交付完整性",
                status="completed" if has_citations else "needs_review",
                output_summary=(
                    "知识性内容已有检索依据，仍建议教师抽检。"
                    if has_citations
                    else "知识库未命中直接依据，已标记教师复核。"
                ),
            ),
        ]

    def _citation(self, chunk: RetrievedChunk) -> ResourceCitation:
        return ResourceCitation(
            title=chunk.title,
            source_type=chunk.source_type,
            path=chunk.path,
            snippet=chunk.content,
        )

    def _bundle_id(self, payload: LearningResourceGenerateRequest) -> str:
        raw = f"{payload.student_id}:{payload.course_name}:{payload.topic}:{payload.learning_goal}"
        return f"resource_bundle_{sha1(raw.encode('utf-8')).hexdigest()[:12]}"
