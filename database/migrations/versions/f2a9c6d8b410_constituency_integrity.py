"""Enforce constituency area parent scope and case-insensitive codes.

Revision ID: f2a9c6d8b410
Revises: e7b3c9a1d642
"""

from alembic import op
import sqlalchemy as sa


revision = "f2a9c6d8b410"
down_revision = "e7b3c9a1d642"
branch_labels = None
depends_on = None


def _original_parent_fk_name(bind):
    rows = bind.execute(sa.text("""
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'constituency.areas'::regclass
          AND contype = 'f'
          AND pg_get_constraintdef(oid)
              LIKE 'FOREIGN KEY (parent_id) REFERENCES constituency.areas(id)%'
    """)).scalars().all()

    if len(rows) != 1:
        raise RuntimeError(
            "Expected exactly one original parent_id self-FK on "
            f"constituency.areas; found {len(rows)}: {rows!r}"
        )
    return rows[0]


def upgrade() -> None:
    bind = op.get_bind()

    duplicate_constituency = bind.execute(sa.text("""
        SELECT upper(code)
        FROM constituency.constituencies
        GROUP BY upper(code)
        HAVING count(*) > 1
        LIMIT 1
    """)).first()

    if duplicate_constituency:
        raise RuntimeError(
            "Cannot create case-insensitive constituency code index: "
            f"duplicate normalized code {duplicate_constituency[0]!r}"
        )

    duplicate_area = bind.execute(sa.text("""
        SELECT constituency_id, upper(code)
        FROM constituency.areas
        GROUP BY constituency_id, upper(code)
        HAVING count(*) > 1
        LIMIT 1
    """)).first()

    if duplicate_area:
        raise RuntimeError(
            "Cannot create case-insensitive area code index: "
            f"duplicate normalized code {duplicate_area[1]!r}"
        )

    invalid_parent = bind.execute(sa.text("""
        SELECT child.id
        FROM constituency.areas AS child
        JOIN constituency.areas AS parent
          ON parent.id = child.parent_id
        WHERE child.constituency_id <> parent.constituency_id
        LIMIT 1
    """)).first()

    if invalid_parent:
        raise RuntimeError(
            "Cannot enforce same-constituency parent relationship: "
            f"area {invalid_parent[0]} has a parent in another constituency"
        )

    original_fk = _original_parent_fk_name(bind)

    op.create_unique_constraint(
        "uq_constituency_areas_constituency_id_id",
        "areas",
        ["constituency_id", "id"],
        schema="constituency",
    )

    op.drop_constraint(
        original_fk,
        "areas",
        schema="constituency",
        type_="foreignkey",
    )

    op.create_foreign_key(
        "fk_constituency_area_parent_same_constituency",
        "areas",
        "areas",
        ["constituency_id", "parent_id"],
        ["constituency_id", "id"],
        source_schema="constituency",
        referent_schema="constituency",
        ondelete="RESTRICT",
    )

    op.create_index(
        "uq_constituency_code_ci",
        "constituencies",
        [sa.text("upper(code)")],
        unique=True,
        schema="constituency",
    )

    op.create_index(
        "uq_constituency_area_code_ci",
        "areas",
        ["constituency_id", sa.text("upper(code)")],
        unique=True,
        schema="constituency",
    )


def downgrade() -> None:
    op.drop_index(
        "uq_constituency_area_code_ci",
        table_name="areas",
        schema="constituency",
    )
    op.drop_index(
        "uq_constituency_code_ci",
        table_name="constituencies",
        schema="constituency",
    )

    op.drop_constraint(
        "fk_constituency_area_parent_same_constituency",
        "areas",
        schema="constituency",
        type_="foreignkey",
    )

    op.create_foreign_key(
        "areas_parent_id_fkey",
        "areas",
        "areas",
        ["parent_id"],
        ["id"],
        source_schema="constituency",
        referent_schema="constituency",
        ondelete="RESTRICT",
    )

    op.drop_constraint(
        "uq_constituency_areas_constituency_id_id",
        "areas",
        schema="constituency",
        type_="unique",
    )
