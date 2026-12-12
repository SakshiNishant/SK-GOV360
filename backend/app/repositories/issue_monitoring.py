from uuid import UUID
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models.issue_monitoring import IssueRecord, IssueObservation, IssueEvidenceLink, IssueStatusHistory, IssueTaskLink
from app.models import Constituency, ConstituencyArea, Department, OfficeTask
from app.core.access_scope import GeographyLevel, ScopeGrant

class IssueMonitoringRepository:
    def __init__(self, db: Session): self.db = db
    def validate_references(self, constituency_id, area_id, department_id):
        c=self.db.get(Constituency,constituency_id)
        if c is None or not c.is_active: return False
        if area_id is not None:
            a=self.db.get(ConstituencyArea,area_id)
            if a is None or not a.is_active or a.constituency_id != constituency_id: return False
        if department_id is not None:
            d=self.db.get(Department,department_id)
            if d is None or not d.is_active: return False
        return True
    def list_issues(self, *, grants=(), super_admin=False, constituency_id=None, status=None, limit=50, offset=0):
        q=select(IssueRecord)
        if not super_admin:
            predicates=[]
            for g in grants:
                if g.geography is None or g.geography.level is not GeographyLevel.CONSTITUENCY or g.organization is not None: continue
                try: cid=UUID(g.geography.identifier)
                except (TypeError,ValueError): continue
                p=IssueRecord.constituency_id == cid
                if g.record_ids:
                    try: p=p & IssueRecord.id.in_([UUID(x) for x in g.record_ids])
                    except (TypeError,ValueError): continue
                predicates.append(p)
            if not predicates: return []
            from sqlalchemy import or_
            q=q.where(or_(*predicates))
        if constituency_id is not None: q=q.where(IssueRecord.constituency_id==constituency_id)
        if status: q=q.where(IssueRecord.status==status)
        return list(self.db.scalars(q.order_by(IssueRecord.updated_at.desc(),IssueRecord.id).limit(limit).offset(offset)).all())
    def get(self, issue_id, lock=False):
        q=select(IssueRecord).where(IssueRecord.id==issue_id)
        if lock: q=q.with_for_update()
        return self.db.scalar(q)
    def add(self, item): self.db.add(item); self.db.flush(); return item
    def observations(self, issue_id):
        return list(self.db.scalars(select(IssueObservation).where(IssueObservation.issue_id==issue_id).order_by(IssueObservation.created_at,IssueObservation.id)).all())
    def get_observation(self, issue_id, observation_id, lock=False):
        q=select(IssueObservation).where(IssueObservation.issue_id==issue_id, IssueObservation.id==observation_id)
        if lock: q=q.with_for_update()
        return self.db.scalar(q)
    def evidence(self, issue_id):
        return list(self.db.scalars(select(IssueEvidenceLink).where(IssueEvidenceLink.issue_id==issue_id).order_by(IssueEvidenceLink.created_at,IssueEvidenceLink.id)).all())
    def history(self, issue_id):
        return list(self.db.scalars(select(IssueStatusHistory).where(IssueStatusHistory.issue_id==issue_id).order_by(IssueStatusHistory.created_at,IssueStatusHistory.id)).all())

    def linked_tasks(self, issue_id):
        q=select(OfficeTask).join(IssueTaskLink,IssueTaskLink.task_id==OfficeTask.id).where(IssueTaskLink.issue_id==issue_id).order_by(OfficeTask.updated_at.desc(),OfficeTask.id)
        return list(self.db.scalars(q).all())
    def task_link(self, issue_id, task_id, lock=False):
        q=select(IssueTaskLink).where(IssueTaskLink.issue_id==issue_id,IssueTaskLink.task_id==task_id)
        if lock: q=q.with_for_update()
        return self.db.scalar(q)
    def add_task_link(self, issue_id, task_id, actor_id):
        return self.add(IssueTaskLink(issue_id=issue_id,task_id=task_id,added_by_id=actor_id))
