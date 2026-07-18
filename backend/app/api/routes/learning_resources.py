import json
from queue import Queue
from threading import Thread

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.ai.providers.xfyun_tts import XfyunTTSError, XfyunTTSProvider
from app.api.routes.growth import ensure_student_access
from app.core.config import settings
from app.db.session import SessionLocal, get_db
from app.schemas.learning_resources import (
    LearningResourceBundle,
    LearningResourceBundleListResponse,
    LearningResourceFeedbackRequest,
    LearningResourceFeedbackResponse,
    LearningResourceGenerateRequest,
    LearningResourceRecommendation,
    LearningResourceReviewQueueResponse,
    LearningResourceReviewRequest,
    LearningResourceReviewSubmitRequest,
    ModelCallAuditListResponse,
)
from app.services.auth_service import AuthService
from app.services.learning_resource_export_service import LearningResourceExportService
from app.services.learning_resource_service import LearningResourceService

router = APIRouter()


@router.get("/model-usage/{student_id}", response_model=ModelCallAuditListResponse)
def get_learning_resource_model_usage(
    student_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> ModelCallAuditListResponse:
    ensure_student_access(student_id, authorization, db)
    account = AuthService(db).current_account(authorization)
    if account.role not in {"teacher", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers or admins can inspect model-call audits",
        )
    return LearningResourceService(db).list_model_calls(student_id)


@router.get("/review-queue", response_model=LearningResourceReviewQueueResponse)
def get_learning_resource_review_queue(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceReviewQueueResponse:
    account = AuthService(db).current_account(authorization)
    if account.role not in {"teacher", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers or admins can review learning resources",
        )
    queue = LearningResourceService(db).list_review_queue()
    accessible = []
    for bundle in queue.bundles:
        try:
            ensure_student_access(bundle.student_id, authorization, db)
            accessible.append(bundle)
        except HTTPException:
            continue
    return LearningResourceReviewQueueResponse(total=len(accessible), bundles=accessible)


@router.post("/generate", response_model=LearningResourceBundle)
def generate_learning_resources(
    payload: LearningResourceGenerateRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceBundle:
    ensure_student_access(payload.student_id, authorization, db)
    try:
        return LearningResourceService(db).generate(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post("/generate-stream")
def stream_learning_resource_generation(
    payload: LearningResourceGenerateRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    ensure_student_access(payload.student_id, authorization, db)
    events: Queue[dict[str, object] | None] = Queue()

    def worker() -> None:
        worker_db = SessionLocal()
        try:
            bundle = LearningResourceService(
                worker_db,
                progress_callback=events.put,
            ).generate(payload)
            events.put(
                {
                    "type": "completed",
                    "message": "资源生成工作流已完成。",
                    "progress": 100,
                    "bundle": bundle.model_dump(mode="json"),
                }
            )
        except ValueError as exc:
            events.put(
                {
                    "type": "error",
                    "message": f"生成请求未通过校验：{exc}",
                    "progress": 100,
                }
            )
        except Exception:
            events.put(
                {
                    "type": "error",
                    "message": "资源生成失败，请稍后重试或改用模板模式。",
                    "progress": 100,
                }
            )
        finally:
            worker_db.close()
            events.put(None)

    Thread(target=worker, daemon=True, name="learning-resource-sse").start()

    def event_stream():
        event_id = 0
        while True:
            event = events.get()
            if event is None:
                break
            event_id += 1
            event_type = str(event.get("type", "progress"))
            data = json.dumps(event, ensure_ascii=False)
            yield f"id: {event_id}\nevent: {event_type}\ndata: {data}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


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
    "/students/{student_id}/recommendation",
    response_model=LearningResourceRecommendation,
)
def get_learning_resource_recommendation(
    student_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceRecommendation:
    ensure_student_access(student_id, authorization, db)
    return LearningResourceService(db).get_recommendation(student_id)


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


@router.get("/records/{record_id}/export/mind-map.svg")
def export_learning_resource_mind_map(
    record_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Response:
    bundle = LearningResourceService(db).get_record_bundle(record_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Learning resource version not found")
    ensure_student_access(bundle.student_id, authorization, db)
    content = LearningResourceExportService().mind_map_svg(bundle)
    return Response(
        content=content,
        media_type="image/svg+xml",
        headers={"Content-Disposition": f'attachment; filename="mind-map-v{bundle.version}.svg"'},
    )


@router.get("/records/{record_id}/export/presentation.pptx")
def export_learning_resource_presentation(
    record_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Response:
    bundle = LearningResourceService(db).get_record_bundle(record_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Learning resource version not found")
    ensure_student_access(bundle.student_id, authorization, db)
    content = LearningResourceExportService().presentation_pptx(bundle)
    return Response(
        content=content,
        media_type=(
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        ),
        headers={"Content-Disposition": f'attachment; filename="learning-v{bundle.version}.pptx"'},
    )


@router.get("/records/{record_id}/export/narration.mp3")
def export_learning_resource_narration(
    record_id: str,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Response:
    bundle = LearningResourceService(db).get_record_bundle(record_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Learning resource version not found")
    ensure_student_access(bundle.student_id, authorization, db)
    export_service = LearningResourceExportService()
    try:
        provider = XfyunTTSProvider(
            app_id=settings.xfyun_tts_app_id,
            api_password=settings.xfyun_tts_api_password.get_secret_value(),
            api_key=settings.xfyun_tts_api_key.get_secret_value(),
            api_secret=settings.xfyun_tts_api_secret.get_secret_value(),
            endpoint=settings.xfyun_tts_endpoint,
            voice=settings.xfyun_tts_voice,
            timeout_seconds=settings.xfyun_tts_timeout_seconds,
        )
        content = provider.synthesize_mp3(export_service.narration_text(bundle))
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except XfyunTTSError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(
        content=content,
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": f'attachment; filename="narration-v{bundle.version}.mp3"'
        },
    )


@router.post(
    "/records/{record_id}/submit-review",
    response_model=LearningResourceBundle,
)
def submit_learning_resource_for_review(
    record_id: str,
    payload: LearningResourceReviewSubmitRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceBundle:
    ensure_student_access(payload.student_id, authorization, db)
    try:
        bundle = LearningResourceService(db).submit_for_review(record_id, payload.student_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if bundle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Learning resource version not found",
        )
    return bundle


@router.post(
    "/records/{record_id}/review",
    response_model=LearningResourceBundle,
)
def review_learning_resource_bundle(
    record_id: str,
    payload: LearningResourceReviewRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> LearningResourceBundle:
    ensure_student_access(payload.student_id, authorization, db)
    account = AuthService(db).current_account(authorization)
    if account.role not in {"teacher", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers or admins can review learning resources",
        )
    try:
        bundle = LearningResourceService(db).review_bundle(
            record_id,
            payload.student_id,
            reviewer_id=account.user_id,
            reviewer_name=account.name,
            decision=payload.decision,
            comment=payload.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if bundle is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Learning resource version not found",
        )
    return bundle
