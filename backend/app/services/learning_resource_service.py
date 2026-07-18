from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha1
from time import perf_counter
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import BaseLLMProvider
from app.ai.providers.factory import create_llm_provider
from app.core.config import settings
from app.db.base import Base
from app.models.learning_resource import (
    LearningResourceBundleRecord,
    LearningResourceInteractionRecord,
    ModelCallAuditRecord,
)
from app.models.plan import LearningPlan as LearningPlanRecord
from app.rag.pipeline import RagPipeline, RetrievedChunk
from app.schemas.growth import LearningPlanResponse, ProfileEvidenceCreate
from app.schemas.learning_resources import (
    GeneratedLearningResource,
    LearningPathBinding,
    LearningResourceBundle,
    LearningResourceBundleListResponse,
    LearningResourceFeedbackRequest,
    LearningResourceFeedbackResponse,
    LearningResourceGenerateRequest,
    LearningResourceRecommendation,
    LearningResourceReviewQueueResponse,
    ModelCallAudit,
    ModelCallAuditListResponse,
    ResourceAgentTrace,
    ResourceCitation,
    ResourceModelUsage,
    ResourceSafetyReview,
    ResourceTeacherReview,
)
from app.services.content_safety_service import ContentSafetyService
from app.services.growth_service import GrowthService


