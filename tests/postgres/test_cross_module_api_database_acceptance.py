from __future__ import annotations

import base64
from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.models import (
    AuditLog,
    ContentApproval,
    ContentVersion,
    DevelopmentWork,
    IssueRecord,
    IssueTaskLink,
    NewsItem,
    NewsSource,
    NotificationConsentRecord,
    OfficeTask,
    OfficeTaskFollowUp,
    OfficeTaskGrievanceLink,
    User,
    UserRole,
)


def _create_constituency(client):
    unique = uuid4().hex[:16].upper()
    response = client.post(
        "/api/v1/constituencies",
        json={
            "name": f"PG Integration {unique}",
            "code": f"PG{unique}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_cross_module_api_database_workflows(postgres_client, postgres_context, monkeypatch):
    """Exercise real API -> service -> PostgreSQL -> audit paths on the isolated test DB."""
    client = postgres_client
    db = postgres_context["db"]
    admin = postgres_context["admin_user"]
    super_admin_role = postgres_context["super_admin_role"]
    unique = uuid4().hex[:12].upper()

    constituency = _create_constituency(client)
    constituency_id = constituency["id"]

    area_response = client.post(
        "/api/v1/constituencies/areas",
        json={
            "constituency_id": constituency_id,
            "name": f"Test Village {unique}",
            "code": f"V{unique}",
            "area_type": "village",
        },
    )
    assert area_response.status_code == 201, area_response.text
    area_id = area_response.json()["id"]

    department_response = client.post(
        "/api/v1/departments",
        json={
            "code": f"PGD{unique}",
            "name_en": f"PG Department {unique}",
            "name_mr": "चाचणी विभाग",
            "department_type": "government",
        },
    )
    assert department_response.status_code == 201, department_response.text
    department_id = department_response.json()["id"]

    office_response = client.post(
        "/api/v1/departments/offices",
        json={
            "department_id": department_id,
            "constituency_id": constituency_id,
            "area_id": area_id,
            "name_en": f"PG Office {unique}",
        },
    )
    assert office_response.status_code == 201, office_response.text
    office_id = office_response.json()["id"]
    office_update = client.patch(
        f"/api/v1/departments/offices/{office_id}",
        json={"name_en": f"PG Office Updated {unique}"},
    )
    assert office_update.status_code == 200, office_update.text
    assert office_update.json()["name_en"] == f"PG Office Updated {unique}"

    task_response = client.post(
        "/api/v1/office-tasks",
        json={
            "title": f"PG Task {unique}",
            "constituency_id": constituency_id,
            "area_id": area_id,
            "department_id": department_id,
            "office_id": office_id,
            "priority": "high",
        },
    )
    assert task_response.status_code == 201, task_response.text
    task_id = task_response.json()["id"]
    task_update = client.patch(
        f"/api/v1/office-tasks/{task_id}",
        json={"status": "in_progress"},
    )
    assert task_update.status_code == 200, task_update.text
    task_history = client.get(f"/api/v1/office-tasks/{task_id}/history")
    assert task_history.status_code == 200, task_history.text
    assert any(row["to_status"] == "in_progress" for row in task_history.json())

    follow_up_response = client.post(
        f"/api/v1/office-tasks/{task_id}/follow-ups",
        json={"due_at": "2030-01-01T10:00:00+05:30"},
    )
    assert follow_up_response.status_code == 201, follow_up_response.text
    follow_up_id = follow_up_response.json()["id"]

    follow_up_complete = client.patch(
        f"/api/v1/office-tasks/{task_id}/follow-ups/{follow_up_id}",
        json={"status": "completed"},
    )
    assert follow_up_complete.status_code == 200, follow_up_complete.text
    assert follow_up_complete.json()["status"] == "completed"
    assert db.get(OfficeTaskFollowUp, follow_up_id).status == "completed"

    # Use a deliberately test-only, non-production key so Grievance encryption is
    # exercised without reading or printing any configured secret.
    test_key = base64.urlsafe_b64encode(bytes(range(1, 33))).decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", test_key)
    grievance_response = client.post(
        "/api/v1/grievances",
        json={
            "constituency_id": constituency_id,
            "area_id": area_id,
            "department_id": department_id,
            "category": "road_repair",
            "priority": "normal",
            "language": "mr",
            "channel": "office",
            "citizen_name": "PG Test Citizen",
            "citizen_mobile": "+919876543210",
            "subject": "Test road repair request",
            "description": "Test-only grievance narrative; not real citizen data.",
        },
    )
    assert grievance_response.status_code == 201, grievance_response.text
    grievance_id = grievance_response.json()["id"]
    # Even a Super Admin role must not implicitly grant protected citizen fields.
    assert client.get(f"/api/v1/grievances/{grievance_id}/contact").status_code == 403
    assert client.get(f"/api/v1/grievances/{grievance_id}/content").status_code == 403

    grievance_link_response = client.post(
        f"/api/v1/office-tasks/{task_id}/grievances/{grievance_id}"
    )
    assert grievance_link_response.status_code == 201, grievance_link_response.text
    assert db.scalar(
        select(OfficeTaskGrievanceLink).where(
            OfficeTaskGrievanceLink.task_id == task_id,
            OfficeTaskGrievanceLink.grievance_id == grievance_id,
        )
    ) is not None

    work_response = client.post(
        "/api/v1/development-works",
        json={
            "title": f"PG Development Work {unique}",
            "category": "road",
            "constituency_id": constituency_id,
            "area_id": area_id,
            "department_id": department_id,
            "office_id": office_id,
            "financial_year": "2026-27",
            "estimated_cost": "125000.00",
        },
    )
    assert work_response.status_code == 201, work_response.text
    work_id = work_response.json()["id"]
    assert db.get(DevelopmentWork, work_id) is not None

    milestone_response = client.post(
        f"/api/v1/development-works/{work_id}/milestones",
        json={"title": "Site inspection"},
    )
    assert milestone_response.status_code == 201, milestone_response.text
    work_update = client.patch(
        f"/api/v1/development-works/{work_id}",
        json={"progress_percent": 25},
    )
    assert work_update.status_code == 200, work_update.text
    assert work_update.json()["progress_percent"] == 25
    progress_history = client.get(f"/api/v1/development-works/{work_id}/progress-history")
    assert progress_history.status_code == 200, progress_history.text
    assert any(row["to_progress"] == 25 for row in progress_history.json())

    work_task_link = client.post(
        f"/api/v1/development-works/{work_id}/tasks/{task_id}"
    )
    assert work_task_link.status_code == 201, work_task_link.text

    issue_response = client.post(
        "/api/v1/issues",
        json={
            "title": f"PG Issue {unique}",
            "issue_type": "infrastructure",
            "priority": "normal",
            "classification": "internal",
            "constituency_id": constituency_id,
            "area_id": area_id,
            "owner_department_id": department_id,
        },
    )
    assert issue_response.status_code == 201, issue_response.text
    issue_id = issue_response.json()["id"]
    assert db.get(IssueRecord, issue_id) is not None

    observation_response = client.post(
        f"/api/v1/issues/{issue_id}/observations",
        json={
            "observation_kind": "field_observation",
            "claim_text": "Test-only field observation for integration acceptance.",
            "source_type": "manual",
        },
    )
    assert observation_response.status_code == 201, observation_response.text
    observation_id = observation_response.json()["id"]

    review_response = client.post(
        f"/api/v1/issues/{issue_id}/observations/{observation_id}/review",
        json={
            "assessment": "context_only",
            "reason_code": "TEST_REVIEW",
            "rationale": "Test-only review rationale for database acceptance.",
        },
    )
    assert review_response.status_code == 200, review_response.text
    transition_response = client.post(
        f"/api/v1/issues/{issue_id}/transition",
        json={
            "to_status": "triage",
            "reason_code": "TEST_TRIAGE",
            "rationale": "Test-only transition rationale for acceptance.",
            "expected_version": 1,
            "counter_evidence_reviewed": False,
        },
    )
    assert transition_response.status_code == 200, transition_response.text
    assert transition_response.json()["status"] == "triage"

    issue_task_response = client.post(
        f"/api/v1/issues/{issue_id}/tasks",
        json={"task_id": task_id},
    )
    assert issue_task_response.status_code == 201, issue_task_response.text
    assert db.scalar(
        select(IssueTaskLink).where(
            IssueTaskLink.issue_id == issue_id,
            IssueTaskLink.task_id == task_id,
        )
    ) is not None

    news_source_response = client.post(
        "/api/v1/news-monitoring/sources",
        json={
            "source_type": "newspaper",
            "name": f"PG News Source {unique}",
            "canonical_url": f"https://example.com/{unique}/rss",
            "language": "mr",
        },
    )
    assert news_source_response.status_code == 201, news_source_response.text
    source_id = news_source_response.json()["id"]
    news_item_response = client.post(
        "/api/v1/news-monitoring/items",
        json={
            "source_id": source_id,
            "url": f"https://example.com/{unique}/story",
            "headline": f"Test news item {unique}",
            "language": "mr",
            "constituency_id": constituency_id,
            "area_id": area_id,
        },
    )
    assert news_item_response.status_code == 201, news_item_response.text
    news_item_id = news_item_response.json()["id"]
    assert db.get(NewsSource, source_id) is not None
    assert db.get(NewsItem, news_item_id) is not None

    content_response = client.post(
        "/api/v1/content",
        json={
            "title": f"PG Content {unique}",
            "content_type": "post",
            "platform": "generic",
            "language": "mr",
            "constituency_id": constituency_id,
            "body": "Test-only draft content; requires independent review.",
        },
    )
    assert content_response.status_code == 201, content_response.text
    draft_id = content_response.json()["id"]
    assert len(db.scalars(select(ContentVersion).where(ContentVersion.draft_id == draft_id)).all()) == 1

    submit_response = client.post(f"/api/v1/content/{draft_id}/submit")
    assert submit_response.status_code == 200, submit_response.text
    self_review_response = client.post(
        f"/api/v1/content/{draft_id}/review",
        json={"decision": "approved", "rationale": "Author must not approve own draft."},
    )
    assert self_review_response.status_code == 403

    reviewer = User(
        full_name="PostgreSQL Independent Reviewer",
        username=f"pg_reviewer_{uuid4().hex}",
        password_hash="not-a-real-password-hash",
        is_active=True,
        is_super_admin=False,
    )
    db.add(reviewer)
    db.flush()
    db.add(UserRole(user_id=reviewer.id, role_id=super_admin_role.id))
    db.flush()
    # Switch only this request's authenticated test identity to enforce separation of duties.
    from app.core.dependencies import get_current_user as current_user_dependency
    from app.main import app
    app.dependency_overrides[current_user_dependency] = lambda: reviewer
    try:
        review_content_response = client.post(
            f"/api/v1/content/{draft_id}/review",
            json={
                "decision": "approved",
                "rationale": "Independent test reviewer approval rationale.",
            },
        )
    finally:
        app.dependency_overrides[current_user_dependency] = lambda: admin

    assert review_content_response.status_code == 200, review_content_response.text
    approval = db.scalar(select(ContentApproval).where(ContentApproval.draft_id == draft_id))
    assert approval is not None
    assert approval.reviewed_by_id == reviewer.id
    assert db.scalar(select(ContentVersion).where(ContentVersion.draft_id == draft_id)) is not None

    # Confirm key cross-domain writes are queryable through their canonical tables.
    assert db.get(OfficeTask, task_id) is not None
    assert str(db.scalar(select(OfficeTask).where(OfficeTask.id == task_id)).constituency_id) == constituency_id
    assert str(db.scalar(select(DevelopmentWork).where(DevelopmentWork.id == work_id)).constituency_id) == constituency_id

    # Every tested mutation must have an audit record; sensitive grievance narrative
    # and contact values must not be copied into event payloads.
    audit_rows = db.scalars(
        select(AuditLog).where(
            AuditLog.target_id.in_(
                [department_id, office_id, task_id, grievance_id, work_id, issue_id, source_id, news_item_id, draft_id]
            )
        )
    ).all()
    assert audit_rows
    serialized_audit = repr(
        [(row.description, row.before_data, row.after_data, row.event_metadata) for row in audit_rows]
    )
    assert "Test-only grievance narrative" not in serialized_audit
    assert "+919876543210" not in serialized_audit

    # Read-only aggregate API traverses the same canonical PostgreSQL tables.
    analytics_response = client.get("/api/v1/analytics/overview")
    assert analytics_response.status_code == 200, analytics_response.text

    # Consent self-service must persist append-only decisions; no provider send is invoked.
    preferences_before = client.get("/api/v1/notifications/me")
    assert preferences_before.status_code == 200, preferences_before.text
    consent_enabled = client.put("/api/v1/notifications/me/consent", json={"enabled": True})
    assert consent_enabled.status_code == 200, consent_enabled.text
    assert consent_enabled.json()["consent_status"] == "allowed"
    consent_disabled = client.put("/api/v1/notifications/me/consent", json={"enabled": False})
    assert consent_disabled.status_code == 200, consent_disabled.text
    assert consent_disabled.json()["consent_status"] == "denied"
    consent_rows = db.scalars(
        select(NotificationConsentRecord)
        .where(NotificationConsentRecord.recipient_user_id == admin.id)
        .order_by(NotificationConsentRecord.effective_at)
    ).all()
    assert len(consent_rows) == 2
    assert [row.consent_status for row in consent_rows] == ["allowed", "revoked"]
    preferences_after = client.get("/api/v1/notifications/me")
    assert preferences_after.status_code == 200, preferences_after.text
    assert preferences_after.json()["consent_status"] == "denied"
    assert preferences_after.json()["delivery_enabled"] is False
