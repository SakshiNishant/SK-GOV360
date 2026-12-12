import logging
from typing import Optional
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.core.access_scope import (
    GeographyLevel,
    GeographyScope,
    OrganizationLevel,
    OrganizationScope,
    ScopeGrant,
    ScopeRequirement,
)
from app.core.scope_authorization import (
    get_scope_resolver,
    has_scope_administration_bypass,
    require_scoped_access,
    resolve_scope_grants,
)
from app.contracts.data_access import document_scope_requirement
from app.db.session import get_db
from app.models import (
    Document,
    DocumentCategory,
    DocumentVersion,
    User,
)
from app.services.audit import create_audit_log
from app.services.document_processing.job_service import (
    enqueue_document_processing_job,
)
from app.services.document_storage import (
    DocumentStorageError,
    DocumentStorageManager,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/v1/documents",
    tags=["Document Intelligence"],
)

storage = DocumentStorageManager()


def _safe_filename(filename: Optional[str]) -> str:
    if not filename or "\x00" in filename:
        raise HTTPException(
            status_code=400,
            detail="A valid filename is required.",
        )

    safe_name = filename.replace("\\", "/").split("/")[-1].strip()

    if not safe_name or len(safe_name) > 255:
        raise HTTPException(
            status_code=400,
            detail="Invalid filename.",
        )

    return safe_name


def _document_data(document: Document) -> dict:
    return {
        "id": str(document.id),
        "title": document.title,
        "description": document.description,
        "category_id": (
            str(document.category_id) if document.category_id else None
        ),
        "language": document.language,
        "status": document.status,
        "created_by": str(document.created_by),
        "created_at": (
            document.created_at.isoformat()
            if document.created_at else None
        ),
        "updated_at": (
            document.updated_at.isoformat()
            if document.updated_at else None
        ),
    }


def _version_data(version: DocumentVersion) -> dict:
    return {
        "id": str(version.id),
        "document_id": str(version.document_id),
        "version_number": version.version_number,
        "original_filename": version.original_filename,
        "mime_type": version.mime_type,
        "file_size_bytes": version.file_size_bytes,
        "sha256": version.sha256,
        "processing_status": version.processing_status,
        "uploaded_by": str(version.uploaded_by),
        "created_at": (
            version.created_at.isoformat()
            if version.created_at else None
        ),
    }


def _record_document_audit(
    db: Session,
    current_user: User,
    request: Request,
    action: str,
    document_id: UUID,
    description: str,
    event_metadata: dict | None = None,
) -> None:
    create_audit_log(
        db=db,
        user_id=current_user.id,
        action=action,
        module="DOCUMENTS",
        record_id=str(document_id),
        description=description,
        ip_address=request.client.host if request.client else None,
        request_id=request.state.request_id,
        user_agent=request.headers.get("user-agent", "")[:500] or None,
        event_category="DOCUMENT",
        severity="INFO",
        outcome="SUCCESS",
        target_type="DOCUMENT",
        target_id=str(document_id),
        event_metadata=event_metadata or {},
    )


def _rollback_and_remove(
    db: Session,
    storage_key: str | None,
    *,
    committed: bool = False,
) -> None:
    # Once commit starts, its outcome may be uncertain. Preserve the file.
    if committed:
        try:
            db.rollback()
        except Exception:
            logger.warning(
                "Document rollback after uncertain commit failed.",
                exc_info=True,
            )

        logger.warning(
            "Document commit succeeded or has an uncertain outcome; "
            "preserving stored file."
        )
        return

    try:
        db.rollback()
    except Exception:
        logger.exception("Document database rollback failed.")

    if storage_key:
        try:
            storage.delete(storage_key)
        except Exception:
            logger.exception(
                "Document storage cleanup failed for key %s.",
                storage_key,
            )


def _check_category(
    db: Session,
    category_id: UUID | None,
) -> None:
    if category_id is None:
        return

    category = db.get(DocumentCategory, category_id)

    if category is None or not category.is_active:
        raise HTTPException(
            status_code=400,
            detail="The selected document category is unavailable.",
        )


