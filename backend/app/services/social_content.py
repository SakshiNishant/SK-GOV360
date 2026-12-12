from fastapi import HTTPException
from app.models.social_content import ContentDraft,ContentVersion,ContentApproval

class SocialContentService:
    def __init__(self,repo): self.repo=repo
    def create(self,payload,actor_id):
        item=self.repo.add(ContentDraft(title=payload.title,content_type=payload.content_type,platform=payload.platform,language=payload.language,constituency_id=payload.constituency_id,created_by_id=actor_id))
        self.repo.add(ContentVersion(draft_id=item.id,version=1,body=payload.body,created_by_id=actor_id))
        return item
    def update(self,draft_id,payload,actor_id):
        item=self.repo.get(draft_id,lock=True)
        if item is None: raise HTTPException(404,"Content draft not found")
        if item.created_by_id!=actor_id: raise HTTPException(403,"Only the original author may revise this draft")
        if item.status not in {"draft","rejected"}: raise HTTPException(409,"Only draft or rejected content can be revised")
        item.title=payload.title or item.title
        item.current_version+=1; item.status="draft"; item.approved_version=None
        self.repo.add(ContentVersion(draft_id=item.id,version=item.current_version,body=payload.body,created_by_id=actor_id))
        self.repo.db.flush(); return item
    def submit(self,draft_id,actor_id):
        item=self.repo.get(draft_id,lock=True)
        if item is None: raise HTTPException(404,"Content draft not found")
        if item.created_by_id!=actor_id: raise HTTPException(403,"Only the original author may submit this draft")
        if item.status!="draft": raise HTTPException(409,"Only a draft can be submitted for review")
        item.status="in_review"; self.repo.db.flush(); return item
    def review(self,draft_id,payload,reviewer_id):
        item=self.repo.get(draft_id,lock=True)
        if item is None: raise HTTPException(404,"Content draft not found")
        if item.created_by_id==reviewer_id: raise HTTPException(403,"Authors cannot approve their own content")
        if item.status!="in_review": raise HTTPException(409,"Only content in review can be approved or rejected")
        approval=self.repo.add(ContentApproval(draft_id=item.id,version=item.current_version,decision=payload.decision,rationale=payload.rationale,reviewed_by_id=reviewer_id))
        item.status=payload.decision; item.approved_version=item.current_version if payload.decision=="approved" else None
        self.repo.db.flush(); return item,approval
