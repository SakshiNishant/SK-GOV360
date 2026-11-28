import hashlib

import pytest

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError

from app.api.routes import roles as role_routes
from app.models import (
    AuditLog,
    Permission,
    Role,
    RolePermission,
    UserRole,
)

from app.services.audit import _canonical_json


def verify_audit_hash(audit_log):
    payload = {
        "hash_version": audit_log.hash_version,
        "id": audit_log.id,
        "user_id": (
            str(audit_log.user_id)
            if audit_log.user_id
            else None
        ),
        "action": audit_log.action,
        "module": audit_log.module,
        "record_id": audit_log.record_id,
        "description": audit_log.description,
        "ip_address": audit_log.ip_address,
        "request_id": audit_log.request_id,
        "user_agent": audit_log.user_agent,
        "actor_roles": audit_log.actor_roles,
        "event_category": audit_log.event_category,
        "severity": audit_log.severity,
        "outcome": audit_log.outcome,
        "target_type": audit_log.target_type,
        "target_id": audit_log.target_id,
        "before_data": audit_log.before_data,
        "after_data": audit_log.after_data,
        "event_metadata": audit_log.event_metadata,
        "created_at": audit_log.created_at,
        "previous_hash": audit_log.previous_hash,
    }

    canonical_payload = _canonical_json(payload)

    hash_input = (
        (audit_log.previous_hash or "SK-GOV360-AUDIT-GENESIS-V1")
        + "|"
        + canonical_payload
    )

    expected_hash = hashlib.sha256(
        hash_input.encode("utf-8")
    ).hexdigest()

    assert audit_log.hash_version == 1
    assert len(audit_log.event_hash) == 64
    assert audit_log.event_hash == expected_hash


def test_create_and_update_role_with_audit_chain(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]

    create_response = postgres_client.post(
        "/api/v1/roles/",
        json={
            "name": "PostgreSQL Research Role",
            "description": "Created by integration test",
        },
    )

    assert create_response.status_code == 201

    role_id = create_response.json()["id"]

    role = db.get(Role, role_id)

    assert role is not None
    assert role.name == "PostgreSQL Research Role"
    assert role.is_system_role is False

    update_response = postgres_client.patch(
        f"/api/v1/roles/{role_id}",
        json={
            "description": "Updated by integration test",
        },
    )

    assert update_response.status_code == 200
    assert (
        update_response.json()["description"]
        == "Updated by integration test"
    )

    audit_logs = db.execute(
        select(AuditLog)
        .where(
            AuditLog.target_id == str(role_id),
            AuditLog.module == "ROLE_MANAGEMENT",
        )
        .order_by(AuditLog.id)
    ).scalars().all()

    assert len(audit_logs) == 2

    assert audit_logs[0].action == "CREATE_ROLE"
    assert audit_logs[1].action == "UPDATE_ROLE"

    assert audit_logs[0].actor_roles == ["Super Admin"]

    for audit_log in audit_logs:
        verify_audit_hash(audit_log)

    assert (
        audit_logs[1].previous_hash
        == audit_logs[0].event_hash
    )