def _document_scope_metadata(
    *, geography_level, constituency_id, geography_name,
    organization_level, department_id, office_id,
):
    """Normalize the existing JSON metadata access-scope shape."""
    if geography_level is None:
        if constituency_id is not None or geography_name is not None:
            raise HTTPException(status_code=422, detail="Invalid document geography scope.")
        geography = None
    elif geography_level == GeographyLevel.CONSTITUENCY:
        if constituency_id is None or geography_name is not None:
            raise HTTPException(status_code=422, detail="Invalid document geography scope.")
        geography = GeographyScope(GeographyLevel(geography_level), str(constituency_id))
    elif geography_level in {GeographyLevel.DISTRICT, GeographyLevel.STATE}:
        if not geography_name or constituency_id is not None:
            raise HTTPException(status_code=422, detail="Invalid document geography scope.")
        geography = GeographyScope(GeographyLevel(geography_level), geography_name)
    else:
        raise HTTPException(status_code=422, detail="Invalid document geography scope.")

    if organization_level is None:
        if department_id is not None or office_id is not None:
            raise HTTPException(status_code=422, detail="Invalid document organization scope.")
        organization = None
    elif organization_level == OrganizationLevel.DEPARTMENT:
        if department_id is None or office_id is not None:
            raise HTTPException(status_code=422, detail="Invalid document organization scope.")
        organization = OrganizationScope(OrganizationLevel(organization_level), str(department_id))
    elif organization_level == OrganizationLevel.OFFICE:
        if office_id is None or department_id is not None:
            raise HTTPException(status_code=422, detail="Invalid document organization scope.")
        organization = OrganizationScope(OrganizationLevel(organization_level), str(office_id))
    else:
        raise HTTPException(status_code=422, detail="Invalid document organization scope.")

    if geography is None and organization is None:
        return None
    return {
        "geography": ({"level": geography.level.value, "identifier": geography.identifier}
                      if geography else None),
        "organization": ({"level": organization.level.value, "identifier": organization.identifier}
                         if organization else None),
    }


def _document_requirement(document: Document) -> ScopeRequirement:
    requirement = document_scope_requirement(document)
    if requirement is None:
        raise HTTPException(status_code=403, detail="Access denied")
    return requirement


def _require_document_scope(document: Document, current_user: User, resolver) -> None:
    if has_scope_administration_bypass(current_user.id, resolver):
        return
    require_scoped_access(
        user_id=current_user.id,
        resolver=resolver,
        requirement=_document_requirement(document),
    )


def _document_scope_predicate(grant: ScopeGrant):
    metadata = Document.document_metadata["access_scope"]
    geo_level = metadata["geography"]["level"].as_string()
    geo_id = metadata["geography"]["identifier"].as_string()
    org_level = metadata["organization"]["level"].as_string()
    org_id = metadata["organization"]["identifier"].as_string()
    clauses = []
    if grant.geography is None:
        clauses.extend((geo_level.is_(None), geo_id.is_(None)))
    else:
        clauses.extend((
            geo_level == grant.geography.level.value,
            geo_id == grant.geography.identifier,
        ))
    if grant.organization is None:
        clauses.extend((org_level.is_(None), org_id.is_(None)))
    else:
        clauses.extend((
            org_level == grant.organization.level.value,
            org_id == grant.organization.identifier,
        ))
    if grant.record_ids:
        try:
            clauses.append(Document.id.in_([UUID(value) for value in grant.record_ids]))
        except ValueError:
            return None
    return and_(*clauses)


def _apply_document_list_scope(statement, current_user: User, resolver):
    if has_scope_administration_bypass(current_user.id, resolver):
        return statement
    grants = resolve_scope_grants(current_user.id, resolver)
    predicates = [predicate for grant in grants
                  if (predicate := _document_scope_predicate(grant)) is not None]
    if not predicates:
        raise HTTPException(status_code=403, detail="Access denied")
    return statement.where(or_(*predicates))


