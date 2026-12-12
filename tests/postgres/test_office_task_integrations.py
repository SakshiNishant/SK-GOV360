import base64
import secrets
from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.models import AuditLog, OfficeTask, OfficeTaskFollowUp, OfficeTaskGrievanceLink, OfficeTaskStatusHistory


def test_office_task_lifecycle_follow_up_and_grievance_reference_link(
    postgres_client,
    postgres_context,
    monkeypatch,
):
    db = postgres_context["db"]
    actor_id = str(postgres_context["admin_user"].id)
    test_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", test_key)

    suffix = uuid4().hex[:16].upper()
    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Office Task Constituency",
            "code": f"OT{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text
    constituency_id = constituency_response.json()["id"]

    grievance_response = postgres_client.post(
        "/api/v1/grievances",
        json={
            "constituency_id": constituency_id,
            "category": "water_supply",
            "citizen_name": "Office Task Test Citizen",
            "citizen_mobile": "+919876543210",
            "subject": "Water supply reference",
            "description": "Private grievance text must not be copied to task links.",
        },
    )
    assert grievance_response.status_code == 201, grievance_response.text
    grievance_id = grievance_response.json()["id"]

    task_response = postgres_client.post(
        "/api/v1/office-tasks",
        json={
            "title": "PostgreSQL Office Task",
            "description": "Coordinate water supply follow-up.",
            "constituency_id": constituency_id,
            "priority": "normal",
            "assigned_to_id": actor_id,
            "due_at": "2030-01-01T10:00:00+05:30",
        },
    )
    assert task_response.status_code == 201, task_response.text
    task_id = task_response.json()["id"]
    assert task_response.json()["status"] == "open"

    update_response = postgres_client.patch(
        f"/api/v1/office-tasks/{task_id}",
        json={"status": "in_progress", "priority": "high"},
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["status"] == "in_progress"
    assert update_response.json()["priority"] == "high"

    history_response = postgres_client.get(f"/api/v1/office-tasks/{task_id}/history")
    assert history_response.status_code == 200, history_response.text
    assert any(
        row["from_status"] == "open" and row["to_status"] == "in_progress"
        for row in history_response.json()
    )

    follow_up_response = postgres_client.post(
        f"/api/v1/office-tasks/{task_id}/follow-ups",
        json={
            "due_at": "2030-01-02T11:30:00+05:30",
            "assigned_to_id": actor_id,
        },
    )
    assert follow_up_response.status_code == 201, follow_up_response.text
    follow_up_id = follow_up_response.json()["id"]
    assert follow_up_response.json()["status"] == "open"

    follow_up_update = postgres_client.patch(
        f"/api/v1/office-tasks/{task_id}/follow-ups/{follow_up_id}",
        json={"status": "completed"},
    )
    assert follow_up_update.status_code == 200, follow_up_update.text
    assert follow_up_update.json()["status"] == "completed"
    assert follow_up_update.json()["completed_at"] is not None

    follow_up = db.get(OfficeTaskFollowUp, follow_up_id)
    assert follow_up is not None
    assert follow_up.status == "completed"

    link_response = postgres_client.post(
        f"/api/v1/office-tasks/{task_id}/grievances/{grievance_id}"
    )
    assert link_response.status_code == 201, link_response.text
    link_payload = link_response.json()
    assert link_payload["task_id"] == task_id
    assert link_payload["grievance_id"] == grievance_id
    assert link_payload["added_by_id"] == actor_id
    assert set(link_payload) == {"id", "task_id", "grievance_id", "added_by_id", "created_at"}

    links_response = postgres_client.get(f"/api/v1/office-tasks/{task_id}/grievances")
    assert links_response.status_code == 200, links_response.text
    assert len(links_response.json()) == 1
    assert links_response.json()[0]["grievance_id"] == grievance_id

    unlink_response = postgres_client.delete(
        f"/api/v1/office-tasks/{task_id}/grievances/{grievance_id}"
    )
    assert unlink_response.status_code == 204

    remaining_links = postgres_client.get(f"/api/v1/office-tasks/{task_id}/grievances")
    assert remaining_links.status_code == 200
    assert remaining_links.json() == []

    task = db.get(OfficeTask, task_id)
    assert task is not None
    assert task.status == "in_progress"
    assert task.assigned_to_id == postgres_context["admin_user"].id

    status_history = db.scalars(
        select(OfficeTaskStatusHistory).where(OfficeTaskStatusHistory.task_id == task_id)
    ).all()
    assert len(status_history) == 2

    assert db.scalar(
        select(OfficeTaskGrievanceLink).where(
            OfficeTaskGrievanceLink.task_id == task_id,
            OfficeTaskGrievanceLink.grievance_id == grievance_id,
        )
    ) is None

    actions = set(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.target_id == task_id,
                AuditLog.event_category == "OFFICE_TASK_MANAGEMENT",
            )
        ).all()
    )
    assert {
        "OFFICE_TASK_CREATED",
        "OFFICE_TASK_UPDATED",
        "OFFICE_TASK_FOLLOW_UP_CREATED",
        "OFFICE_TASK_FOLLOW_UP_UPDATED",
        "OFFICE_TASK_GRIEVANCE_LINKED",
        "OFFICE_TASK_GRIEVANCE_UNLINKED",
    }.issubset(actions)
