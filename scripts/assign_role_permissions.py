from sqlalchemy import select, delete
from app.db.session import SessionLocal
from app.models import Role, Permission, RolePermission

ROLE_PERMISSIONS = {
    "MLA / Principal Admin": [
        "dashboard.view",
        "reports.view", "reports.create",
        "documents.view", "documents.manage",
        "grievances.view", "grievances.manage",
        "development.view", "development.manage",
        "meetings.view", "meetings.manage",
        "research.view", "research.manage",
        "content.view", "content.create", "content.approve",
        "ai.assistant.use",
        "ai.analysis.use",
        "ai.research.use",
        "ai.report.generate",
        "ai.document.analyze",
    ],
    "PA / Office Manager": [
        "dashboard.view", "users.view",
        "reports.view", "reports.create",
        "documents.view", "documents.manage",
        "grievances.view", "grievances.manage",
        "development.view",
        "meetings.view", "meetings.manage",
        "ai.assistant.use",
        "ai.analysis.use",
        "ai.report.generate",
        "ai.document.analyze",
    ],
    "Department Coordinator": [
        "dashboard.view",
        "reports.view", "reports.create",
        "documents.view", "documents.manage",
        "grievances.view", "grievances.manage",
        "development.view", "development.manage",
        "meetings.view", "meetings.manage",
        "ai.assistant.use",
        "ai.analysis.use",
        "ai.report.generate",
        "ai.document.analyze",
    ],
    "Research Team": [
        "dashboard.view",
        "reports.view", "reports.create",
        "documents.view",
        "development.view",
        "research.view", "research.manage",
        "ai.assistant.use",
        "ai.analysis.use",
        "ai.research.use",
        "ai.report.generate",
        "ai.document.analyze",
    ],
    "Content Team": [
        "dashboard.view",
        "reports.view",
        "documents.view",
        "content.view", "content.create",
        "ai.assistant.use",
        "ai.document.analyze",
    ],
    "Content Approver": [
        "dashboard.view",
        "reports.view",
        "documents.view",
        "content.view", "content.approve",
        "ai.assistant.use",
        "ai.document.analyze",
    ],
    "Viewer / Auditor": [
        "dashboard.view",
        "reports.view",
        "audit.view",
    ],
}

db = SessionLocal()

try:
    roles = {
        role.name: role
        for role in db.execute(select(Role)).scalars().all()
    }

    permissions = {
        permission.code: permission
        for permission in db.execute(select(Permission)).scalars().all()
    }

    required_roles = ["Super Admin", *ROLE_PERMISSIONS.keys()]

    missing_roles = [name for name in required_roles if name not in roles]
    if missing_roles:
        raise ValueError(f"Missing roles: {missing_roles}")

    all_permission_codes = set()
    for codes in ROLE_PERMISSIONS.values():
        all_permission_codes.update(codes)

    missing_permissions = all_permission_codes - set(permissions)
    if missing_permissions:
        raise ValueError(f"Missing permissions: {sorted(missing_permissions)}")

    # Super Admin ला सर्व उपलब्ध Permissions द्या.
    super_admin_role = roles["Super Admin"]
    db.execute(
        delete(RolePermission).where(
            RolePermission.role_id == super_admin_role.id
        )
    )

    for permission in permissions.values():
        db.add(
            RolePermission(
                role_id=super_admin_role.id,
                permission_id=permission.id,
            )
        )

    # उर्वरित सात Roles साठी ठरवलेले अधिकार लागू करा.
    for role_name, permission_codes in ROLE_PERMISSIONS.items():
        role = roles[role_name]

        db.execute(
            delete(RolePermission).where(
                RolePermission.role_id == role.id
            )
        )

        for code in permission_codes:
            db.add(
                RolePermission(
                    role_id=role.id,
                    permission_id=permissions[code].id,
                )
            )

    db.commit()

    print("\n===== SK-GOV360 PERMISSION MATRIX =====")

    for role_name in required_roles:
        role = roles[role_name]
        count = db.execute(
            select(RolePermission).where(
                RolePermission.role_id == role.id
            )
        ).scalars().all()

        print(f"{role_name}: {len(count)} permissions")

    print("\nPERMISSION MATRIX APPLIED SUCCESSFULLY")

except Exception as error:
    db.rollback()
    print("ERROR:", str(error))
    raise

finally:
    db.close()
