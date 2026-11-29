"""Grant least-privilege application access to constituency schema.

Revision ID: e7b3c9a1d642
Revises: d4e8a1b7c902
"""

from alembic import op

revision = "e7b3c9a1d642"
down_revision = "d4e8a1b7c902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_roles
                WHERE rolname = 'sk_gov360_app'
            ) THEN
                RAISE EXCEPTION
                    'Required database role sk_gov360_app does not exist';
            END IF;
        END
        $$;
    """)

    # Schema access only; application cannot create schema objects.
    op.execute(
        "GRANT USAGE ON SCHEMA constituency TO sk_gov360_app"
    )

    # Constituency records: read, create and update.
    op.execute("""
        GRANT SELECT, INSERT, UPDATE
        ON TABLE constituency.constituencies
        TO sk_gov360_app
    """)

    # Administrative areas: read and create only.
    op.execute("""
        GRANT SELECT, INSERT
        ON TABLE constituency.areas
        TO sk_gov360_app
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE SELECT, INSERT
        ON TABLE constituency.areas
        FROM sk_gov360_app
    """)

    op.execute("""
        REVOKE SELECT, INSERT, UPDATE
        ON TABLE constituency.constituencies
        FROM sk_gov360_app
    """)

    op.execute(
        "REVOKE USAGE ON SCHEMA constituency FROM sk_gov360_app"
    )
