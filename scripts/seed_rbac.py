
from sqlalchemy import select

from app.db.session import SessionLocal
from app.core.permission_policy import super_admin_assignable_permission_codes
from app.models import Role, Permission, RolePermission


ROLES = [
    ("Super Admin", "Full system administration access"),
    ("MLA / Principal Admin", "Principal office administration"),
    ("PA / Office Manager", "Office operations and coordination"),
    ("Department Coordinator", "Department-level coordination"),
    ("Research Team", "Research and information analysis"),
    ("Content Team", "Content preparation"),
    ("Content Approver", "Content review and approval"),
    ("Viewer / Auditor", "Read-only access and auditing"),
]


PERMISSIONS = [
    ("dashboard.view", "View system dashboard"),
    ("users.view", "View system users"),
    ("users.manage", "Create and manage users"),
    ("roles.view", "View roles and permissions"),
    ("roles.manage", "Manage roles and permissions"),
    ("reports.view", "View reports"),
    ("reports.create", "Generate reports"),
    ("documents.view", "View documents"),
    ("documents.manage", "Manage documents"),
    ("grievances.view", "View public grievances"),
    ("grievances.manage", "Manage grievance records"),
    ("grievances.contact.view", "View protected citizen contact details for grievances"),
    ("grievances.content.view", "View protected grievance case content"),
    ("development.view", "View development works"),
    ("development.manage", "Manage development records"),
    ("meetings.view", "View office meetings"),
    ("meetings.manage", "Manage meeting records"),
    ("office_tasks.view", "View scoped office tasks"),
    ("office_tasks.manage", "Create and manage scoped office tasks"),
    ("research.view", "View research information"),
    ("research.manage", "Manage research records"),
    ("news_monitoring.view", "View scoped news monitoring records"),
    ("news_monitoring.manage", "Manage scoped news sources and captured news metadata"),
    ("issues.view", "View scoped public issue monitoring records"),
    ("issues.manage", "Create and manage scoped issue records and observations"),
    ("issues.review", "Review and transition issue status with documented rationale"),
    ("content.view", "View content"),
    ("content.create", "Create content drafts"),
    ("content.approve", "Approve content for publication"),
    ("audit.view", "View audit logs"),
    ("system.configure", "Configure system settings"),
    ("ai.assistant.use", "Use AI assistant"),
    ("ai.analysis.use", "Use AI analysis and insights"),
    ("ai.research.use", "Use AI research capabilities"),
    ("ai.report.generate", "Generate AI-assisted reports"),
    ("ai.document.analyze", "Analyze documents using AI"),
    ("constituency.view", "View constituencies and administrative areas"),
    ("constituency.manage", "Create and manage constituencies and administrative areas"),
    ("departments.view", "View government department directory"),
    ("departments.manage", "Manage government department directory"),
    ("access_scopes.view", "View user geographic and organizational scope assignments"),
    ("access_scopes.manage", "Grant, update, and revoke user scope assignments"),
]


def main():
    db = SessionLocal()

    try:
        role_records = {}
        permission_records = {}

        for name, description in ROLES:
            role = db.execute(
                select(Role).where(Role.name == name)
            ).scalar_one_or_none()

            if role is None:
                role = Role(
                    name=name,
                    description=description,
                    is_system_role=True,
                )
                db.add(role)
                db.flush()

            role_records[name] = role

        for code, description in PERMISSIONS:
            permission = db.execute(
                select(Permission).where(
                    Permission.code == code
                )
            ).scalar_one_or_none()

            if permission is None:
                permission = Permission(
                    code=code,
                    description=description,
                )
                db.add(permission)
                db.flush()

            permission_records[code] = permission

        # Super Admin receives all registered permissions.
        admin_role = role_records["Super Admin"]

        for code in super_admin_assignable_permission_codes(permission_records):
            permission = permission_records[code]
            existing = db.execute(
                select(RolePermission).where(
                    RolePermission.role_id == admin_role.id,
                    RolePermission.permission_id == permission.id,
                )
            ).scalar_one_or_none()

            if existing is None:
                db.add(
                    RolePermission(
                        role_id=admin_role.id,
                        permission_id=permission.id,
                    )
                )

        db.commit()

        print("\n===== SK-GOV360 RBAC SEED =====")
        print("ROLES:", len(role_records))
        print("PERMISSIONS:", len(permission_records))
        print("SUPER ADMIN: NON-SENSITIVE PERMISSIONS ASSIGNED")
        print("SUPER ADMIN: SENSITIVE PERMISSIONS REQUIRE EXPLICIT ASSIGNMENT")
        print("OTHER ROLES: CREATED, PERMISSIONS NOT YET ASSIGNED")
        print("\nRBAC SEED COMPLETED SUCCESSFULLY")

    except Exception:
        db.rollback()
        print("RBAC SEED FAILED. Changes rolled back.")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
