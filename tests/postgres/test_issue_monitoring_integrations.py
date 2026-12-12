from uuid import uuid4

from sqlalchemy import select

from app.models import AuditLog, IssueObservation, IssueRecord, IssueStatusHistory


def test_issue_observation_review_transition_and_office_task_link(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]
    actor_id = str(postgres_context["admin_user"].id)
    suffix = uuid4().hex[:16].upper()

    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Issue Monitoring Constituency",
            "code": f"IM{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text
    constituency_id = constituency_response.json()["id"]

    issue_response = postgres_client.post(
        "/api/v1/issues",
        json={
            "title": "PostgreSQL water supply monitoring issue",
            "description": "Internal issue workflow acceptance test.",
            "issue_type": "water_supply",
            "priority": "high",
            "constituency_id": constituency_id,
            "classification": "internal",
        },
    )
    assert issue_response.status_code == 201, issue_response.text
    issue_id = issue_response.json()["id"]
    assert issue_response.json()["status"] == "new"
    assert issue_response.json()["version"] == 1

    restricted_response = postgres_client.post(
        "/api/v1/issues",
        json={
            "title": "Restricted classification must remain disabled",
            "constituency_id": constituency_id,
            "classification": "confidential",
        },
    )
    assert restricted_response.status_code == 403

    observation_response = postgres_client.post(
        f"/api/v1/issues/{issue_id}/observations",
        json={
            "observation_kind": "field_observation",
            "claim_text": "Field team reports intermittent water supply in the area.",
            "source_type": "manual",
        },
    )
    assert observation_response.status_code == 201, observation_response.text
    observation_id = observation_response.json()["id"]
    assert observation_response.json()["assessment"] == "unreviewed"

    external_source_response = postgres_client.post(
        f"/api/v1/issues/{issue_id}/observations",
        json={
            "observation_kind": "media_report",
            "claim_text": "External evidence must be permission checked before linking.",
            "source_type": "news_item",
            "source_record_id": str(uuid4()),
        },
    )
    assert external_source_response.status_code == 422

    review_response = postgres_client.post(
        f"/api/v1/issues/{issue_id}/observations/{observation_id}/review",
        json={
            "assessment": "corroborates",
            "reason_code": "FIELD_CHECK",
            "rationale": "The field report was reviewed against the recorded observation.",
        },
    )
    assert review_response.status_code == 200, review_response.text
    assert review_response.json()["assessment"] == "corroborates"
    assert review_response.json()["reviewed_by_id"] == actor_id
    assert review_response.json()["reviewed_at"] is not None

    duplicate_review = postgres_client.post(
        f"/api/v1/issues/{issue_id}/observations/{observation_id}/review",
        json={
            "assessment": "context_only",
            "reason_code": "SECOND_REVIEW",
            "rationale": "A second review must be rejected for immutable review history.",
        },
    )
    assert duplicate_review.status_code == 409

    transition_specs = [
        ("triage", "TRIAGE_STARTED", "Initial triage completed by the office.", 1),
        ("under_review", "REVIEW_STARTED", "Issue moved to human review.", 2),
        ("confirmed", "EVIDENCE_REVIEWED", "Supporting evidence was reviewed by an authorized reviewer.", 3),
    ]
    for target_status, reason_code, rationale, expected_version in transition_specs:
        transition_response = postgres_client.post(
            f"/api/v1/issues/{issue_id}/transition",
            json={
                "to_status": target_status,
                "reason_code": reason_code,
                "rationale": rationale,
                "expected_version": expected_version,
                "counter_evidence_reviewed": target_status == "confirmed",
            },
        )
        assert transition_response.status_code == 200, transition_response.text
        assert transition_response.json()["status"] == target_status
        assert transition_response.json()["version"] == expected_version + 1

    stale_transition = postgres_client.post(
        f"/api/v1/issues/{issue_id}/transition",
        json={
            "to_status": "action_required",
            "reason_code": "STALE_VERSION",
            "rationale": "This stale update must not overwrite the confirmed issue.",
            "expected_version": 1,
            "counter_evidence_reviewed": True,
        },
    )
    assert stale_transition.status_code == 409

    task_response = postgres_client.post(
        "/api/v1/office-tasks",
        json={
            "title": "Issue Monitoring Coordination Task",
            "constituency_id": constituency_id,
            "priority": "high",
        },
    )
    assert task_response.status_code == 201, task_response.text
    task_id = task_response.json()["id"]

    link_response = postgres_client.post(
        f"/api/v1/issues/{issue_id}/tasks",
        json={"task_id": task_id},
    )
    assert link_response.status_code == 201, link_response.text
    assert link_response.json()["id"] == task_id

    linked_tasks = postgres_client.get(f"/api/v1/issues/{issue_id}/tasks")
    assert linked_tasks.status_code == 200, linked_tasks.text
    assert [task["id"] for task in linked_tasks.json()] == [task_id]

    issue = db.get(IssueRecord, issue_id)
    assert issue is not None
    assert issue.status == "confirmed"
    assert issue.version == 4

    observation = db.get(IssueObservation, observation_id)
    assert observation is not None
    assert observation.reviewed_by_id == postgres_context["admin_user"].id
    assert observation.review_reason_code == "FIELD_CHECK"

    history = db.scalars(
        select(IssueStatusHistory).where(IssueStatusHistory.issue_id == issue_id)
    ).all()
    assert len(history) == 4
    assert [row.to_status for row in history] == [
        "new", "triage", "under_review", "confirmed"
    ]

    actions = set(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.target_id == issue_id,
                AuditLog.event_category == "ISSUE_MANAGEMENT",
            )
        ).all()
    )
    assert {
        "ISSUE_CREATED",
        "ISSUE_OBSERVATION_ADDED",
        "ISSUE_OBSERVATION_REVIEWED",
        "ISSUE_STATUS_CHANGED",
        "ISSUE_TASK_LINKED",
    }.issubset(actions)
