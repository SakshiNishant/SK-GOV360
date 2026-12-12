from uuid import uuid4

from sqlalchemy import select

from app.models import (
    AuditLog,
    DevelopmentWork,
    DevelopmentWorkMilestone,
    DevelopmentWorkProgressHistory,
    DevelopmentWorkStatusHistory,
    DevelopmentWorkTask,
)


def test_development_work_lifecycle_milestones_and_office_task_link(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]
    actor_id = str(postgres_context["admin_user"].id)
    suffix = uuid4().hex[:16].upper()

    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Development Work Constituency",
            "code": f"DW{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text
    constituency_id = constituency_response.json()["id"]

    work_response = postgres_client.post(
        "/api/v1/development-works",
        json={
            "title": "PostgreSQL Development Work",
            "description": "Road improvement acceptance test.",
            "category": "road",
            "location_description": "Test village road",
            "constituency_id": constituency_id,
            "financial_year": "2026-27",
            "estimated_cost": "100000.00",
            "approved_budget": "90000.00",
            "funding_source": "Test allocation",
            "start_date": "2026-01-01",
            "expected_completion_date": "2026-12-31",
        },
    )
    assert work_response.status_code == 201, work_response.text
    work_id = work_response.json()["id"]
    assert work_response.json()["status"] == "planned"
    assert work_response.json()["progress_percent"] == 0
    assert work_response.json()["district"] == "Nashik"
    assert work_response.json()["state"] == "Maharashtra"

    update_response = postgres_client.patch(
        f"/api/v1/development-works/{work_id}",
        json={"status": "in_progress", "progress_percent": 25},
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["status"] == "in_progress"
    assert update_response.json()["progress_percent"] == 25

    status_history = postgres_client.get(
        f"/api/v1/development-works/{work_id}/status-history"
    )
    assert status_history.status_code == 200, status_history.text
    assert any(
        row["from_status"] == "planned" and row["to_status"] == "in_progress"
        for row in status_history.json()
    )

    progress_history = postgres_client.get(
        f"/api/v1/development-works/{work_id}/progress-history"
    )
    assert progress_history.status_code == 200, progress_history.text
    assert any(
        row["from_progress"] == 0 and row["to_progress"] == 25
        for row in progress_history.json()
    )

    milestone_response = postgres_client.post(
        f"/api/v1/development-works/{work_id}/milestones",
        json={
            "title": "Complete initial road survey",
            "description": "Survey and measurement.",
            "due_date": "2026-02-15",
        },
    )
    assert milestone_response.status_code == 201, milestone_response.text
    milestone_id = milestone_response.json()["id"]
    assert milestone_response.json()["status"] == "pending"

    milestone_progress = postgres_client.patch(
        f"/api/v1/development-works/{work_id}/milestones/{milestone_id}",
        json={"status": "in_progress"},
    )
    assert milestone_progress.status_code == 200, milestone_progress.text
    assert milestone_progress.json()["status"] == "in_progress"

    milestone_complete = postgres_client.patch(
        f"/api/v1/development-works/{work_id}/milestones/{milestone_id}",
        json={"status": "completed"},
    )
    assert milestone_complete.status_code == 200, milestone_complete.text
    assert milestone_complete.json()["status"] == "completed"
    assert milestone_complete.json()["completed_at"] is not None

    task_response = postgres_client.post(
        "/api/v1/office-tasks",
        json={
            "title": "Development Work Coordination Task",
            "constituency_id": constituency_id,
            "priority": "normal",
        },
    )
    assert task_response.status_code == 201, task_response.text
    task_id = task_response.json()["id"]

    link_response = postgres_client.post(
        f"/api/v1/development-works/{work_id}/tasks/{task_id}"
    )
    assert link_response.status_code == 201, link_response.text
    assert link_response.json()["work_id"] == work_id
    assert link_response.json()["task_id"] == task_id
    assert link_response.json()["linked_by_id"] == actor_id

    list_links = postgres_client.get(f"/api/v1/development-works/{work_id}/tasks")
    assert list_links.status_code == 200, list_links.text
    assert [item["task_id"] for item in list_links.json()] == [task_id]

    unlink_response = postgres_client.delete(
        f"/api/v1/development-works/{work_id}/tasks/{task_id}"
    )
    assert unlink_response.status_code == 204

    assert postgres_client.get(
        f"/api/v1/development-works/{work_id}/tasks"
    ).json() == []

    completion_response = postgres_client.patch(
        f"/api/v1/development-works/{work_id}",
        json={
            "status": "completed",
            "progress_percent": 100,
            "actual_completion_date": "2026-12-10",
        },
    )
    assert completion_response.status_code == 200, completion_response.text
    assert completion_response.json()["status"] == "completed"
    assert completion_response.json()["progress_percent"] == 100

    work = db.get(DevelopmentWork, work_id)
    assert work is not None
    assert work.status == "completed"
    assert work.actual_completion_date.isoformat() == "2026-12-10"

    milestone = db.get(DevelopmentWorkMilestone, milestone_id)
    assert milestone is not None and milestone.status == "completed"

    assert db.scalar(
        select(DevelopmentWorkTask).where(
            DevelopmentWorkTask.work_id == work_id,
            DevelopmentWorkTask.task_id == task_id,
        )
    ) is None

    assert len(db.scalars(
        select(DevelopmentWorkStatusHistory).where(
            DevelopmentWorkStatusHistory.work_id == work_id
        )
    ).all()) == 3

    assert len(db.scalars(
        select(DevelopmentWorkProgressHistory).where(
            DevelopmentWorkProgressHistory.work_id == work_id
        )
    ).all()) == 2

    actions = set(
        db.scalars(
            select(AuditLog.action).where(
                AuditLog.target_id == work_id,
                AuditLog.event_category == "DEVELOPMENT_WORK_MANAGEMENT",
            )
        ).all()
    )
    assert {
        "DEVELOPMENT_WORK_CREATED",
        "DEVELOPMENT_WORK_UPDATED",
        "DEVELOPMENT_WORK_MILESTONE_CREATED",
        "DEVELOPMENT_WORK_MILESTONE_UPDATED",
        "DEVELOPMENT_WORK_TASK_LINKED",
        "DEVELOPMENT_WORK_TASK_UNLINKED",
    }.issubset(actions)
