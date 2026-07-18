from typing import Literal

from pydantic import BaseModel, Field


class LearningResourceGenerateRequest(BaseModel):
    student_id: str = "student_001"
    course_name: str = Field(default="人工智能应用开发", min_length=2)
    topic: str = Field(default="RAG 检索增强生成", min_length=2)
    learning_goal: str = Field(default="理解 RAG 工作流并完成一个带引用的问答原型", min_length=4)
    preferred_style: str = "图解 + 代码实践"
    difficulty: str = "自动"
    plan_id: str | None = None
    plan_week: int | None = Field(default=None, ge=1)


class LearningPathBinding(BaseModel):
    plan_id: str
    plan_goal: str
    week: int
    task_title: str
    task_outcome: str


class LearningResourceRecommendation(BaseModel):
    student_id: str
    recommended_difficulty: str
    recommended_resource_types: list[str] = Field(default_factory=list)
    reason: str
    based_on_interactions: int = 0
    recent_average_correct_rate: float | None = None


class ResourceCitation(BaseModel):
    title: str
    source_type: str
    path: str
    snippet: str


class GeneratedLearningResource(BaseModel):
    resource_id: str
    resource_type: str
    title: str
    summary: str
    content_markdown: str
    difficulty: str
    estimated_minutes: int
    agent_name: str
    citations: list[ResourceCitation] = Field(default_factory=list)
    generation_status: str = "completed"
    review_status: str = "pending"


class ResourceAgentTrace(BaseModel):
    step: int
    agent_name: str
    role: str
    status: str
    output_summary: str
    provider: str = "template"
    duration_ms: int = 0
    input_summary: str | None = None
    error_message: str | None = None
    attempt_count: int = 1


class ResourceSafetyReview(BaseModel):
    passed: bool
    checks: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    reviewer: str = "可信审校 Agent"
    review_summary: str = ""
    review_rounds: int = 1
    repaired_resource_ids: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high"] = "low"
    findings: list[str] = Field(default_factory=list)
    redacted_count: int = 0
    policy_version: str = "zhichuang-safety-2026-07"


class ResourceTeacherReview(BaseModel):
    reviewer_id: str
    reviewer_name: str
    decision: Literal["approved", "rejected"]
    comment: str
    reviewed_at: str


class ResourceModelUsage(BaseModel):
    call_count: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    duration_ms: int = 0
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0


class ModelCallAudit(BaseModel):
    id: str
    record_id: str
    bundle_id: str
    student_id: str
    provider: str
    agent_name: str
    status: str
    attempt: int
    duration_ms: int
    input_chars: int
    output_chars: int
    estimated_input_tokens: int
    estimated_output_tokens: int
    error_type: str | None = None
    created_at: str


class ModelCallAuditListResponse(BaseModel):
    student_id: str
    total: int
    calls: list[ModelCallAudit] = Field(default_factory=list)


class LearningResourceBundle(BaseModel):
    record_id: str
    bundle_id: str
    version: int = 1
    student_id: str
    course_name: str
    topic: str
    learning_goal: str
    path_binding: LearningPathBinding | None = None
    recommendation: LearningResourceRecommendation | None = None
    personalization_basis: list[str] = Field(default_factory=list)
    agent_trace: list[ResourceAgentTrace] = Field(default_factory=list)
    resources: list[GeneratedLearningResource] = Field(default_factory=list)
    safety_review: ResourceSafetyReview
    generation_provider: str = "template"
    fallback_reason: str | None = None
    generation_status: str = "completed"
    ai_generated: bool = True
    generated_at: str | None = None
    review_status: Literal["draft", "pending_review", "approved", "rejected"] = "draft"
    teacher_review: ResourceTeacherReview | None = None
    model_usage: ResourceModelUsage = Field(default_factory=ResourceModelUsage)


class LearningResourceBundleListResponse(BaseModel):
    student_id: str
    total: int = 0
    bundles: list[LearningResourceBundle] = Field(default_factory=list)


class LearningResourceReviewSubmitRequest(BaseModel):
    student_id: str


class LearningResourceReviewRequest(BaseModel):
    student_id: str
    decision: Literal["approved", "rejected"]
    comment: str = Field(min_length=2, max_length=1000)


class LearningResourceReviewQueueResponse(BaseModel):
    total: int
    bundles: list[LearningResourceBundle] = Field(default_factory=list)


class LearningResourceFeedbackRequest(BaseModel):
    student_id: str
    record_id: str | None = None
    bundle_id: str
    resource_id: str
    action: Literal["viewed", "completed", "exercise_submitted"] = "completed"
    correct_rate: float | None = Field(default=None, ge=0, le=1)
    rating: float | None = Field(default=None, ge=1, le=5)
    feedback: str | None = Field(default=None, max_length=1000)


class LearningResourceFeedbackResponse(BaseModel):
    interaction_id: str
    record_id: str
    student_id: str
    resource_id: str
    action: str
    updated_dimensions: list[str] = Field(default_factory=list)
    next_recommendation: str
    recommendation: LearningResourceRecommendation
