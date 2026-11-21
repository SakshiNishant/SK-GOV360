
from getpass import getpass

from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import User
from app.core.security import hash_password


def main():
    db = SessionLocal()

    try:
        user = db.execute(
            select(User).where(
                User.username == "NishantBodke"
            )
        ).scalar_one_or_none()

        if user is None:
            print("Admin user not found.")
            return

        password = getpass("Enter NEW Admin Password: ")
        confirm = getpass("Confirm NEW Admin Password: ")

        if len(password) < 12:
            print("Password must be at least 12 characters.")
            return

        if password != confirm:
            print("Passwords do not match.")
            return

        user.password_hash = hash_password(password)
        db.commit()

        print("ADMIN PASSWORD UPDATED SUCCESSFULLY")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
