from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.knowledge import (
    KnowledgeDocumentCreate,
    KnowledgeDocumentsResponse,
    KnowledgeDocumentStatusUpdate,
    KnowledgeDocumentUpdate,
    KnowledgeDocumentUpsertResponse,
    KnowledgeDocumentVersionsResponse,
    KnowledgeSearchResponse,
)
from app.services.auth_service import AuthService
from app.services.knowledge_service import KnowledgeService

router = APIRouter()


@router.get("/documents", response_model=KnowledgeDocumentsResponse)
def list_documents(db: Session = Depends(get_db)) -> KnowledgeDocumentsResponse:
    return KnowledgeService(db).list_documents()


@router.post("/documents", response_model=KnowledgeDocumentUpsertResponse)
def create_document(
    payload: KnowledgeDocumentCreate,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> KnowledgeDocumentUpsertResponse:
    _ensure_admin(authorization, db)
    return KnowledgeService(db).create_document(payload)


@router.put("/documents/{document_id}", response_model=KnowledgeDocumentUpsertResponse)
def update_document(
    document_id: str,
    payload: KnowledgeDocumentUpdate,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> KnowledgeDocumentUpsertResponse:
    _ensure_admin(authorization, db)
    try:
        return KnowledgeService(db).update_document(document_id, payload)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.patch("/documents/{document_id}/status", response_model=KnowledgeDocumentUpsertResponse)
def update_document_status(
    document_id: str,
    payload: KnowledgeDocumentStatusUpdate,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> KnowledgeDocumentUpsertResponse:
    _ensure_admin(authorization, db)
    try:
        return KnowledgeService(db).update_document_status(document_id, payload)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/documents/{document_id}/versions", response_model=KnowledgeDocumentVersionsResponse)
def list_document_versions(
    document_id: str,
    db: Session = Depends(get_db),
) -> KnowledgeDocumentVersionsResponse:
    try:
        return KnowledgeService(db).list_versions(document_id)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/search", response_model=KnowledgeSearchResponse)
def search_knowledge(
    q: str = Query(min_length=1),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> KnowledgeSearchResponse:
    return KnowledgeService(db).search(q, limit)


def _ensure_admin(authorization: str | None, db: Session) -> None:
    account = AuthService(db).current_account(authorization)
    if account.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can maintain knowledge documents",
        )
