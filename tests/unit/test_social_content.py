from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from app.schemas.social_content import ContentReview
from app.services.social_content import SocialContentService

class FakeRepo:
    def __init__(self,item): self.item=item; self.added=[]; self.db=SimpleNamespace(flush=lambda:None)
    def get(self,draft_id,lock=False): return self.item if self.item.id==draft_id else None
    def add(self,item): self.added.append(item); return item

def make_item(status="in_review",author=None):
    return SimpleNamespace(id=uuid4(),created_by_id=author or uuid4(),status=status,current_version=3,approved_version=None,title="Campaign update")

def test_author_cannot_approve_own_content():
    author=uuid4(); item=make_item(author=author); repo=FakeRepo(item)
    with pytest.raises(HTTPException) as exc: SocialContentService(repo).review(item.id,ContentReview(decision="approved",rationale="Reviewed and approved after source verification."),author)
    assert exc.value.status_code==403

def test_approval_binds_exact_current_version_and_stores_rationale():
    item=make_item(); repo=FakeRepo(item); reviewer=uuid4()
    updated,approval=SocialContentService(repo).review(item.id,ContentReview(decision="approved",rationale="Reviewed and approved after source verification."),reviewer)
    assert updated.status=="approved" and updated.approved_version==3
    assert approval.version==3 and approval.reviewed_by_id==reviewer
    assert approval in repo.added

def test_rejected_content_must_be_revised_before_resubmission():
    actor=uuid4(); item=make_item(status="rejected",author=actor); repo=FakeRepo(item)
    with pytest.raises(HTTPException) as exc: SocialContentService(repo).submit(item.id,actor)
    assert exc.value.status_code==409

def test_review_only_accepts_content_in_review():
    item=make_item(status="draft"); repo=FakeRepo(item)
    with pytest.raises(HTTPException) as exc: SocialContentService(repo).review(item.id,ContentReview(decision="approved",rationale="Reviewed and approved after source verification."),uuid4())
    assert exc.value.status_code==409
