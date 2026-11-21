
from getpass import getpass

from sqlalchemy import select, or_

from app.db.session import SessionLocal
from app.models import User, Role, UserRole
from app.core.security import hash_password


def main():
    print("\n===== SK-GOV360 SUPER ADMIN CREATION =====\n")

    full_name = input("Admin Full Name: ").strip()
    username = input("Admin Username: ").strip()
    email = input("Admin Email: ").strip().lower()
    mobile = input("Admin Mobile: ").strip()

    if not full_name or not username:
        print("ERROR: Name and Username are required.")
        return

    password = getpass("Create Admin Password: ")
    confirm_password = getpass("Confirm Admin Password: ")

    if len(password) < 12:
        print("ERROR: Password must be at least 12 characters.")
        return

    if password != confirm_password:
        print("ERROR: Passwords do not match.")
        return

    db = SessionLocal()

    try:
        existing_user = db.execute(
            select(User).where(
                or_(
                    User.username == username,
                    User.email == email if email else False,
                    User.mobile == mobile if mobile else False,
                )
            )
        ).scalar_one_or_none()

        if existing_user:
            print("ERROR: Username, Email or Mobile already exists.")
            return

        admin_role = db.execute(
            select(Role).where(Role.name == "Super Admin")
        ).scalar_one_or_none()

        if admin_role is None:
            admin_role = Role(
                name="Super Admin",
                description="Full system administration access",
                is_system_role=True,
            )
            db.add(admin_role)
            db.flush()

        user = User(
            full_name=full_name,
            username=username,
            email=email or None,
            mobile=mobile or None,
            password_hash=hash_password(password),
            is_active=True,
            is_super_admin=True,
        )

        db.add(user)
        db.flush()

        db.add(
            UserRole(
                user_id=user.id,
                role_id=admin_role.id,
            )
        )

        db.commit()

        print("\nSUPER ADMIN CREATED SUCCESSFULLY")
        print("Username:", username)
        print("User ID:", user.id)
        print("Password: Not displayed or stored in plain text.")

    except Exception:
        db.rollback()
        print("ERROR: Admin creation failed. No changes were committed.")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