@router.post("/upload", status_code=status.HTTP_201_CREATED)
def upload_document(
    request: Request,
    title: str = Form(..., min_length=1, max_length=300),
    description: str | None = Form(None),
    category_id: UUID | None = Form(None),
    geography_level: GeographyLevel | None = Form(None),
    constituency_id: UUID | None = Form(None),
    geography_name: str | None = Form(None, max_length=150),
    organization_level: OrganizationLevel | None = Form(None),
    department_id: UUID | None = Form(None),
    office_id: UUID | None = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_permission("documents.manage")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    stored = None
    commit_started = False

    try:
        clean_title = title.strip()

        if not clean_title:
            raise HTTPException(
                status_code=400,
                detail="Document title cannot be empty.",
            )

        original_filename = _safe_filename(file.filename)

        access_scope = _document_scope_metadata(
            geography_level=geography_level,
            constituency_id=constituency_id,
            geography_name=geography_name,
            organization_level=organization_level,
            department_id=department_id,
            office_id=office_id,
        )
        if access_scope is None:
            if not has_scope_administration_bypass(current_user.id, scope_resolver):
                raise HTTPException(status_code=403, detail="Access denied")
        else:
            provisional = Document(document_metadata={
                "access_scope": access_scope,
                "data_classification": "unclassified",
            })
            _require_document_scope(provisional, current_user, scope_resolver)

        _check_category(db, category_id)

        document = Document(
            title=clean_title,
            description=description,
            category_id=category_id,
            language="mr",
            status="draft",
            created_by=current_user.id,
            updated_by=current_user.id,
            document_metadata={
                "access_scope": access_scope,
                "data_classification": "unclassified",
            },
        )

        db.add(document)
        db.flush()

        stored = storage.store_file(
            source=file.file,
            original_filename=original_filename,
            declared_mime=file.content_type,
        )

        version = DocumentVersion(
            document_id=document.id,
            version_number=1,
            original_filename=original_filename,
            storage_key=stored.storage_key,
            mime_type=stored.mime_type,
            file_size_bytes=stored.file_size_bytes,
            sha256=stored.sha256,
            processing_status="pending",
            uploaded_by=current_user.id,
        )

        db.add(version)
        db.flush()
        enqueue_document_processing_job(db=db, version=version)

        _record_document_audit(
            db=db,
            current_user=current_user,
            request=request,
            action="DOCUMENT_UPLOAD",
            document_id=document.id,
            description="Document uploaded successfully.",
            event_metadata={
                "version_number": 1,
                "file_size_bytes": stored.file_size_bytes,
                "mime_type": stored.mime_type,
                "sha256": stored.sha256,
            },
        )

        db.refresh(document)
        db.refresh(version)

        response_data = {
            "message": "Document uploaded successfully.",
            "document": _document_data(document),
            "version": _version_data(version),
        }

        commit_started = True
        db.commit()

        return response_data

    except HTTPException:
        _rollback_and_remove(
            db,
            stored.storage_key if stored else None,
            committed=commit_started,
        )
        raise

    except DocumentStorageError as exc:
        _rollback_and_remove(
            db,
            stored.storage_key if stored else None,
            committed=commit_started,
        )
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        _rollback_and_remove(
            db,
            stored.storage_key if stored else None,
            committed=commit_started,
        )
        raise HTTPException(
            status_code=500,
            detail="Document upload could not be completed.",
        ) from exc

    finally:
        file.file.close()


@router.post(
    "/{document_id}/versions",
    status_code=status.HTTP_201_CREATED,
)
def upload_document_version(
    document_id: UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_permission("documents.manage")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    stored = None
    commit_started = False

    try:
        original_filename = _safe_filename(file.filename)

        document = db.scalar(
            select(Document)
            .where(
                Document.id == document_id,
                Document.status != "deleted",
            )
            .with_for_update()
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        _require_document_scope(document, current_user, scope_resolver)

        if document.status == "archived":
            raise HTTPException(
                status_code=409,
                detail="Archived documents cannot receive new versions.",
            )

        latest_version = db.scalar(
            select(func.max(DocumentVersion.version_number))
            .where(DocumentVersion.document_id == document_id)
        )

        next_version_number = (latest_version or 0) + 1

        stored = storage.store_file(
            source=file.file,
            original_filename=original_filename,
            declared_mime=file.content_type,
        )

        version = DocumentVersion(
            document_id=document.id,
            version_number=next_version_number,
            original_filename=original_filename,
            storage_key=stored.storage_key,
            mime_type=stored.mime_type,
            file_size_bytes=stored.file_size_bytes,
            sha256=stored.sha256,
            processing_status="pending",
            uploaded_by=current_user.id,
        )

        document.updated_by = current_user.id
        db.add(version)
        db.flush()
        enqueue_document_processing_job(db=db, version=version)

        _record_document_audit(
            db=db,
            current_user=current_user,
            request=request,
            action="DOCUMENT_VERSION_UPLOAD",
            document_id=document.id,
            description="New document version uploaded.",
            event_metadata={
                "version_number": next_version_number,
                "file_size_bytes": stored.file_size_bytes,
                "mime_type": stored.mime_type,
                "sha256": stored.sha256,
            },
        )

        db.refresh(version)

        response_data = {
            "message": "Document version uploaded successfully.",
            "version": _version_data(version),
        }

        commit_started = True
        db.commit()

        return response_data

    except HTTPException:
        _rollback_and_remove(
            db,
            stored.storage_key if stored else None,
            committed=commit_started,
        )
        raise

    except DocumentStorageError as exc:
        _rollback_and_remove(
            db,
            stored.storage_key if stored else None,
            committed=commit_started,
        )
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        _rollback_and_remove(
            db,
            stored.storage_key if stored else None,
            committed=commit_started,
        )
        raise HTTPException(
            status_code=500,
            detail="Document version upload could not be completed.",
        ) from exc

    finally:
        file.file.close()


@router.get("/")
def list_documents(
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(
        require_permission("documents.view")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    if skip < 0 or limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400,
            detail="Invalid pagination values.",
        )

    statement = select(Document).where(Document.status != "deleted")
    statement = _apply_document_list_scope(statement, current_user, scope_resolver)
    statement = statement.order_by(Document.created_at.desc()).offset(skip).limit(limit)

    documents = db.execute(statement).scalars().all()

    return {
        "items": [_document_data(item) for item in documents],
        "skip": skip,
        "limit": limit,
    }


@router.get("/{document_id}")
def get_document(
    document_id: UUID,
    current_user: User = Depends(
        require_permission("documents.view")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.status != "deleted",
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    _require_document_scope(document, current_user, scope_resolver)

    latest_version = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )

    return {
        "document": _document_data(document),
        "latest_version": (
            _version_data(latest_version)
            if latest_version else None
        ),
    }


@router.get("/{document_id}/versions")
def list_document_versions(
    document_id: UUID,
    current_user: User = Depends(
        require_permission("documents.view")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.status != "deleted",
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    _require_document_scope(document, current_user, scope_resolver)

    versions = db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
    ).scalars().all()

    return {
        "document_id": str(document_id),
        "items": [_version_data(item) for item in versions],
    }


def _download_version(
    document: Document,
    version: DocumentVersion,
    request: Request,
    current_user: User,
    db: Session,
):
    try:
        file_path = storage.resolve(version.storage_key)

        _record_document_audit(
            db=db,
            current_user=current_user,
            request=request,
            action="DOCUMENT_DOWNLOAD",
            document_id=document.id,
            description="Document downloaded.",
            event_metadata={
                "version_id": str(version.id),
                "version_number": version.version_number,
                "file_size_bytes": version.file_size_bytes,
            },
        )

        db.commit()

        encoded_filename = quote(
            version.original_filename,
            safe="",
        )

        return FileResponse(
            path=file_path,
            media_type=version.mime_type,
            headers={
                "Content-Disposition": (
                    f"attachment; filename=\"document\"; "
                    f"filename*=UTF-8''{encoded_filename}"
                ),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    except DocumentStorageError as exc:
        db.rollback()
        raise HTTPException(
            status_code=404,
            detail="Stored document file is unavailable.",
        ) from exc

    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Document download could not be completed.",
        ) from exc


@router.get("/{document_id}/download")
def download_latest_document(
    document_id: UUID,
    request: Request,
    current_user: User = Depends(
        require_permission("documents.view")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.status != "deleted",
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    _require_document_scope(document, current_user, scope_resolver)

    version = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )

    if version is None:
        raise HTTPException(
            status_code=404,
            detail="Document version not found.",
        )

    return _download_version(
        document,
        version,
        request,
        current_user,
        db,
    )


@router.get("/{document_id}/versions/{version_id}/download")
def download_specific_document_version(
    document_id: UUID,
    version_id: UUID,
    request: Request,
    current_user: User = Depends(
        require_permission("documents.view")
    ),
    db: Session = Depends(get_db),
    scope_resolver=Depends(get_scope_resolver),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.status != "deleted",
        )
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    _require_document_scope(document, current_user, scope_resolver)

    version = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
        )
    )

    if version is None:
        raise HTTPException(
            status_code=404,
            detail="Document version not found.",
        )

    return _download_version(
        document,
        version,
        request,
        current_user,
        db,
    )
