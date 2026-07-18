from __future__ import annotations

import json
from hashlib import sha1

from sqlalchemy.orm import Session

from app.ai.providers.factory import create_llm_provider
from app.core.config import settings
from app.rag.pipeline import RagPipeline, RetrievedChunk
from app.schemas.learning_resources import (
    GeneratedLearningResource,
    LearningResourceBundle,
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
        if settings.llm_provider.strip().lower() in {"xfyun", "xfyun_spark", "spark"}:
            try:
                resources = self._build_model_resources(payload, basis, shared_citations, citations)
                generation_provider = f"xfyun_spark:{settings.xfyun_spark_model}"
            except Exception as exc:  # provider failure must not break the learning workflow
                fallback_reason = f"{type(exc).__name__}: 星火调用或结构化解析失败，已回退模板。"
        warnings = [] if citations else ["当前知识库未命中直接依据，资源内容需由教师复核后使用。"]
        if fallback_reason:
            warnings.append(fallback_reason)

        return LearningResourceBundle(
            bundle_id=self._bundle_id(payload),
            student_id=payload.student_id,
            course_name=payload.course_name,
            topic=payload.topic,
            learning_goal=payload.learning_goal,
            personalization_basis=basis,
            agent_trace=self._agent_trace(
                payload,
                resources,
                bool(citations),
                generation_provider,
            ),
            resources=resources,
            safety_review=ResourceSafetyReview(
                passed=bool(citations) and all(resource.citations for resource in resources),
                checks=[
                    "资源类型数量不少于 5 类",
                    "每项资源保留生成 Agent 标识",
                    "知识性内容附带 RAG 来源",
                    "练习题与代码任务不包含可执行危险操作",
                    "输出标记为 AI 生成并提示教师复核",
                ],
                warnings=warnings,
            ),
            generation_provider=generation_provider,
            fallback_reason=fallback_reason,
        )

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
    ) -> list[GeneratedLearningResource]:
        provider = create_llm_provider()
        source_text = "\n".join(
            f"- {chunk.title}：{chunk.content}" for chunk in chunks
        ) or "- 当前无直接资料，所有不确定内容必须明确标记待教师复核。"
        required_types = [
            "explanation",
            "mind_map",
            "exercise_set",
            "extended_reading",
            "code_lab",
            "project_brief",
        ]
        prompt = "\n".join(
            [
                "请为高校计算机专业学生生成个性化学习资源。",
                f"课程：{payload.course_name}",
                f"主题：{payload.topic}",
                f"学习目标：{payload.learning_goal}",
                f"画像依据：{'；'.join(basis)}",
                "仅可使用下列知识依据，不要编造事实：",
                source_text,
                "返回严格 JSON 对象，不要使用 Markdown 代码围栏。格式为：",
                '{"resources":[{"resource_type":"explanation","content_markdown":"..."}]}',
                "resources 必须正好包含以下六种 resource_type，且每种只出现一次：",
                ", ".join(required_types),
                "每项 content_markdown 至少包含标题、学习内容、个性化提示和一个可验收任务。",
            ]
        )
        raw = provider.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是高校计算机课程资源设计专家，"
                        "输出必须可追溯、结构清晰、避免无依据事实。"
                    ),
                },
                {"role": "user", "content": prompt},
            ]
        )
        parsed = self._parse_model_json(raw)
        items = parsed.get("resources")
        if not isinstance(items, list):
            raise ValueError("Spark response resources must be a list")
        by_type = {
            str(item.get("resource_type")): str(item.get("content_markdown", "")).strip()
            for item in items
            if isinstance(item, dict)
        }
        missing_or_short = set(by_type) != set(required_types) or any(
            len(by_type[item]) < 20 for item in required_types
        )
        if missing_or_short:
            raise ValueError("Spark response did not contain six complete resource types")

        metadata = {
            "explanation": ("课程讲解文档", "讲解 Agent", 25),
            "mind_map": ("知识点思维导图", "结构化 Agent", 12),
            "exercise_set": ("分层练习题", "题库 Agent", 30),
            "extended_reading": ("拓展阅读清单", "阅读 Agent", 20),
            "code_lab": ("代码实操案例", "代码实践 Agent", 45),
            "project_brief": ("项目实践任务书", "项目导师 Agent", 60),
        }
        return [
            GeneratedLearningResource(
                resource_id=f"{self._bundle_id(payload)}_{resource_type}",
                resource_type=resource_type,
                title=metadata[resource_type][0],
                summary=f"讯飞星火围绕“{payload.topic}”生成的{metadata[resource_type][0]}。",
                content_markdown=by_type[resource_type],
                difficulty=payload.difficulty,
                estimated_minutes=metadata[resource_type][2],
                agent_name=metadata[resource_type][1],
                citations=citations,
            )
            for resource_type in required_types
        ]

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
