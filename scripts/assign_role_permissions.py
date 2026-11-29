import argparse

from sqlalchemy import select, delete

from app.db.session import SessionLocal
from app.models import Role, Permission, RolePermission


ROLE_PERMISSIONS = {
    "MLA / Principal Admin": [
        "constituency.view",
        "constituency.manage",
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
        "constituency.view",
        "constituency.manage",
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
        "constituency.view",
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
        "constituency.view",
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
        "constituency.view",
        "dashboard.view",
        "reports.view",
        "audit.view",
    ],
}


def main():
    parser = argparse.ArgumentParser(
        description="Apply SK-GOV360 role permissions."
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Destructively replace each managed role's permission matrix.",
    )
    args = parser.parse_args()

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
            raise ValueError(
                f"Missing permissions: {sorted(missing_permissions)}"
            )

        desired = {
            roles["Super Admin"].id: {
                permission.id for permission in permissions.values()
            }
        }

        for role_name, codes in ROLE_PERMISSIONS.items():
            desired[roles[role_name].id] = {
                permissions[code].id for code in codes
            }

        for role_id, desired_permission_ids in desired.items():
            existing_ids = set(
                db.execute(
                    select(RolePermission.permission_id).where(
                        RolePermission.role_id == role_id
                    )
                ).scalars().all()
            )

            if args.replace:
                db.execute(
                    delete(RolePermission).where(
                        RolePermission.role_id == role_id
                    )
                )
                to_add = desired_permission_ids
            else:
                to_add = desired_permission_ids - existing_ids

            for permission_id in to_add:
                db.add(
                    RolePermission(
                        role_id=role_id,
                        permission_id=permission_id,
                    )
                )

        db.commit()

        print("\\n===== SK-GOV360 PERMISSION MATRIX =====")
        print("Mode:", "REPLACE" if args.replace else "ADDITIVE")

        for role_name in required_roles:
            role = roles[role_name]
            count = db.execute(
                select(RolePermission).where(
                    RolePermission.role_id == role.id
                )
            ).scalars().all()
            print(f"{role_name}: {len(count)} permissions")

        print("\\nPERMISSION MATRIX APPLIED SUCCESSFULLY")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
