from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utc_now
from app.db.base import Base


class LearningResourceBundleRecord(Base):
    __tablename__ = "learning_resource_bundles"

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"resource_record_{uuid4().hex}",
    )
    bundle_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    course_name: Mapped[str] = mapped_column(String(200), nullable=False)
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    generation_provider: Mapped[str] = mapped_column(String(100), nullable=False)
    generation_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    bundle_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)


class LearningResourceInteractionRecord(Base):
    __tablename__ = "learning_resource_interactions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    record_id: Mapped[str | None] = mapped_column(String(64), index=True)
    bundle_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    correct_rate: Mapped[float | None] = mapped_column(Float)
    rating: Mapped[float | None] = mapped_column(Float)
    feedback: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)


class ModelCallAuditRecord(Base):
    __tablename__ = "model_call_audits"

    id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
        default=lambda: f"model_call_{uuid4().hex}",
    )
    record_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    bundle_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    student_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    input_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    output_chars: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)
