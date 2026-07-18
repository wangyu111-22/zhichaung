"""Database models will be added here."""
from app.models.assignment import Assignment, AssignmentReport, Rubric, Submission
from app.models.course import ClassGroup, Course, CourseMembership, StudentAcademicProfile
from app.models.evaluation import EvaluationCaseRecord, EvaluationRecordItem
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentVersionRecord
from app.models.learning_resource import (
    LearningResourceBundleRecord,
    LearningResourceInteractionRecord,
    ModelCallAuditRecord,
)
from app.models.plan import (
    Competition,
    LearningPlan,
    TeamPoolStatusRecord,
    TeamRecommendation,
    TeamRequestRecord,
)
from app.models.profile import (
    CapabilityEvidence,
    CapabilityProfile,
    ProfileInterviewRecord,
    StudentProfileRecord,
)
from app.models.task import AgentTask, LearningTaskRecord
from app.models.user import User

__all__ = [
    "AgentTask",
    "Assignment",
    "AssignmentReport",
    "CapabilityEvidence",
    "CapabilityProfile",
    "ProfileInterviewRecord",
    "ClassGroup",
    "Competition",
    "Course",
    "CourseMembership",
    "EvaluationCaseRecord",
    "EvaluationRecordItem",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "KnowledgeDocumentVersionRecord",
    "LearningPlan",
    "LearningResourceBundleRecord",
    "LearningResourceInteractionRecord",
    "ModelCallAuditRecord",
    "LearningTaskRecord",
    "Rubric",
    "Submission",
    "StudentAcademicProfile",
    "StudentProfileRecord",
    "TeamPoolStatusRecord",
    "TeamRecommendation",
    "TeamRequestRecord",
    "User",
]
