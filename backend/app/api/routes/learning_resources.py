from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.api.routes.growth import ensure_student_access
from app.db.session import get_db
from app.schemas.learning_resources import LearningResourceBundle, LearningResourceGenerateRequest
from app.services.learning_resource_service import LearningResourceService

router = APIRouter()


@router.post("/generate", response_model=LearningResourceBundle)
def generate_learning_resources(
    payload: LearningResourceGenerateRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceBundle:
    ensure_student_access(payload.student_id, authorization, db)
    return LearningResourceService(db).generate(payload)

