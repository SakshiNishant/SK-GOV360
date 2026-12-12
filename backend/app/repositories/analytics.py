from sqlalchemy import select, func
from sqlalchemy.orm import Session

class AnalyticsRepository:
    """Read-only status aggregates; never selects citizen or narrative fields."""
    def __init__(self,db:Session): self.db=db
    def status_breakdown(self,model,constituency_ids=None):
        if constituency_ids == ():
            return {"total":0,"by_status":{},"latest_record_at":None}
        q=select(model.status,func.count(model.id),func.max(model.created_at)).group_by(model.status)
        if constituency_ids is not None: q=q.where(model.constituency_id.in_(constituency_ids))
        rows=self.db.execute(q).all()
        by_status={str(status):int(count) for status,count,_latest in rows}
        latest=max((_latest for _status,_count,_latest in rows if _latest is not None),default=None)
        return {"total":sum(by_status.values()),"by_status":by_status,"latest_record_at":latest}
