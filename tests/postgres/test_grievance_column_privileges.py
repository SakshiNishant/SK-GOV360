import base64
import secrets
from uuid import uuid4

from sqlalchemy import text

from app.core.config import settings


def test_grievance_workflow_uses_column_limited_update_privileges(
    postgres_client,
    postgres_context,
    monkeypatch,
):
    db = postgres_context["db"]
    test_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    monkeypatch.setattr(settings, "GRIEVANCE_ENCRYPTION_KEY", test_key)

    privileges = db.execute(
        text(
            """
            SELECT
                has_table_privilege(current_user, 'grievances.grievances', 'SELECT') AS can_select,
                has_table_privilege(current_user, 'grievances.grievances', 'INSERT') AS can_insert,
                has_table_privilege(current_user, 'grievances.grievances', 'UPDATE') AS table_update,
                has_column_privilege(current_user, 'grievances.grievances', 'status', 'UPDATE') AS status_update,
                has_column_privilege(current_user, 'grievances.grievances', 'priority', 'UPDATE') AS priority_update,
                has_column_privilege(current_user, 'grievances.grievances', 'resolution_encrypted', 'UPDATE') AS resolution_update,
                has_column_privilege(current_user, 'grievances.grievances', 'contact_encrypted', 'UPDATE') AS contact_update,
                has_column_privilege(current_user, 'grievances.grievances', 'content_encrypted', 'UPDATE') AS content_update
            """
        )
    ).mappings().one()

    assert privileges == {
        "can_select": True,
        "can_insert": True,
        "table_update": False,
        "status_update": True,
        "priority_update": True,
        "resolution_update": True,
        "contact_update": False,
        "content_update": False,
    }

    suffix = uuid4().hex[:16].upper()
    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Grievance Workflow Constituency",
            "code": f"GW{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text

    grievance_response = postgres_client.post(
        "/api/v1/grievances",
        json={
            "constituency_id": constituency_response.json()["id"],
            "category": "water_supply",
            "priority": "normal",
            "language": "mr",
            "channel": "office",
            "citizen_name": "PostgreSQL Test Citizen",
            "citizen_mobile": "+919876543210",
            "subject": "Water supply test",
            "description": "Water supply workflow integration test.",
        },
    )
    assert grievance_response.status_code == 201, grievance_response.text
    grievance_id = grievance_response.json()["id"]

    response_text = str(grievance_response.json())
    assert "PostgreSQL Test Citizen" not in response_text
    assert "9876543210" not in response_text
    assert "Water supply workflow integration test." not in response_text

    update_response = postgres_client.patch(
        f"/api/v1/grievances/{grievance_id}",
        json={"status": "triaged", "priority": "high"},
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["status"] == "triaged"
    assert update_response.json()["priority"] == "high"
