from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.social_content import ContentDraft, ContentVersion, ContentApproval

class SocialContentRepository:
    def __init__(self,db:Session): self.db=db
    def get(self,draft_id,lock=False):
        q=select(ContentDraft).where(ContentDraft.id==draft_id)
        if lock: q=q.with_for_update()
        return self.db.scalar(q)
    def list(self,*,grants=(),super_admin=False,limit=50,offset=0):
        q=select(ContentDraft)
        if not super_admin:
            from uuid import UUID
            from sqlalchemy import or_,and_
            predicates=[]
            for g in grants:
                if g.geography and g.geography.level.value=="constituency" and not g.organization:
                    try:
                        cid=UUID(g.geography.identifier)
                        predicate=ContentDraft.constituency_id==cid
                        if g.record_ids:
                            record_ids=[UUID(x) for x in g.record_ids]
                            predicate=and_(predicate,ContentDraft.id.in_(record_ids))
                        predicates.append(predicate)
                    except (TypeError,ValueError): continue
            if not predicates: return []
            q=q.where(or_(*predicates))
        return list(self.db.scalars(q.order_by(ContentDraft.updated_at.desc(),ContentDraft.id).limit(limit).offset(offset)).all())
    def versions(self,draft_id):
        return list(self.db.scalars(select(ContentVersion).where(ContentVersion.draft_id==draft_id).order_by(ContentVersion.version.desc())).all())
    def approvals(self,draft_id):
        return list(self.db.scalars(select(ContentApproval).where(ContentApproval.draft_id==draft_id).order_by(ContentApproval.reviewed_at.desc())).all())
    def add(self,item): self.db.add(item); self.db.flush(); return item
