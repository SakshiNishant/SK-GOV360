from uuid import uuid4

from sqlalchemy import select, text

from app.models import AuditLog, DepartmentOffice


def test_department_office_update_uses_least_privilege_app_grant(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]

    privileges = db.execute(
        text(
            """
            SELECT
                has_table_privilege(current_user, 'coordination.department_offices', 'SELECT') AS can_select,
                has_table_privilege(current_user, 'coordination.department_offices', 'INSERT') AS can_insert,
                has_table_privilege(current_user, 'coordination.department_offices', 'UPDATE') AS can_update,
                has_table_privilege(current_user, 'coordination.department_offices', 'DELETE') AS can_delete
            """
        )
    ).mappings().one()

    assert privileges == {
        "can_select": True,
        "can_insert": True,
        "can_update": True,
        "can_delete": False,
    }

    suffix = uuid4().hex[:16].upper()
    department_response = postgres_client.post(
        "/api/v1/departments",
        json={
            "code": f"PG{suffix}",
            "name_en": "PostgreSQL Office Update Department",
            "department_type": "government",
        },
    )
    assert department_response.status_code == 201, department_response.text

    constituency_response = postgres_client.post(
        "/api/v1/constituencies",
        json={
            "name": "PostgreSQL Office Update Constituency",
            "code": f"PO{suffix}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert constituency_response.status_code == 201, constituency_response.text

    department_id = department_response.json()["id"]
    constituency_id = constituency_response.json()["id"]

    office_response = postgres_client.post(
        "/api/v1/departments/offices",
        json={
            "department_id": department_id,
            "constituency_id": constituency_id,
            "name_en": "Original PostgreSQL Office",
            "address": "Original address",
        },
    )
    assert office_response.status_code == 201, office_response.text

    office_id = office_response.json()["id"]
    update_response = postgres_client.patch(
        f"/api/v1/departments/offices/{office_id}",
        json={
            "name_en": "Updated PostgreSQL Office",
            "address": "Updated address",
            "is_active": False,
        },
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["name_en"] == "Updated PostgreSQL Office"
    assert update_response.json()["address"] == "Updated address"
    assert update_response.json()["is_active"] is False
    assert update_response.json()["department_id"] == department_id
    assert update_response.json()["constituency_id"] == constituency_id

    office = db.get(DepartmentOffice, office_id)
    assert office is not None
    assert office.name_en == "Updated PostgreSQL Office"
    assert office.is_active is False

    audit = db.scalar(
        select(AuditLog).where(
            AuditLog.action == "DEPARTMENT_OFFICE_UPDATED",
            AuditLog.target_id == office_id,
        )
    )
    assert audit is not None
    assert audit.before_data["is_active"] is True
    assert audit.after_data["is_active"] is False
    assert audit.after_data["name_en"] == "Updated PostgreSQL Office"
