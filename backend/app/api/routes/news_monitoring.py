from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access_scope import GeographyLevel, GeographyScope, ScopeRequirement
from app.core.permissions import require_permission
from app.core.scope_authorization import get_scope_resolver, has_scope_administration_bypass, require_scoped_access, resolve_scope_grants
from app.db.session import get_db
from app.models import User
from app.models.news_ingestion import NewsIngestionJob
from app.repositories.news_monitoring import NewsMonitoringRepository
from app.schemas.news_monitoring import NewsItemCreate, NewsItemResponse, NewsSourceCreate, NewsSourceResponse, NewsSourceUpdate, NewsIngestionJobCreate, NewsIngestionJobAccepted, NewsIngestionJobCancelled
from app.services.audit import create_audit_log
from app.services.permissions import user_has_permission, user_is_super_admin
from app.services.news_monitoring import NewsMonitoringService
from app.repositories.news_ingestion import PostgresNewsIngestionStore
from app.services.news_ingestion_contracts import NewsIngestionPermanentError

router = APIRouter(prefix="/api/v1/news-monitoring", tags=["News Monitoring"])


def get_service(db: Session = Depends(get_db)):
    return NewsMonitoringService(NewsMonitoringRepository(db))


@router.get("/sources", response_model=list[NewsSourceResponse])
def list_sources(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    service: NewsMonitoringService = Depends(get_service),
    current_user: User = Depends(require_permission("news_monitoring.view")),
):
    if include_inactive and not (
        user_is_super_admin(db, current_user.id)
        or user_has_permission(db, current_user.id, "news_monitoring.manage")
    ):
        raise HTTPException(status_code=403, detail="You do not have permission to view inactive news sources.")
    return service.repository.list_sources(include_inactive)


@router.post("/sources", response_model=NewsSourceResponse, status_code=status.HTTP_201_CREATED)
def create_source(
    payload: NewsSourceCreate, request: Request, db: Session = Depends(get_db),
    service: NewsMonitoringService = Depends(get_service),
    current_user: User = Depends(require_permission("news_monitoring.manage")),
):
    try:
        source = service.create_source(payload, current_user.id)
        db.flush()
        create_audit_log(
            db=db, user_id=current_user.id, action="NEWS_SOURCE_CREATED",
            module="NEWS_MONITORING", record_id=str(source.id),
            description="News source registered",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="NEWS_MONITORING", target_type="NEWS_SOURCE",
            target_id=str(source.id),
            after_data={"source_type": source.source_type, "language": source.language},
        )
        db.commit()
        return source
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="News source already exists")
    except Exception:
        db.rollback()
        raise


@router.patch("/sources/{source_id}", response_model=NewsSourceResponse)
def update_source(
    source_id: UUID, payload: NewsSourceUpdate, request: Request,
    db: Session = Depends(get_db),
    service: NewsMonitoringService = Depends(get_service),
    current_user: User = Depends(require_permission("news_monitoring.manage")),
):
    try:
        source = service.repository.get_source(source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="News source not found")
        before = {"name": source.name, "language": source.language, "is_active": source.is_active}
        updated = service.update_source(source_id, payload)
        db.flush()
        create_audit_log(
            db=db, user_id=current_user.id, action="NEWS_SOURCE_UPDATED",
            module="NEWS_MONITORING", record_id=str(updated.id),
            description="News source metadata or activation status updated",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="NEWS_MONITORING", target_type="NEWS_SOURCE",
            target_id=str(updated.id), before_data=before,
            after_data={"name": updated.name, "language": updated.language, "is_active": updated.is_active},
        )
        db.commit()
        return updated
    except Exception:
        db.rollback()
        raise


@router.get("/items", response_model=list[NewsItemResponse])
def list_items(
    constituency_id: UUID | None = None,
    language: str | None = Query(default=None, pattern=r"^(mr|hi|en|unknown)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    service: NewsMonitoringService = Depends(get_service),
    current_user: User = Depends(require_permission("news_monitoring.view")),
    scope_resolver=Depends(get_scope_resolver),
):
    super_admin = has_scope_administration_bypass(current_user.id, scope_resolver)
    grants = () if super_admin else resolve_scope_grants(current_user.id, scope_resolver)
    return service.repository.list_items(
        constituency_id=constituency_id,
        language=language,
        limit=limit,
        offset=offset,
        grants=grants,
        super_admin=super_admin,
    )


@router.post("/items", response_model=NewsItemResponse, status_code=status.HTTP_201_CREATED)
def capture_item(
    payload: NewsItemCreate, request: Request, db: Session = Depends(get_db),
    service: NewsMonitoringService = Depends(get_service),
    current_user: User = Depends(require_permission("news_monitoring.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    try:
        require_scoped_access(
            user_id=current_user.id, resolver=scope_resolver,
            requirement=ScopeRequirement(geography=GeographyScope(
                GeographyLevel.CONSTITUENCY, str(payload.constituency_id)
            )),
        )
        item = service.capture_item(payload, current_user.id)
        db.flush()
        create_audit_log(
            db=db, user_id=current_user.id, action="NEWS_ITEM_CAPTURED",
            module="NEWS_MONITORING", record_id=str(item.id),
            description="News item metadata captured",
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
            user_agent=request.headers.get("user-agent"),
            event_category="NEWS_MONITORING", target_type="NEWS_ITEM",
            target_id=str(item.id),
            after_data={"source_id": str(item.source_id), "language": item.language,
                        "constituency_id": str(item.constituency_id)},
        )
        db.commit()
        return item
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This news URL has already been captured")
    except Exception:
        db.rollback()
        raise


@router.post(
    "/sources/{source_id}/ingestion-jobs",
    response_model=NewsIngestionJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def enqueue_rss_ingestion(
    source_id: UUID,
    payload: NewsIngestionJobCreate,
    current_user: User = Depends(require_permission("news_monitoring.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    require_scoped_access(
        user_id=current_user.id,
        resolver=scope_resolver,
        requirement=ScopeRequirement(geography=GeographyScope(
            GeographyLevel.CONSTITUENCY, str(payload.constituency_id)
        )),
    )
    store = PostgresNewsIngestionStore()
    try:
        job_id = await store.enqueue(
            source_id=source_id,
            requested_by_id=current_user.id,
            captured_by_id=current_user.id,
            constituency_id=payload.constituency_id,
            area_id=payload.area_id,
            max_attempts=payload.max_attempts,
        )
    except NewsIngestionPermanentError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return NewsIngestionJobAccepted(job_id=job_id)


@router.post(
    "/ingestion-jobs/{job_id}/cancel",
    response_model=NewsIngestionJobCancelled,
)
async def cancel_rss_ingestion(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("news_monitoring.manage")),
    scope_resolver=Depends(get_scope_resolver),
):
    job = db.get(NewsIngestionJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    require_scoped_access(
        user_id=current_user.id,
        resolver=scope_resolver,
        requirement=ScopeRequirement(geography=GeographyScope(
            GeographyLevel.CONSTITUENCY, str(job.constituency_id)
        )),
    )
    store = PostgresNewsIngestionStore()
    cancelled = await store.cancel(job_id, actor_id=current_user.id)
    if not cancelled:
        raise HTTPException(status_code=409, detail="Job is not active or could not be cancelled")
    return NewsIngestionJobCancelled(job_id=job_id)
