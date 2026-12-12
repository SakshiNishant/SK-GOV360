from enum import StrEnum
from dataclasses import dataclass
from uuid import UUID
import re
from fastapi import HTTPException
from app.models.issue_monitoring import IssueRecord, IssueObservation, IssueStatusHistory

class IssueStatus(StrEnum):
    NEW="new"; TRIAGE="triage"; UNDER_REVIEW="under_review"; CONFIRMED="confirmed"; ACTION_REQUIRED="action_required"; MONITORING="monitoring"; RESOLVED="resolved"; DISMISSED="dismissed"
class EvidenceRelationship(StrEnum):
    SUPPORTS="supports"; CONTRADICTS="contradicts"; CONTEXT="context"; OFFICIAL_RECORD="official_record"
@dataclass(frozen=True)
class IssueEvidence:
    evidence_id: UUID
    relationship: EvidenceRelationship
    source_type: str
@dataclass(frozen=True)
class IssueTransition:
    from_status: IssueStatus
    to_status: IssueStatus
    actor_id: UUID
    reason_code: str
    rationale: str
    reviewer: bool=False
    counter_evidence_reviewed: bool=False
_ALLOWED={IssueStatus.NEW:{IssueStatus.TRIAGE,IssueStatus.UNDER_REVIEW,IssueStatus.DISMISSED},IssueStatus.TRIAGE:{IssueStatus.UNDER_REVIEW,IssueStatus.MONITORING,IssueStatus.DISMISSED},IssueStatus.UNDER_REVIEW:{IssueStatus.CONFIRMED,IssueStatus.ACTION_REQUIRED,IssueStatus.MONITORING,IssueStatus.DISMISSED},IssueStatus.CONFIRMED:{IssueStatus.ACTION_REQUIRED,IssueStatus.MONITORING,IssueStatus.RESOLVED},IssueStatus.ACTION_REQUIRED:{IssueStatus.MONITORING,IssueStatus.RESOLVED},IssueStatus.MONITORING:{IssueStatus.UNDER_REVIEW,IssueStatus.ACTION_REQUIRED,IssueStatus.RESOLVED,IssueStatus.DISMISSED},IssueStatus.RESOLVED:{IssueStatus.MONITORING},IssueStatus.DISMISSED:{IssueStatus.TRIAGE}}
def validate_issue_transition(t: IssueTransition, evidence: tuple[IssueEvidence,...]=()):
    if t.to_status not in _ALLOWED[t.from_status]: raise ValueError("Issue status transition is not permitted")
    if not t.reason_code or not re.fullmatch(r"[A-Z][A-Z0-9_]{2,59}",t.reason_code): raise ValueError("A valid reason code is required")
    if not t.rationale or len(t.rationale.strip())<10 or len(t.rationale)>1000: raise ValueError("A bounded rationale of at least 10 characters is required")
    if t.to_status in {IssueStatus.CONFIRMED,IssueStatus.RESOLVED,IssueStatus.DISMISSED} and not t.reviewer: raise ValueError("A designated reviewer is required for this transition")
    if t.to_status==IssueStatus.CONFIRMED:
        if not any(x.relationship in {EvidenceRelationship.SUPPORTS, EvidenceRelationship.OFFICIAL_RECORD} for x in evidence): raise ValueError("Confirmation requires reviewed supporting evidence")
        if not t.counter_evidence_reviewed: raise ValueError("Confirmation requires explicit contradictory-evidence review")
class IssueMonitoringService:
    def __init__(self, repository): self.repository=repository
    def create(self,payload,actor_id):
        if not self.repository.validate_references(payload.constituency_id,payload.area_id,payload.owner_department_id): raise HTTPException(422,"Invalid or inactive geography/department reference")
        item=self.repository.add(IssueRecord(**payload.model_dump(),created_by_id=actor_id,updated_by_id=actor_id))
        self.repository.add(IssueStatusHistory(issue_id=item.id,actor_id=actor_id,from_status=None,to_status="new",reason_code="ISSUE_CREATED",rationale="Issue record created through authorized intake"))
        return item
    def add_observation(self,issue_id,payload,actor_id):
        if self.repository.get(issue_id) is None: raise HTTPException(404,"Issue not found")
        if payload.source_type != "manual" and payload.source_record_id is None: raise HTTPException(422,"A source record is required")
        if payload.source_type == "manual" and payload.source_record_id is not None: raise HTTPException(422,"Manual observations cannot reference external source IDs")
        return self.repository.add(IssueObservation(issue_id=issue_id,**payload.model_dump(),created_by_id=actor_id))
    def update(self,issue_id,payload,actor_id):
        item=self.repository.get(issue_id,lock=True)
        if item is None: raise HTTPException(404,"Issue not found")
        changes=payload.model_dump(exclude_unset=True)
        if not changes: raise HTTPException(422,"At least one field is required")
        department=changes.get("owner_department_id",item.owner_department_id)
        if not self.repository.validate_references(item.constituency_id,item.area_id,department): raise HTTPException(422,"Invalid or inactive department reference")
        for k,v in changes.items(): setattr(item,k,v)
        item.updated_by_id=actor_id; item.version += 1
        self.repository.db.flush(); return item
    def review_observation(self,issue_id,observation_id,payload,actor_id):
        item=self.repository.get_observation(issue_id,observation_id,lock=True)
        if item is None: raise HTTPException(404,"Issue observation not found")
        if item.assessment != "unreviewed": raise HTTPException(409,"Observation has already been reviewed; add a superseding observation for corrections")
        item.assessment=payload.assessment; item.reviewed_by_id=actor_id; item.reviewed_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        item.review_reason_code=payload.reason_code; item.review_rationale=payload.rationale
        self.repository.db.flush(); return item
    def transition(self,issue_id,payload,actor_id,request_id=None):
        item=self.repository.get(issue_id,lock=True)
        if item is None: raise HTTPException(404,"Issue not found")
        if item.version != payload.expected_version: raise HTTPException(409,"Issue was updated by another user; refresh and retry")
        evidence=tuple(IssueEvidence(x.id,EvidenceRelationship.SUPPORTS if x.assessment=="corroborates" else EvidenceRelationship.CONTRADICTS if x.assessment=="contradicts" else EvidenceRelationship.CONTEXT,"observation") for x in self.repository.observations(issue_id) if x.assessment in {"corroborates","contradicts","context_only"}) + tuple(IssueEvidence(x.id,EvidenceRelationship(x.relationship),"linked") for x in self.repository.evidence(issue_id))
        t=IssueTransition(IssueStatus(item.status),IssueStatus(payload.to_status),actor_id,payload.reason_code,payload.rationale,True,payload.counter_evidence_reviewed)
        try: validate_issue_transition(t,evidence)
        except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        previous=item.status; item.status=payload.to_status; item.updated_by_id=actor_id; item.version += 1
        self.repository.add(IssueStatusHistory(issue_id=issue_id,actor_id=actor_id,from_status=previous,to_status=item.status,reason_code=payload.reason_code,rationale=payload.rationale,request_id=request_id))
        self.repository.db.flush(); return item
