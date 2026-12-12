from datetime import datetime,timezone
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.core.access_scope import GeographyLevel
from app.core.permissions import require_permission
from app.core.scope_authorization import get_scope_resolver,has_scope_administration_bypass,resolve_scope_grants
from app.db.session import get_db
from app.models import User,Constituency,Grievance,OfficeTask,DevelopmentWork,IssueRecord,NewsItem
from app.repositories.analytics import AnalyticsRepository
from app.services.permissions import get_user_effective_permissions

router=APIRouter(prefix="/api/v1/analytics",tags=["Analytics & Decision Support"])

@router.get("/overview")
def analytics_overview(constituency_id:UUID|None=Query(default=None),db:Session=Depends(get_db),
                       user:User=Depends(require_permission("reports.view")),resolver=Depends(get_scope_resolver)):
    admin=has_scope_administration_bypass(user.id,resolver)
    effective=set(get_user_effective_permissions(db,user.id,is_super_admin=admin))
    constituency_ids=None
    if not admin:
        grants=resolve_scope_grants(user.id,resolver)
        allowed=set()
        for grant in grants:
            if grant.organization is not None or grant.record_ids or grant.geography is None: continue
            geography=grant.geography
            if geography.level is GeographyLevel.CONSTITUENCY:
                try: allowed.add(UUID(geography.identifier))
                except (TypeError,ValueError): continue
            elif geography.level is GeographyLevel.DISTRICT:
                allowed.update(db.execute(select(Constituency.id).where(func.lower(Constituency.district)==geography.identifier)).scalars().all())
            elif geography.level is GeographyLevel.STATE:
                allowed.update(db.execute(select(Constituency.id).where(func.lower(Constituency.state)==geography.identifier)).scalars().all())
        if constituency_id is not None and constituency_id not in allowed:
            raise HTTPException(403,"Requested analytics scope is not authorized")
        constituency_ids=(constituency_id,) if constituency_id is not None else tuple(sorted(allowed,key=str))
    elif constituency_id is not None:
        constituency_ids=(constituency_id,)
    repository=AnalyticsRepository(db)
    definitions=(
        ("grievances","grievances.view",Grievance,"grievances"),
        ("office_tasks","office_tasks.view",OfficeTask,"coordination.office_tasks"),
        ("development_works","development.view",DevelopmentWork,"development.development_works"),
        ("issues","issues.view",IssueRecord,"research.issue_records"),
        ("news_items","news_monitoring.view",NewsItem,"research.news_items"),
    )
    metrics={}
    sources=[]
    for key,permission,model,source in definitions:
        if permission not in effective: continue
        metrics[key]=repository.status_breakdown(model,constituency_ids)
        sources.append(source)
    return {
        "metric_version":"1.0",
        "as_of":datetime.now(timezone.utc),
        "scope":{"type":"all" if constituency_ids is None else "constituencies",
                 "constituency_ids":None if constituency_ids is None else [str(value) for value in constituency_ids]},
        "metrics":metrics,
        "sources":sources,
        "note":"Read-only operational aggregates. No citizen contact details or grievance narratives are included.",
    }
