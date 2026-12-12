from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query,Request,status
from sqlalchemy.orm import Session
from app.core.access_scope import GeographyLevel,GeographyScope,ScopeRequirement
from app.core.permissions import require_permission
from app.core.scope_authorization import get_scope_resolver,has_scope_administration_bypass,require_scoped_access,resolve_scope_grants
from app.db.session import get_db
from app.models import User
from app.repositories.social_content import SocialContentRepository
from app.schemas.social_content import ContentDraftCreate,ContentDraftUpdate,ContentReview,ContentDraftResponse,ContentVersionResponse,ContentApprovalResponse
from app.services.social_content import SocialContentService
from app.services.audit import create_audit_log

router=APIRouter(prefix="/api/v1/content",tags=["Social Content Approval"])
def _repo(db): return SocialContentRepository(db)
def _service(db): return SocialContentService(_repo(db))
def _scope(item,user,resolver):
    require_scoped_access(user_id=user.id,resolver=resolver,requirement=ScopeRequirement(geography=GeographyScope(GeographyLevel.CONSTITUENCY,str(item.constituency_id))))
def _audit(db,request,user,item,action,after=None):
    create_audit_log(db=db,user_id=user.id,action=action,module="SOCIAL_CONTENT",record_id=str(item.id),description="Social content workflow operation",ip_address=request.client.host if request.client else None,request_id=getattr(request.state,"request_id",None),user_agent=request.headers.get("user-agent"),event_category="CONTENT_APPROVAL",target_type="CONTENT_DRAFT",target_id=str(item.id),after_data=after)

@router.get("",response_model=list[ContentDraftResponse])
def list_content(limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),db:Session=Depends(get_db),user:User=Depends(require_permission("content.view")),resolver=Depends(get_scope_resolver)):
    admin=has_scope_administration_bypass(user.id,resolver); grants=() if admin else resolve_scope_grants(user.id,resolver)
    return _repo(db).list(grants=grants,super_admin=admin,limit=limit,offset=offset)

@router.post("",response_model=ContentDraftResponse,status_code=status.HTTP_201_CREATED)
def create_content(payload:ContentDraftCreate,request:Request,db:Session=Depends(get_db),user:User=Depends(require_permission("content.create")),resolver=Depends(get_scope_resolver)):
    try:
        require_scoped_access(user_id=user.id,resolver=resolver,requirement=ScopeRequirement(geography=GeographyScope(GeographyLevel.CONSTITUENCY,str(payload.constituency_id))))
        item=_service(db).create(payload,user.id); _audit(db,request,user,item,"CONTENT_DRAFT_CREATED",{"status":item.status,"version":item.current_version,"platform":item.platform,"language":item.language}); db.commit(); return item
    except Exception: db.rollback(); raise

@router.get("/{draft_id}",response_model=ContentDraftResponse)
def get_content(draft_id:UUID,db:Session=Depends(get_db),user:User=Depends(require_permission("content.view")),resolver=Depends(get_scope_resolver)):
    item=_repo(db).get(draft_id)
    if item is None: raise HTTPException(404,"Content draft not found")
    _scope(item,user,resolver); return item

@router.get("/{draft_id}/versions",response_model=list[ContentVersionResponse])
def list_versions(draft_id:UUID,db:Session=Depends(get_db),user:User=Depends(require_permission("content.view")),resolver=Depends(get_scope_resolver)):
    repo=_repo(db); item=repo.get(draft_id)
    if item is None: raise HTTPException(404,"Content draft not found")
    _scope(item,user,resolver); return repo.versions(draft_id)

@router.get("/{draft_id}/approvals",response_model=list[ContentApprovalResponse])
def list_approvals(draft_id:UUID,db:Session=Depends(get_db),user:User=Depends(require_permission("content.view")),resolver=Depends(get_scope_resolver)):
    repo=_repo(db); item=repo.get(draft_id)
    if item is None: raise HTTPException(404,"Content draft not found")
    _scope(item,user,resolver); return repo.approvals(draft_id)

@router.patch("/{draft_id}",response_model=ContentDraftResponse)
def update_content(draft_id:UUID,payload:ContentDraftUpdate,request:Request,db:Session=Depends(get_db),user:User=Depends(require_permission("content.create")),resolver=Depends(get_scope_resolver)):
    try:
        repo=_repo(db); item=repo.get(draft_id,lock=True)
        if item is None: raise HTTPException(404,"Content draft not found")
        _scope(item,user,resolver); item=SocialContentService(repo).update(draft_id,payload,user.id)
        _audit(db,request,user,item,"CONTENT_DRAFT_VERSION_CREATED",{"status":item.status,"version":item.current_version}); db.commit(); return item
    except Exception: db.rollback(); raise

@router.post("/{draft_id}/submit",response_model=ContentDraftResponse)
def submit_content(draft_id:UUID,request:Request,db:Session=Depends(get_db),user:User=Depends(require_permission("content.create")),resolver=Depends(get_scope_resolver)):
    try:
        repo=_repo(db); item=repo.get(draft_id,lock=True)
        if item is None: raise HTTPException(404,"Content draft not found")
        _scope(item,user,resolver); item=SocialContentService(repo).submit(draft_id,user.id)
        _audit(db,request,user,item,"CONTENT_SUBMITTED_FOR_REVIEW",{"status":item.status,"version":item.current_version}); db.commit(); return item
    except Exception: db.rollback(); raise

@router.post("/{draft_id}/review",response_model=ContentDraftResponse)
def review_content(draft_id:UUID,payload:ContentReview,request:Request,db:Session=Depends(get_db),user:User=Depends(require_permission("content.approve")),resolver=Depends(get_scope_resolver)):
    try:
        repo=_repo(db); item=repo.get(draft_id,lock=True)
        if item is None: raise HTTPException(404,"Content draft not found")
        _scope(item,user,resolver); item,approval=SocialContentService(repo).review(draft_id,payload,user.id)
        _audit(db,request,user,item,"CONTENT_REVIEW_RECORDED",{"status":item.status,"version":approval.version,"decision":approval.decision,"reviewer_id":str(user.id)}); db.commit(); return item
    except Exception: db.rollback(); raise
