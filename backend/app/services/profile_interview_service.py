from __future__ import annotations

import json
import re
from datetime import datetime
from hashlib import sha1

from sqlalchemy.orm import Session

from app.ai.providers.factory import create_llm_provider
from app.core.config import settings
from app.db.base import Base
from app.models.profile import ProfileInterviewRecord
from app.schemas.growth import (
    BasicProfileUpsert,
    ProfileEvidenceCreate,
    ProfileInterviewConfirmResponse,
    ProfileInterviewEvidenceSuggestion,
    ProfileInterviewRequest,
    ProfileInterviewResponse,
)
from app.services.growth_service import GrowthService

DIMENSIONS = [
    "算法基础",
    "工程实践",
    "AI 应用开发",
    "表达与协作",
    "学习投入与自驱",
    "知识掌握稳定性",
]


class ProfileInterviewService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.growth = GrowthService(db)
        Base.metadata.create_all(bind=self.db.get_bind())

    def interview(
        self,
        student_id: str,
        payload: ProfileInterviewRequest,
    ) -> ProfileInterviewResponse:
        current = self._current_profile(student_id)
        proposed, provider = self._extract_profile(current, payload)
        current_data = current.model_dump(mode="json")
        proposed_data = proposed.model_dump(mode="json")
        changed_fields = [
            key for key, value in proposed_data.items() if value != current_data.get(key)
        ]
        evidence = self._evidence_suggestions(payload.message)
        interview_id = self._interview_id(student_id, payload)
        assistant_message = self._assistant_message(changed_fields)
        response = ProfileInterviewResponse(
            interview_id=interview_id,
            student_id=student_id,
            assistant_message=assistant_message,
            proposed_profile=proposed,
            changed_fields=changed_fields,
            evidence_suggestions=evidence,
            extraction_provider=provider,
        )
        transcript = [item.model_dump(mode="json") for item in payload.history]
        transcript.append({"role": "user", "content": payload.message})
        transcript.append({"role": "assistant", "content": assistant_message})
        record = self.db.get(ProfileInterviewRecord, interview_id)
        if record is None:
            record = ProfileInterviewRecord(id=interview_id, student_id=student_id)
            self.db.add(record)
        record.status = "pending"
        record.transcript_json = transcript
        record.suggestion_json = response.model_dump(mode="json")
        record.provider = provider
        self.db.commit()
        return response

    def confirm(
        self,
        student_id: str,
        interview_id: str,
        accepted: bool,
    ) -> ProfileInterviewConfirmResponse | None:
        record = self.db.get(ProfileInterviewRecord, interview_id)
        if record is None or record.student_id != student_id:
            return None
        if not accepted:
            record.status = "rejected"
            record.confirmed_at = datetime.utcnow()
            self.db.commit()
            return ProfileInterviewConfirmResponse(
                interview_id=interview_id,
                status="rejected",
                accepted_evidence_count=0,
                profile=self.growth.get_profile(student_id),
            )

        suggestion = ProfileInterviewResponse.model_validate(record.suggestion_json)
        self.growth.upsert_basic_profile(student_id, suggestion.proposed_profile)
        for item in suggestion.evidence_suggestions:
            self.growth.add_profile_evidence(
                student_id,
                ProfileEvidenceCreate(
                    dimension=item.dimension,
                    source_type="profile_interview",
                    source_title=f"画像访谈 {interview_id}",
                    evidence_text=item.evidence_text,
                    confidence=item.confidence,
                ),
            )
        record.status = "confirmed"
        record.confirmed_at = datetime.utcnow()
        self.db.commit()
        return ProfileInterviewConfirmResponse(
            interview_id=interview_id,
            status="confirmed",
            accepted_evidence_count=len(suggestion.evidence_suggestions),
            profile=self.growth.get_profile(student_id),
        )

    def _current_profile(self, student_id: str) -> BasicProfileUpsert:
        stored = self.growth._stored_profile_input(student_id)
        if stored is not None:
            return stored
        profile = self.growth.get_profile(student_id)
        summary = profile.profile_summary
        if summary is None:
            return BasicProfileUpsert(student_name=profile.student_name)
        return BasicProfileUpsert(
            student_name=profile.student_name,
            grade=summary.grade,
            major=summary.major,
            course_foundation=summary.course_foundation,
            skill_tags=summary.skill_tags,
            project_experiences=summary.project_experiences,
            competition_experiences=summary.competition_experiences,
            target_direction=summary.target_direction,
            weekly_hours=summary.weekly_hours,
            github_url=summary.github_url,
        )

    def _extract_profile(
        self,
        current: BasicProfileUpsert,
        payload: ProfileInterviewRequest,
    ) -> tuple[BasicProfileUpsert, str]:
        if settings.llm_provider.strip().lower() in {"xfyun", "xfyun_spark", "spark"}:
            try:
                provider = create_llm_provider()
                raw = provider.chat(
                    [
                        {
                            "role": "system",
                            "content": (
                                "你是学生画像抽取 Agent。仅从学生原话抽取字段，"
                                "不能推断未陈述信息。返回严格 JSON。"
                            ),
                        },
                        {
                            "role": "user",
                            "content": self._extraction_prompt(current, payload),
                        },
                    ]
                )
                extracted = self._parse_json(raw)
                merged = self._merge_profile(current, extracted)
                return merged, f"xfyun_spark:{settings.xfyun_spark_model}"
            except Exception:
                pass
        return self._heuristic_extract(current, payload.message), "rules_fallback"

    def _extraction_prompt(
        self,
        current: BasicProfileUpsert,
        payload: ProfileInterviewRequest,
    ) -> str:
        history = "\n".join(f"{item.role}: {item.content}" for item in payload.history[-8:])
        return "\n".join(
            [
                f"当前画像：{current.model_dump_json()}",
                f"历史访谈：{history or '无'}",
                f"学生最新回答：{payload.message}",
                "只返回学生明确表达且需要新增或修改的字段。可用字段：",
                "grade, major, course_foundation, skill_tags, project_experiences,",
                "competition_experiences, target_direction, weekly_hours, github_url。",
                "数组字段必须是字符串数组；weekly_hours 必须是 1 到 40 的整数。",
            ]
        )

    def _parse_json(self, raw: str) -> dict:
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("画像抽取结果不包含 JSON")
        result = json.loads(raw[start : end + 1])
        if not isinstance(result, dict):
            raise ValueError("画像抽取结果必须是对象")
        return result

    def _merge_profile(self, current: BasicProfileUpsert, extracted: dict) -> BasicProfileUpsert:
        allowed = set(BasicProfileUpsert.model_fields) - {"student_name"}
        merged = current.model_dump(mode="json")
        for key, value in extracted.items():
            if key in allowed and value not in (None, "", []):
                merged[key] = value
        return BasicProfileUpsert.model_validate(merged)

    def _heuristic_extract(self, current: BasicProfileUpsert, message: str) -> BasicProfileUpsert:
        merged = current.model_dump(mode="json")
        hours = re.search(r"(?:每周|一周).*?(\d{1,2})\s*(?:个)?小时", message)
        if hours:
            merged["weekly_hours"] = max(1, min(40, int(hours.group(1))))
        grade = re.search(r"大[一二三四五]|研[一二三]", message)
        if grade:
            merged["grade"] = grade.group(0)
        if "计算机科学与技术" in message:
            merged["major"] = "计算机科学与技术"
        elif "软件工程" in message:
            merged["major"] = "软件工程"

        skill_keywords = [
            "Python",
            "Java",
            "C++",
            "React",
            "FastAPI",
            "Flask",
            "RAG",
            "LangGraph",
            "大模型",
            "Docker",
        ]
        skills = list(merged["skill_tags"])
        for keyword in skill_keywords:
            if keyword.lower() in message.lower() and keyword not in skills:
                skills.append(keyword)
        merged["skill_tags"] = skills

        if any(keyword in message for keyword in ["AI", "人工智能", "大模型", "RAG"]):
            merged["target_direction"] = "AI 应用开发 / 个性化学习智能体"
        if "数据结构" in message and "数据结构" not in merged["course_foundation"]:
            merged["course_foundation"].append("数据结构")
        if "算法" in message and "算法基础" not in merged["course_foundation"]:
            merged["course_foundation"].append("算法基础")
        if "项目" in message and message not in merged["project_experiences"]:
            merged["project_experiences"].append(message[:180])
        if any(keyword in message for keyword in ["比赛", "竞赛", "软件杯", "蓝桥杯"]):
            if message not in merged["competition_experiences"]:
                merged["competition_experiences"].append(message[:180])
        return BasicProfileUpsert.model_validate(merged)

    def _evidence_suggestions(
        self,
        message: str,
    ) -> list[ProfileInterviewEvidenceSuggestion]:
        excerpt = message.strip().replace("\n", " ")[:220]
        return [
            ProfileInterviewEvidenceSuggestion(
                dimension=dimension,
                evidence_text=f"学生在画像访谈中自述：{excerpt}",
                confidence=0.62,
            )
            for dimension in DIMENSIONS
        ]

    def _assistant_message(self, changed_fields: list[str]) -> str:
        if changed_fields:
            return (
                "我已从你的回答中提取画像建议，涉及："
                + "、".join(changed_fields)
                + "。请检查下方建议，确认后才会写入正式画像。"
            )
        return (
            "这段回答暂未产生明确字段变化。可以继续说明你的专业年级、课程基础、"
            "项目或竞赛经历、学习目标，以及每周可投入时间。"
        )

    def _interview_id(self, student_id: str, payload: ProfileInterviewRequest) -> str:
        raw = (
            f"{student_id}:{payload.message}:{len(payload.history)}:"
            f"{datetime.utcnow().isoformat()}"
        )
        return f"profile_interview_{sha1(raw.encode()).hexdigest()[:12]}"
