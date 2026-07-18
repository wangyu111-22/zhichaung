from typing import Literal

from pydantic import BaseModel, Field


class LearningResourceGenerateRequest(BaseModel):
    student_id: str = "student_001"
    course_name: str = Field(default="人工智能应用开发", min_length=2)
    topic: str = Field(default="RAG 检索增强生成", min_length=2)
    learning_goal: str = Field(default="理解 RAG 工作流并完成一个带引用的问答原型", min_length=4)
    preferred_style: str = "图解 + 代码实践"
    difficulty: str = "进阶"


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


class ResourceSafetyReview(BaseModel):
    passed: bool
    checks: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    reviewer: str = "可信审校 Agent"
    review_summary: str = ""


class LearningResourceBundle(BaseModel):
    bundle_id: str
    student_id: str
    course_name: str
    topic: str
    learning_goal: str
    personalization_basis: list[str] = Field(default_factory=list)
    agent_trace: list[ResourceAgentTrace] = Field(default_factory=list)
    resources: list[GeneratedLearningResource] = Field(default_factory=list)
    safety_review: ResourceSafetyReview
    generation_provider: str = "template"
    fallback_reason: str | None = None
    generation_status: str = "completed"
    ai_generated: bool = True
    generated_at: str | None = None


class LearningResourceBundleListResponse(BaseModel):
    student_id: str
    bundles: list[LearningResourceBundle] = Field(default_factory=list)


class LearningResourceFeedbackRequest(BaseModel):
    student_id: str
    bundle_id: str
    resource_id: str
    action: Literal["viewed", "completed", "exercise_submitted"] = "completed"
    correct_rate: float | None = Field(default=None, ge=0, le=1)
    rating: float | None = Field(default=None, ge=1, le=5)
    feedback: str | None = Field(default=None, max_length=1000)


class LearningResourceFeedbackResponse(BaseModel):
    interaction_id: str
    student_id: str
    resource_id: str
    action: str
    updated_dimensions: list[str] = Field(default_factory=list)
    next_recommendation: str
