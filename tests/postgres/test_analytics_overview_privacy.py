import base64
import secrets
from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.models import Permission, RolePermission


def test_analytics_overview_returns_only_scoped_status_aggregates(
    postgres_client,
    postgres_context,
    monkeypatch,
):
    db = postgres_context["db"]
    super_admin_role = postgres_context["super_admin_role"]
    test_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", test_key)

    required_permissions = (
        "reports.view",
        "grievances.view",
        "office_tasks.view",
        "development.view",
        "issues.view",
    )
    for code in required_permissions:
        permission = db.scalar(select(Permission).where(Permission.code == code))
        if permission is None:
            permission = Permission(
                code=code,
                description=f"PostgreSQL analytics acceptance permission: {code}",
            )
            db.add(permission)
            db.flush()
        existing = db.scalar(
            select(RolePermission).where(
                RolePermission.role_id == super_admin_role.id,
                RolePermission.permission_id == permission.id,
            )
        )
        if existing is None:
            db.add(
                RolePermission(
                    role_id=super_admin_role.id,
                    permission_id=permission.id,
                )
            )
    db.commit()

    suffix = uuid4().hex[:16].upper()
    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Analytics Constituency",
            "code": f"AN{suffix}",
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
            "citizen_name": "Analytics Private Citizen",
            "citizen_mobile": "+919876543210",
            "subject": "Private grievance subject",
            "description": "Private grievance narrative must never enter analytics.",
        },
    )
    assert grievance_response.status_code == 201, grievance_response.text

    task_response = postgres_client.post(
        "/api/v1/office-tasks",
        json={
            "title": "Analytics Office Task",
            "constituency_id": constituency_id,
            "priority": "normal",
        },
    )
    assert task_response.status_code == 201, task_response.text

    work_response = postgres_client.post(
        "/api/v1/development-works",
        json={
            "title": "Analytics Development Work",
            "category": "road",
            "constituency_id": constituency_id,
            "financial_year": "2026-27",
        },
    )
    assert work_response.status_code == 201, work_response.text

    issue_response = postgres_client.post(
        "/api/v1/issues",
        json={
            "title": "Analytics Internal Issue",
            "constituency_id": constituency_id,
            "classification": "internal",
        },
    )
    assert issue_response.status_code == 201, issue_response.text

    analytics_response = postgres_client.get(
        f"/api/v1/analytics/overview?constituency_id={constituency_id}"
    )
    assert analytics_response.status_code == 200, analytics_response.text
    payload = analytics_response.json()

    assert payload["metric_version"] == "1.0"
    assert payload["scope"] == {
        "type": "constituencies",
        "constituency_ids": [constituency_id],
    }
    assert payload["metrics"]["grievances"]["total"] == 1
    assert payload["metrics"]["grievances"]["by_status"] == {"submitted": 1}
    assert payload["metrics"]["office_tasks"]["total"] == 1
    assert payload["metrics"]["office_tasks"]["by_status"] == {"open": 1}
    assert payload["metrics"]["development_works"]["total"] == 1
    assert payload["metrics"]["development_works"]["by_status"] == {"planned": 1}
    assert payload["metrics"]["issues"]["total"] == 1
    assert payload["metrics"]["issues"]["by_status"] == {"new": 1}

    rendered = str(payload)
    assert "Analytics Private Citizen" not in rendered
    assert "9876543210" not in rendered
    assert "Private grievance subject" not in rendered
    assert "Private grievance narrative" not in rendered
    assert "contact_encrypted" not in rendered
    assert "content_encrypted" not in rendered