def test_assign_and_revoke_permissions_in_postgres(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]

    role = Role(
        name="PostgreSQL Permission Test Role",
        description="Permission integration test",
        is_system_role=False,
    )

    permission_one = Permission(
        code="pg_test.dashboard.view",
        description="PostgreSQL test dashboard permission",
    )

    permission_two = Permission(
        code="pg_test.reports.view",
        description="PostgreSQL test reports permission",
    )

    db.add_all([
        role,
        permission_one,
        permission_two,
    ])
    db.flush()
    db.commit()

    response = postgres_client.put(
        f"/api/v1/roles/{role.id}/permissions",
        json={
            "permission_ids": [
                permission_one.id,
                permission_two.id,
            ]
        },
    )

    assert response.status_code == 200

    assigned_rows = db.execute(
        select(RolePermission)
        .where(RolePermission.role_id == role.id)
    ).scalars().all()

    assert len(assigned_rows) == 2

    assigned_codes = {
    permission["code"]
    for permission in response.json()["permissions"]

    }

    assert assigned_codes == {
        "pg_test.dashboard.view",
        "pg_test.reports.view",
    }

    revoke_response = postgres_client.put(
        f"/api/v1/roles/{role.id}/permissions",
        json={"permission_ids": []},
    )

    assert revoke_response.status_code == 200
    assert revoke_response.json()["permissions"] == []

    remaining_rows = db.execute(
        select(RolePermission)
        .where(RolePermission.role_id == role.id)
    ).scalars().all()

    assert remaining_rows == []

    audit_logs = db.execute(
        select(AuditLog)
        .where(
            AuditLog.target_id == str(role.id),
            AuditLog.action == "UPDATE_ROLE_PERMISSIONS",
        )
        .order_by(AuditLog.id)
    ).scalars().all()

    assert len(audit_logs) == 2

    for audit_log in audit_logs:
        verify_audit_hash(audit_log)

    assert (
        audit_logs[1].previous_hash
        == audit_logs[0].event_hash
    )


def test_super_admin_role_is_protected(
    postgres_client,
    postgres_context,
):
    role = postgres_context["super_admin_role"]
    original_description = role.description

    update_response = postgres_client.patch(
        f"/api/v1/roles/{role.id}",
        json={"description": "Attempted modification"},
    )

    assert update_response.status_code == 403

    permission_response = postgres_client.put(
        f"/api/v1/roles/{role.id}/permissions",
        json={"permission_ids": []},
    )

    assert permission_response.status_code == 403

    assert role.description == original_description


def test_duplicate_role_name_returns_conflict(
    postgres_client,
    postgres_context,
):
    db = postgres_context["db"]

    existing_role = Role(
        name="Existing PostgreSQL Role",
        description="Already exists",
        is_system_role=False,
    )

    db.add(existing_role)
    db.flush()
    db.commit()

    response = postgres_client.post(
        "/api/v1/roles/",
        json={
            "name": "Existing PostgreSQL Role",
            "description": "Duplicate attempt",
        },
    )

    assert response.status_code == 409

    roles = db.execute(
        select(Role).where(
            Role.name == "Existing PostgreSQL Role"
        )
    ).scalars().all()

    assert len(roles) == 1


def test_audit_failure_rolls_back_role_creation(
    postgres_client,
    postgres_context,
    monkeypatch,
):
    db = postgres_context["db"]

    def fail_audit(**kwargs):
        raise RuntimeError("Simulated audit failure")

    monkeypatch.setattr(
        role_routes,
        "create_audit_log",
        fail_audit,
    )

    response = postgres_client.post(
        "/api/v1/roles/",
        json={
            "name": "Role That Must Roll Back",
            "description": "Audit failure test",
        },
    )

    assert response.status_code == 500

    role = db.execute(
        select(Role).where(
            Role.name == "Role That Must Roll Back"
        )
    ).scalar_one_or_none()

    assert role is None


def test_invalid_permission_foreign_key_is_rejected(
    postgres_context,
):
    db = postgres_context["db"]
    role = Role(
        name="Foreign Key Test Role",
        description="FK test",
        is_system_role=False,
    )

    db.add(role)
    db.flush()

    invalid_link = RolePermission(
        role_id=role.id,
        permission_id=999999999,
    )

    db.add(invalid_link)

    with pytest.raises(IntegrityError):
        db.flush()

    db.rollback()


def test_postgres_context_uses_role_membership_as_super_admin_source(
    postgres_context,
):
    db = postgres_context["db"]
    admin_user = postgres_context["admin_user"]
    super_admin_role = postgres_context["super_admin_role"]

    assert admin_user.is_super_admin is False
    assert super_admin_role.is_system_role is True

    membership = db.scalar(
        select(UserRole).where(
            UserRole.user_id == admin_user.id,
            UserRole.role_id == super_admin_role.id,
        )
    )
    assert membership is not None