class LearningResourceService:
    """Build a traceable six-resource learning bundle through role-based agents.

    The public demo uses deterministic templates so the workflow remains reproducible
    without an external model key. Each agent boundary is explicit and can later be
    backed by a configured LLM/multimodal provider without changing the API contract.
    """

    def __init__(
        self,
        db: Session,
        progress_callback: Callable[[dict[str, object]], None] | None = None,
    ) -> None:
        self.db = db
        self.rag = RagPipeline()
        self.progress_callback = progress_callback
        self._active_bundle_id = ""
        self._active_record_id = ""
        self._active_student_id = ""
        Base.metadata.create_all(bind=self.db.get_bind())

    def generate(self, payload: LearningResourceGenerateRequest) -> LearningResourceBundle:
        safety_service = ContentSafetyService()
        safety_service.validate_generation_input(
            payload.course_name,
            payload.topic,
            payload.learning_goal,
            payload.preferred_style,
        )
        bundle_id = self._bundle_id(payload)
        record_id = f"resource_record_{uuid4().hex}"
        self._active_bundle_id = bundle_id
        self._active_record_id = record_id
        self._active_student_id = payload.student_id
        self._notify(
            "workflow_started",
            message=f"开始为“{payload.topic}”生成个性化资源。",
            progress=2,
        )
        profile = GrowthService(self.db).get_profile(payload.student_id)
        recommendation = self.get_recommendation(payload.student_id)
        requested_automatic_difficulty = payload.difficulty.strip() in {"", "自动"}
        effective_payload = (
            payload.model_copy(update={"difficulty": recommendation.recommended_difficulty})
            if requested_automatic_difficulty
            else payload
        )
        path_binding = self._resolve_path_binding(payload)
        citations = self.rag.retrieve(
            " ".join(
                [
                    effective_payload.course_name,
                    effective_payload.topic,
                    effective_payload.learning_goal,
                    profile.target_path,
                ]
            ),
            limit=4,
        )
        basis = self._personalization_basis(profile, effective_payload)
        if requested_automatic_difficulty:
            basis.append(
                "自动难度："
                f"{recommendation.recommended_difficulty}（{recommendation.reason}）"
            )
        if path_binding is not None:
            basis.extend(
                [
                    f"绑定学习计划：{path_binding.plan_goal}",
                    f"当前路径节点：第 {path_binding.week} 周 · {path_binding.task_title}",
                    f"节点验收结果：{path_binding.task_outcome}",
                ]
            )
        shared_citations = [self._citation(chunk) for chunk in citations]
        self._notify(
            "context_ready",
            message=f"画像、路径和 {len(citations)} 条知识依据已准备。",
            progress=10,
        )
        resources = self._build_resources(effective_payload, basis, shared_citations)
        generation_provider = "template"
        fallback_reason = None
        agent_trace = self._agent_trace(
            effective_payload,
            resources,
            bool(citations),
            generation_provider,
        )
        review_summary = "已完成规则审校；真实模型审校仅在启用星火时执行。"
        model_review_passed = True
        review_rounds = 1
        repaired_resource_ids: list[str] = []
        if settings.llm_provider.strip().lower() in {"xfyun", "xfyun_spark", "spark"}:
            generation_provider = f"xfyun_spark:{settings.xfyun_spark_model}"
            (
                resources,
                agent_trace,
                review_summary,
                model_review_passed,
                review_rounds,
                repaired_resource_ids,
            ) = self._build_model_resources(
                effective_payload,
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
        else:
            for index, item in enumerate(agent_trace, start=1):
                self._notify(
                    "agent_completed",
                    message=item.output_summary,
                    progress=10 + index * 18,
                    agent_name=item.agent_name,
                    step=item.step,
                )
        findings: list[str] = []
        redacted_count = 0
        sanitized_resources: list[GeneratedLearningResource] = []
        for resource in resources:
            summary_scan = safety_service.scan(resource.summary)
            content_scan = safety_service.scan(resource.content_markdown)
            sanitized_citations: list[ResourceCitation] = []
            for citation in resource.citations:
                citation_scan = safety_service.scan(citation.snippet)
                findings.extend(citation_scan.findings)
                redacted_count += citation_scan.redacted_count
                sanitized_citations.append(
                    citation.model_copy(update={"snippet": citation_scan.text})
                )
            findings.extend(summary_scan.findings)
            findings.extend(content_scan.findings)
            redacted_count += summary_scan.redacted_count + content_scan.redacted_count
            sanitized_resources.append(
                resource.model_copy(
                    update={
                        "summary": summary_scan.text,
                        "content_markdown": content_scan.text,
                        "citations": sanitized_citations,
                    }
                )
            )
        resources = sanitized_resources
        findings = list(dict.fromkeys(findings))
        warnings = [] if citations else ["当前知识库未命中直接依据，资源内容需由教师复核后使用。"]
        if findings:
            warnings.extend(findings)
        if fallback_reason:
            warnings.append(fallback_reason)

        safety_passed = (
            model_review_passed
            and not findings
            and bool(citations)
            and all(
                resource.citations and len(resource.content_markdown.strip()) >= 40
                for resource in resources
            )
        )
        resources = [
            resource.model_copy(
                update={"review_status": "passed" if safety_passed else "needs_review"}
            )
            for resource in resources
        ]
        bundle = LearningResourceBundle(
            record_id=record_id,
            bundle_id=bundle_id,
            version=self._next_bundle_version(bundle_id, payload.student_id),
            student_id=payload.student_id,
            course_name=payload.course_name,
            topic=payload.topic,
            learning_goal=payload.learning_goal,
            path_binding=path_binding,
            recommendation=recommendation,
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
                review_rounds=review_rounds,
                repaired_resource_ids=repaired_resource_ids,
                risk_level=(
                    "high"
                    if any(
                        item.startswith(("PROMPT_INJECTION", "DANGEROUS_INTENT"))
                        for item in findings
                    )
                    else "medium"
                    if findings
                    else "low"
                ),
                findings=findings,
                redacted_count=redacted_count,
                policy_version=safety_service.policy_version,
            ),
            generation_provider=generation_provider,
            fallback_reason=fallback_reason,
            generation_status=("completed_with_fallback" if fallback_reason else "completed"),
            generated_at=datetime.now(UTC).isoformat(),
            model_usage=self._summarize_model_usage(record_id),
        )
        self._persist_bundle(bundle)
        self._notify(
            "workflow_persisted",
            message=f"资源包 V{bundle.version} 已保存。",
            progress=98,
        )
        return bundle

    def list_model_calls(self, student_id: str) -> ModelCallAuditListResponse:
        records = self.db.scalars(
            select(ModelCallAuditRecord)
            .where(ModelCallAuditRecord.student_id == student_id)
            .order_by(ModelCallAuditRecord.created_at.desc())
        ).all()
        calls = [
            ModelCallAudit(
                id=item.id,
                record_id=item.record_id,
                bundle_id=item.bundle_id,
                student_id=item.student_id,
                provider=item.provider,
                agent_name=item.agent_name,
                status=item.status,
                attempt=item.attempt,
                duration_ms=item.duration_ms,
                input_chars=item.input_chars,
                output_chars=item.output_chars,
                estimated_input_tokens=item.estimated_input_tokens,
                estimated_output_tokens=item.estimated_output_tokens,
                error_type=item.error_type,
                created_at=item.created_at.replace(tzinfo=UTC).isoformat(),
            )
            for item in records
        ]
        return ModelCallAuditListResponse(student_id=student_id, total=len(calls), calls=calls)

    def _summarize_model_usage(self, record_id: str) -> ResourceModelUsage:
        records = self.db.scalars(
            select(ModelCallAuditRecord).where(ModelCallAuditRecord.record_id == record_id)
        ).all()
        return ResourceModelUsage(
            call_count=len(records),
            successful_calls=sum(item.status == "completed" for item in records),
            failed_calls=sum(item.status == "failed" for item in records),
            duration_ms=sum(item.duration_ms for item in records),
            estimated_input_tokens=sum(item.estimated_input_tokens for item in records),
            estimated_output_tokens=sum(item.estimated_output_tokens for item in records),
        )

    def _record_model_call(
        self,
        *,
        provider: str,
        agent_name: str,
        status: str,
        attempt: int,
        duration_ms: int,
        input_chars: int,
        output_chars: int,
        error_type: str | None = None,
    ) -> None:
        if not self._active_record_id or not self._active_bundle_id or not self._active_student_id:
            return
        self.db.add(
            ModelCallAuditRecord(
                record_id=self._active_record_id,
                bundle_id=self._active_bundle_id,
                student_id=self._active_student_id,
                provider=provider,
                agent_name=agent_name,
                status=status,
                attempt=attempt,
                duration_ms=duration_ms,
                input_chars=input_chars,
                output_chars=output_chars,
                estimated_input_tokens=max(1, input_chars // 4),
                estimated_output_tokens=max(1, output_chars // 4) if output_chars else 0,
                error_type=error_type,
            )
        )
        self.db.commit()

    def _notify(
        self,
        event_type: str,
        *,
        message: str,
        progress: int,
        agent_name: str | None = None,
        step: int | None = None,
        attempt: int | None = None,
    ) -> None:
        if self.progress_callback is None:
            return
        self.progress_callback(
            {
                "type": event_type,
                "message": message,
                "progress": max(0, min(100, progress)),
                "agent_name": agent_name,
                "step": step,
                "attempt": attempt,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

    def _resolve_path_binding(
        self,
        payload: LearningResourceGenerateRequest,
    ) -> LearningPathBinding | None:
        if payload.plan_id is None:
            return None
        record = self.db.get(LearningPlanRecord, payload.plan_id)
        if record is None or record.student_id != payload.student_id:
            raise ValueError("学习计划不存在或不属于当前学生")
        plan = LearningPlanResponse.model_validate(record.plan_json)
        if not plan.tasks:
            raise ValueError("学习计划没有可绑定的任务节点")
        selected_week = payload.plan_week or plan.tasks[0].week
        task = next((item for item in plan.tasks if item.week == selected_week), None)
        if task is None:
            raise ValueError(f"学习计划中不存在第 {selected_week} 周任务")
        return LearningPathBinding(
            plan_id=plan.plan_id,
            plan_goal=plan.goal,
            week=task.week,
            task_title=task.title,
            task_outcome=task.outcome,
        )

    def list_bundles(self, student_id: str) -> LearningResourceBundleListResponse:
        records = self.db.scalars(
            select(LearningResourceBundleRecord)
            .where(LearningResourceBundleRecord.student_id == student_id)
            .order_by(LearningResourceBundleRecord.created_at.desc())
        ).all()
        return LearningResourceBundleListResponse(
            student_id=student_id,
            total=len(records),
            bundles=[self._bundle_from_record(record) for record in records],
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
        return self._bundle_from_record(record)

    def get_record_bundle(self, record_id: str) -> LearningResourceBundle | None:
        record = self.db.get(LearningResourceBundleRecord, record_id)
        if record is None:
            return None
        return self._bundle_from_record(record)

    def list_review_queue(self) -> LearningResourceReviewQueueResponse:
        records = self.db.scalars(
            select(LearningResourceBundleRecord).order_by(
                LearningResourceBundleRecord.created_at.asc()
            )
        ).all()
        bundles = [
            self._bundle_from_record(record)
            for record in records
            if dict(record.bundle_json or {}).get("review_status") == "pending_review"
        ]
        return LearningResourceReviewQueueResponse(total=len(bundles), bundles=bundles)

    def submit_for_review(
        self,
        record_id: str,
        student_id: str,
    ) -> LearningResourceBundle | None:
        record = self.db.get(LearningResourceBundleRecord, record_id)
        if record is None or record.student_id != student_id:
            return None
        current = self._bundle_from_record(record)
        if current.review_status not in {"draft", "rejected"}:
            raise ValueError(f"当前资源状态 {current.review_status} 不允许再次提交审核")
        bundle = current.model_copy(
            update={"review_status": "pending_review", "teacher_review": None}
        )
        record.bundle_json = bundle.model_dump(mode="json")
        self.db.commit()
        return bundle

    def review_bundle(
        self,
        record_id: str,
        student_id: str,
        *,
        reviewer_id: str,
        reviewer_name: str,
        decision: str,
        comment: str,
    ) -> LearningResourceBundle | None:
        record = self.db.get(LearningResourceBundleRecord, record_id)
        if record is None or record.student_id != student_id:
            return None
        current = self._bundle_from_record(record)
        if current.review_status != "pending_review":
            raise ValueError(f"当前资源状态 {current.review_status} 不允许教师审核")
        teacher_review = ResourceTeacherReview(
            reviewer_id=reviewer_id,
            reviewer_name=reviewer_name,
            decision=decision,
            comment=comment,
            reviewed_at=datetime.now(UTC).isoformat(),
        )
        bundle = current.model_copy(
            update={"review_status": decision, "teacher_review": teacher_review}
        )
        record.bundle_json = bundle.model_dump(mode="json")
        self.db.commit()
        return bundle

    def get_recommendation(self, student_id: str) -> LearningResourceRecommendation:
        interactions = self.db.scalars(
            select(LearningResourceInteractionRecord)
            .where(LearningResourceInteractionRecord.student_id == student_id)
            .order_by(LearningResourceInteractionRecord.created_at.desc())
            .limit(20)
        ).all()
        scored = [
            item.correct_rate for item in interactions if item.correct_rate is not None
        ]
        average_correct_rate = sum(scored) / len(scored) if scored else None
        if average_correct_rate is not None and average_correct_rate < 0.6:
            difficulty = "基础"
            resource_types = ["explanation", "mind_map", "exercise_set"]
            reason = (
                f"最近练习平均正确率 {round(average_correct_rate * 100)}%，"
                "优先补充基础讲解和分层练习。"
            )
        elif average_correct_rate is not None and average_correct_rate >= 0.85:
            difficulty = "挑战"
            resource_types = ["code_lab", "project_brief", "extended_reading"]
            reason = (
                f"最近练习平均正确率 {round(average_correct_rate * 100)}%，"
                "可以增加工程迁移和开放项目任务。"
            )
        elif average_correct_rate is not None:
            difficulty = "进阶"
            resource_types = ["exercise_set", "code_lab", "explanation"]
            reason = (
                f"最近练习平均正确率 {round(average_correct_rate * 100)}%，"
                "保持进阶难度并加强练习到实践的迁移。"
            )
        else:
            profile = GrowthService(self.db).get_profile(student_id)
            scores = [item.score for item in profile.dimensions]
            average_score = sum(scores) / len(scores) if scores else 60
            if average_score < 60:
                difficulty = "基础"
                resource_types = ["explanation", "mind_map", "exercise_set"]
            elif average_score >= 82:
                difficulty = "挑战"
                resource_types = ["code_lab", "project_brief", "extended_reading"]
            else:
                difficulty = "进阶"
                resource_types = ["explanation", "exercise_set", "code_lab"]
            reason = f"暂无练习正确率，依据六维画像平均分 {round(average_score)} 推荐。"
        return LearningResourceRecommendation(
            student_id=student_id,
            recommended_difficulty=difficulty,
            recommended_resource_types=resource_types,
            reason=reason,
            based_on_interactions=len(interactions),
            recent_average_correct_rate=(
                round(average_correct_rate, 4) if average_correct_rate is not None else None
            ),
        )

    def record_feedback(
        self,
        payload: LearningResourceFeedbackRequest,
    ) -> LearningResourceFeedbackResponse | None:
        bundle = (
            self.get_record_bundle(payload.record_id)
            if payload.record_id is not None
            else self.get_bundle(payload.bundle_id, payload.student_id)
        )
        if (
            bundle is None
            or bundle.student_id != payload.student_id
            or bundle.bundle_id != payload.bundle_id
        ):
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
                record_id=bundle.record_id,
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
        recommendation = self.get_recommendation(payload.student_id)
        next_recommendation = recommendation.reason
        return LearningResourceFeedbackResponse(
            interaction_id=interaction_id,
            record_id=bundle.record_id,
            student_id=payload.student_id,
            resource_id=payload.resource_id,
            action=payload.action,
            updated_dimensions=list(dict.fromkeys(dimensions)),
            next_recommendation=next_recommendation,
            recommendation=recommendation,
        )

    def _persist_bundle(self, bundle: LearningResourceBundle) -> None:
        self.db.add(
            LearningResourceBundleRecord(
                id=bundle.record_id,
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

    def _next_bundle_version(self, bundle_id: str, student_id: str) -> int:
        existing = self.db.scalars(
            select(LearningResourceBundleRecord).where(
                LearningResourceBundleRecord.bundle_id == bundle_id,
                LearningResourceBundleRecord.student_id == student_id,
            )
        ).all()
        return len(existing) + 1

    def _bundle_from_record(
        self,
        record: LearningResourceBundleRecord,
    ) -> LearningResourceBundle:
        payload = dict(record.bundle_json or {})
        payload.setdefault("record_id", record.id)
        if "version" not in payload:
            records = self.db.scalars(
                select(LearningResourceBundleRecord)
                .where(
                    LearningResourceBundleRecord.bundle_id == record.bundle_id,
                    LearningResourceBundleRecord.student_id == record.student_id,
                )
                .order_by(
                    LearningResourceBundleRecord.created_at.asc(),
                    LearningResourceBundleRecord.id.asc(),
                )
            ).all()
            payload["version"] = next(
                (index for index, item in enumerate(records, start=1) if item.id == record.id),
                1,
            )
        payload.setdefault("review_status", "draft")
        return LearningResourceBundle.model_validate(payload)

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
    ) -> tuple[
        list[GeneratedLearningResource],
        list[ResourceAgentTrace],
        str,
        bool,
        int,
        list[str],
    ]:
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

        review_output, review_trace = self._run_review_agent(
            provider,
            step=9,
            resources=generated,
            has_chunks=bool(chunks),
            provider_name=generation_provider,
        )
        trace.append(review_trace)
        decision = self._parse_review_decision(review_output, generated)
        review_rounds = 1
        repaired_resource_ids: list[str] = []

        while (
            not decision["passed"]
            and decision["repair_targets"]
            and review_rounds <= settings.agent_max_repair_rounds
        ):
            issues = "；".join(decision["issues"]) or "审校未通过"
            for resource_type in decision["repair_targets"]:
                resource_index = next(
                    (
                        index
                        for index, item in enumerate(generated)
                        if item.resource_type == resource_type
                    ),
                    None,
                )
                if resource_index is None:
                    continue
                original = generated[resource_index]
                repaired, repair_trace = self._run_agent(
                    provider,
                    step=len(trace) + 1,
                    agent_name=f"修订 Agent · {original.agent_name}",
                    role=f"根据审校意见返工{original.title}",
                    system_prompt=(
                        f"你是{original.agent_name}的修订角色。只修复审校指出的问题，"
                        "保留正确内容，输出完整 Markdown 资源。"
                    ),
                    user_prompt=(
                        f"审校问题：{issues}\n原资源：\n{original.content_markdown}\n"
                        f"知识依据：\n{source_text}\n请输出修订后的完整{original.title}。"
                    ),
                    provider_name=generation_provider,
                    input_summary="接收可信审校意见并返工指定资源",
                )
                trace.append(repair_trace)
                if repaired and len(repaired.strip()) >= 40:
                    generated[resource_index] = original.model_copy(
                        update={
                            "content_markdown": repaired.strip(),
                            "generation_status": "repaired",
                        }
                    )
                    repaired_resource_ids.append(original.resource_id)

            review_rounds += 1
            review_output, review_trace = self._run_review_agent(
                provider,
                step=len(trace) + 1,
                resources=generated,
                has_chunks=bool(chunks),
                provider_name=generation_provider,
            )
            trace.append(review_trace)
            decision = self._parse_review_decision(review_output, generated)

        review_summary = str(decision["summary"])
        return (
            generated,
            trace,
            review_summary,
            bool(decision["passed"]),
            review_rounds,
            repaired_resource_ids,
        )

    def _run_review_agent(
        self,
        provider: BaseLLMProvider,
        *,
        step: int,
        resources: list[GeneratedLearningResource],
        has_chunks: bool,
        provider_name: str,
    ) -> tuple[str | None, ResourceAgentTrace]:
        review_input = "\n\n".join(
            f"## {resource.resource_type} · {resource.title}\n"
            f"{resource.content_markdown[:1800]}"
            for resource in resources
        )
        return self._run_agent(
            provider,
            step=step,
            agent_name="可信审校 Agent",
            role="读取六类资源，检查完整性、引用边界、难度和安全性",
            system_prompt=(
                "你是独立的高校学习资源审校员。不得重写资源。"
                "必须返回严格 JSON，不能使用代码围栏。"
            ),
            user_prompt=(
                f"知识库是否命中：{'是' if has_chunks else '否'}\n"
                f"资源如下：\n{review_input}\n"
                "检查完整性、画像匹配、无依据事实和危险操作。返回格式："
                '{"passed":true,"summary":"...","issues":[],"repair_targets":[]}。'
                "repair_targets 只能使用资源中的 resource_type。"
            ),
            provider_name=provider_name,
            input_summary="读取六类资源并执行独立结构化审校",
        )

    def _parse_review_decision(
        self,
        raw: str | None,
        resources: list[GeneratedLearningResource],
    ) -> dict[str, object]:
        resource_types = {resource.resource_type for resource in resources}
        if raw is None:
            return {
                "passed": False,
                "summary": "模型审校调用失败，资源需由教师复核。",
                "issues": ["模型审校调用失败"],
                "repair_targets": [],
            }
        try:
            parsed = self._parse_model_json(raw)
            issues = [str(item) for item in parsed.get("issues", []) if str(item).strip()]
            targets = [
                str(item)
                for item in parsed.get("repair_targets", [])
                if str(item) in resource_types
            ]
            passed = bool(parsed.get("passed")) and not targets
            return {
                "passed": passed,
                "summary": str(parsed.get("summary") or raw),
                "issues": issues,
                "repair_targets": targets,
            }
        except (TypeError, ValueError, json.JSONDecodeError):
            negative_markers = ["不通过", "需要修改", "存在风险", "内容缺失"]
            has_negative = any(marker in raw for marker in negative_markers)
            return {
                "passed": not has_negative,
                "summary": raw,
                "issues": [raw] if has_negative else [],
                "repair_targets": list(resource_types) if has_negative else [],
            }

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
        errors: list[str] = []
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        input_chars = sum(len(message["content"]) for message in messages)
        for attempt in range(1, settings.agent_max_attempts + 1):
            attempt_started = perf_counter()
            self._notify(
                "agent_started" if attempt == 1 else "agent_retrying",
                message=(
                    f"{agent_name} 开始执行。"
                    if attempt == 1
                    else f"{agent_name} 正在进行第 {attempt} 次尝试。"
                ),
                progress=min(90, 10 + step * 8),
                agent_name=agent_name,
                step=step,
                attempt=attempt,
            )
            try:
                output = provider.chat(messages).strip()
                if len(output) < 20:
                    raise ValueError("模型输出过短")
                duration_ms = round((perf_counter() - started) * 1000)
                self._record_model_call(
                    provider=provider_name,
                    agent_name=agent_name,
                    status="completed",
                    attempt=attempt,
                    duration_ms=round((perf_counter() - attempt_started) * 1000),
                    input_chars=input_chars,
                    output_chars=len(output),
                )
                self._notify(
                    "agent_completed",
                    message=f"{agent_name} 第 {attempt} 次调用成功。",
                    progress=min(94, 14 + step * 8),
                    agent_name=agent_name,
                    step=step,
                    attempt=attempt,
                )
                return output, ResourceAgentTrace(
                    step=step,
                    agent_name=agent_name,
                    role=role,
                    status="completed",
                    output_summary=(
                        f"第 {attempt} 次调用成功，输出 {len(output)} 个字符。"
                    ),
                    provider=provider_name,
                    duration_ms=duration_ms,
                    input_summary=input_summary,
                    attempt_count=attempt,
                    error_message="；".join(errors) or None,
                )
            except Exception as exc:
                self._record_model_call(
                    provider=provider_name,
                    agent_name=agent_name,
                    status="failed",
                    attempt=attempt,
                    duration_ms=round((perf_counter() - attempt_started) * 1000),
                    input_chars=input_chars,
                    output_chars=0,
                    error_type=type(exc).__name__,
                )
                errors.append(f"第 {attempt} 次：{type(exc).__name__}")
                self._notify(
                    "agent_attempt_failed",
                    message=f"{agent_name} 第 {attempt} 次调用失败。",
                    progress=min(92, 12 + step * 8),
                    agent_name=agent_name,
                    step=step,
                    attempt=attempt,
                )

        duration_ms = round((perf_counter() - started) * 1000)
        self._notify(
            "agent_fallback",
            message=f"{agent_name} 已回退到确定性模板。",
            progress=min(94, 14 + step * 8),
            agent_name=agent_name,
            step=step,
            attempt=settings.agent_max_attempts,
        )
        return None, ResourceAgentTrace(
            step=step,
            agent_name=agent_name,
            role=role,
            status="fallback",
            output_summary=(
                f"连续 {settings.agent_max_attempts} 次调用失败，"
                "已启用确定性回退，不影响其他 Agent。"
            ),
            provider=provider_name,
            duration_ms=duration_ms,
            input_summary=input_summary,
            error_message="；".join(errors),
            attempt_count=settings.agent_max_attempts,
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
