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


class ResourceAgentTrace(BaseModel):
    step: int
    agent_name: str
    role: str
    status: str
    output_summary: str


class ResourceSafetyReview(BaseModel):
    passed: bool
    checks: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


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
