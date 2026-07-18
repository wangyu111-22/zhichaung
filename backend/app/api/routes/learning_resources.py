from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.routes.growth import ensure_student_access
from app.db.session import get_db
from app.schemas.learning_resources import (
    LearningResourceBundle,
    LearningResourceBundleListResponse,
    LearningResourceFeedbackRequest,
    LearningResourceFeedbackResponse,
    LearningResourceGenerateRequest,
)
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


@router.get(
    "/students/{student_id}",
    response_model=LearningResourceBundleListResponse,
)
def list_learning_resource_bundles(
    student_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceBundleListResponse:
    ensure_student_access(student_id, authorization, db)
    return LearningResourceService(db).list_bundles(student_id)


@router.get(
    "/students/{student_id}/{bundle_id}",
    response_model=LearningResourceBundle,
)
def get_learning_resource_bundle(
    student_id: str,
    bundle_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceBundle:
    ensure_student_access(student_id, authorization, db)
    bundle = LearningResourceService(db).get_bundle(bundle_id, student_id)
    if bundle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Learning resource bundle not found",
        )
    return bundle


@router.post("/feedback", response_model=LearningResourceFeedbackResponse)
def record_learning_resource_feedback(
    payload: LearningResourceFeedbackRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceFeedbackResponse:
    ensure_student_access(payload.student_id, authorization, db)
    response = LearningResourceService(db).record_feedback(payload)
    if response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Learning resource or bundle not found",
        )
    return response
