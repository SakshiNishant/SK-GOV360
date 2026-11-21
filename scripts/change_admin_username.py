
from sqlalchemy import text
from app.db.session import engine

OLD_USERNAME = "NIshantBodke"
NEW_USERNAME = "NishantBodke"

with engine.begin() as connection:
    result = connection.execute(
        text("""
            UPDATE core.users
            SET username = :new_username
            WHERE username = :old_username
            RETURNING username, is_active, is_super_admin
        """),
        {
            "new_username": NEW_USERNAME,
            "old_username": OLD_USERNAME,
        },
    )

    updated_user = result.mappings().first()

    if updated_user:
        print("USERNAME UPDATED SUCCESSFULLY")
        print(dict(updated_user))
    else:
        print("OLD USERNAME NOT FOUND. NO CHANGE MADE.")
