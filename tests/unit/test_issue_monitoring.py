from uuid import uuid4

import pytest

from app.services.issue_monitoring import (
    EvidenceRelationship,
    IssueEvidence,
    IssueStatus,
    IssueTransition,
    validate_issue_transition,
)


def transition(target, *, reviewer=True, rationale="Evidence reviewed and decision recorded"):
    return IssueTransition(
        from_status=IssueStatus.UNDER_REVIEW,
        to_status=target,
        actor_id=uuid4(),
        reason_code="REVIEW_COMPLETE",
        rationale=rationale,
        reviewer=reviewer,
        counter_evidence_reviewed=True,
    )


def test_confirmation_requires_reviewer_support_and_contradiction_review():
    evidence = (
        IssueEvidence(uuid4(), EvidenceRelationship.SUPPORTS, "news_item"),
        IssueEvidence(uuid4(), EvidenceRelationship.CONTRADICTS, "document"),
    )
    validate_issue_transition(transition(IssueStatus.CONFIRMED), evidence)


def test_confirmation_without_counter_evidence_review_fails_closed():
    evidence = (IssueEvidence(uuid4(), EvidenceRelationship.SUPPORTS, "news_item"),)
    item = transition(IssueStatus.CONFIRMED)
    item = IssueTransition(item.from_status, item.to_status, item.actor_id, item.reason_code, item.rationale, True, False)
    with pytest.raises(ValueError, match="contradictory-evidence"):
        validate_issue_transition(item, evidence)


def test_confirmation_without_reviewer_fails():
    with pytest.raises(ValueError, match="reviewer"):
        validate_issue_transition(transition(IssueStatus.CONFIRMED, reviewer=False), ())


def test_transition_requires_reason_and_rationale():
    bad = IssueTransition(IssueStatus.NEW, IssueStatus.TRIAGE, uuid4(), "bad code", "short")
    with pytest.raises(ValueError):
        validate_issue_transition(bad)


def test_illegal_transition_fails_closed():
    bad = IssueTransition(IssueStatus.NEW, IssueStatus.RESOLVED, uuid4(), "RESOLVE", "A sufficiently detailed rationale")
    with pytest.raises(ValueError, match="not permitted"):
        validate_issue_transition(bad)



def test_confirmation_requires_supporting_evidence():
    item = transition(IssueStatus.CONFIRMED)
    with pytest.raises(ValueError, match="supporting evidence"):
        validate_issue_transition(item, ())


def test_confirmation_requires_explicit_counter_evidence_review_even_with_support():
    item = transition(IssueStatus.CONFIRMED)
    item = IssueTransition(item.from_status, item.to_status, item.actor_id, item.reason_code, item.rationale, True, False)
    evidence = (IssueEvidence(uuid4(), EvidenceRelationship.SUPPORTS, "news_item"),)
    with pytest.raises(ValueError, match="contradictory-evidence"):
        validate_issue_transition(item, evidence)
