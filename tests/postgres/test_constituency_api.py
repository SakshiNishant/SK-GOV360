from uuid import uuid4

from sqlalchemy import select

from app.models import AuditLog


def test_constituency_and_area_crud_with_database_audit(
    postgres_client,
    postgres_context,
):
    client = postgres_client
    db = postgres_context["db"]

    unique = uuid4().hex.upper()
    constituency_code = f"PG{unique}"

    constituency_payload = {
        "name": "N" * 200,
        "code": constituency_code,
        "district": "D" * 150,
        "state": "S" * 150,
        "description": "PostgreSQL integration test",
    }

    # Create constituency.
    create_response = client.post(
        "/api/v1/constituencies",
        json=constituency_payload,
    )
    assert create_response.status_code == 201, create_response.text

    constituency = create_response.json()
    constituency_id = constituency["id"]

    assert constituency["code"] == constituency_code
    assert constituency["name"] == "N" * 200
    assert constituency["state"] == "S" * 150

    # Duplicate constituency code must return a conflict.
    duplicate_constituency_response = client.post(
        "/api/v1/constituencies",
        json=constituency_payload,
    )
    assert duplicate_constituency_response.status_code == 409

    # Case-only variation must also conflict.
    case_variant_payload = dict(constituency_payload)
    case_variant_payload["code"] = constituency_code.lower()
    case_variant_response = client.post(
        "/api/v1/constituencies",
        json=case_variant_payload,
    )
    assert case_variant_response.status_code == 409

    # Read constituency by ID.
    get_response = client.get(
        f"/api/v1/constituencies/{constituency_id}"
    )
    assert get_response.status_code == 200, get_response.text
    assert get_response.json()["id"] == constituency_id

    # Update constituency.
    update_response = client.patch(
        f"/api/v1/constituencies/{constituency_id}",
        json={"description": "Updated integration test"},
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["description"] == "Updated integration test"

    # Create area.
    area_code = f"AR{unique}"
    area_payload = {
        "constituency_id": constituency_id,
        "name": "A" * 200,
        "code": area_code,
        "area_type": "village",
    }

    area_create_response = client.post(
        "/api/v1/constituencies/areas",
        json=area_payload,
    )
    assert area_create_response.status_code == 201, area_create_response.text

    area = area_create_response.json()
    assert area["name"] == "A" * 200
    assert area["code"] == area_code

    # Duplicate area code within the same constituency must return a conflict.
    duplicate_area_response = client.post(
        "/api/v1/constituencies/areas",
        json=area_payload,
    )
    assert duplicate_area_response.status_code == 409

    # Case-only variation within the same constituency must conflict.
    case_variant_area_payload = dict(area_payload)
    case_variant_area_payload["code"] = area_code.lower()
    case_variant_area_response = client.post(
        "/api/v1/constituencies/areas",
        json=case_variant_area_payload,
    )
    assert case_variant_area_response.status_code == 409

    # Read areas for the constituency.
    areas_response = client.get(
        f"/api/v1/constituencies/{constituency_id}/areas"
    )
    assert areas_response.status_code == 200, areas_response.text
    assert any(
        item["id"] == area["id"]
        for item in areas_response.json()
    )

    # Confirm all three write operations created real audit records.
    audit_rows = db.scalars(
        select(AuditLog).where(
            AuditLog.event_category == "CONSTITUENCY_MANAGEMENT",
            AuditLog.target_id.in_([constituency_id, area["id"]]),
        )
    ).all()

    assert len(audit_rows) == 3
    assert sum(
        row.target_type == "CONSTITUENCY"
        and row.target_id == constituency_id
        for row in audit_rows
    ) == 2
    assert sum(
        row.target_type == "CONSTITUENCY_AREA"
        and row.target_id == area["id"]
        for row in audit_rows
    ) == 1

    # Verify the audit hash chain fields were populated.
    assert all(row.event_hash and len(row.event_hash) == 64 for row in audit_rows)
    assert all(row.hash_version == 1 for row in audit_rows)


def test_area_parent_must_belong_to_same_constituency(postgres_client):
    client = postgres_client
    unique = uuid4().hex.upper()

    first_response = client.post(
        "/api/v1/constituencies",
        json={
            "name": "First Constituency",
            "code": f"F{unique[:20]}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert first_response.status_code == 201, first_response.text

    second_response = client.post(
        "/api/v1/constituencies",
        json={
            "name": "Second Constituency",
            "code": f"S{unique[:20]}",
            "district": "Nashik",
            "state": "Maharashtra",
        },
    )
    assert second_response.status_code == 201, second_response.text

    first_id = first_response.json()["id"]
    second_id = second_response.json()["id"]

    parent_response = client.post(
        "/api/v1/constituencies/areas",
        json={
            "constituency_id": second_id,
            "name": "Parent Area",
            "code": f"P{unique[:20]}",
            "area_type": "village",
        },
    )
    assert parent_response.status_code == 201, parent_response.text

    child_response = client.post(
        "/api/v1/constituencies/areas",
        json={
            "constituency_id": first_id,
            "name": "Invalid Child Area",
            "code": f"C{unique[:20]}",
            "area_type": "village",
            "parent_id": parent_response.json()["id"],
        },
    )
    assert child_response.status_code == 400, child_response.text
