"""add enterprise audit fields and integrity

Revision ID: 38a8b3cf8310
Revises: b45c7f1d89a0
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "38a8b3cf8310"
down_revision: Union[str, Sequence[str], None] = "b45c7f1d89a0"
branch_labels = None
depends_on = None


def upgrade() -> None:

    # 1. New audit fields
    op.add_column(
        "audit_logs",
        sa.Column(
            "event_category",
            sa.String(50),
            nullable=False,
            server_default="GENERAL",
        ),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column(
            "severity",
            sa.String(20),
            nullable=False,
            server_default="INFO",
        ),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column(
            "outcome",
            sa.String(20),
            nullable=False,
            server_default="SUCCESS",
        ),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("target_type", sa.String(100), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("target_id", sa.String(100), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("before_data", postgresql.JSONB(), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("after_data", postgresql.JSONB(), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("previous_hash", sa.String(64), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("event_hash", sa.String(64), nullable=True),
        schema="audit",
    )

    op.add_column(
        "audit_logs",
        sa.Column("hash_version", sa.SmallInteger(), nullable=True),
        schema="audit",
    )

    # 2. Check constraints
    op.create_check_constraint(
        "ck_audit_logs_severity",
        "audit_logs",
        "severity IN ('INFO', 'WARNING', 'ERROR', 'CRITICAL')",
        schema="audit",
    )

    op.create_check_constraint(
        "ck_audit_logs_outcome",
        "audit_logs",
        "outcome IN ('SUCCESS', 'FAILURE', 'DENIED', 'BLOCKED')",
        schema="audit",
    )

    op.create_check_constraint(
        "ck_audit_logs_previous_hash_length",
        "audit_logs",
        "previous_hash IS NULL OR length(previous_hash) = 64",
        schema="audit",
    )

    op.create_check_constraint(
        "ck_audit_logs_event_hash_length",
        "audit_logs",
        "event_hash IS NULL OR length(event_hash) = 64",
        schema="audit",
    )

    op.create_check_constraint(
        "ck_audit_logs_hash_version",
        "audit_logs",
        "hash_version IS NULL OR hash_version >= 1",
        schema="audit",
    )

    # 3. Indexes for audit searches
    op.create_index(
        "ix_audit_logs_created_at_id",
        "audit_logs",
        ["created_at", "id"],
        schema="audit",
    )

    op.create_index(
        "ix_audit_logs_action_created_at",
        "audit_logs",
        ["action", "created_at"],
        schema="audit",
    )

    op.create_index(
        "ix_audit_logs_module_created_at",
        "audit_logs",
        ["module", "created_at"],
        schema="audit",
    )

    op.create_index(
        "ix_audit_logs_user_id_created_at",
        "audit_logs",
        ["user_id", "created_at"],
        schema="audit",
    )

    op.create_index(
        "ix_audit_logs_event_category_created_at",
        "audit_logs",
        ["event_category", "created_at"],
        schema="audit",
    )

    op.create_index(
        "ix_audit_logs_severity_created_at",
        "audit_logs",
        ["severity", "created_at"],
        schema="audit",
    )

    op.create_index(
        "ix_audit_logs_request_id",
        "audit_logs",
        ["request_id"],
        schema="audit",
    )

    op.create_index(
        "uq_audit_logs_event_hash",
        "audit_logs",
        ["event_hash"],
        unique=True,
        schema="audit",
    )


def downgrade() -> None:

    # 1. Drop indexes
    op.drop_index(
        "uq_audit_logs_event_hash",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_request_id",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_severity_created_at",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_event_category_created_at",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_user_id_created_at",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_module_created_at",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_action_created_at",
        table_name="audit_logs",
        schema="audit",
    )

    op.drop_index(
        "ix_audit_logs_created_at_id",
        table_name="audit_logs",
        schema="audit",
    )

    # 2. Drop constraints
    op.drop_constraint(
        "ck_audit_logs_hash_version",
        "audit_logs",
        schema="audit",
        type_="check",
    )

    op.drop_constraint(
        "ck_audit_logs_event_hash_length",
        "audit_logs",
        schema="audit",
        type_="check",
    )

    op.drop_constraint(
        "ck_audit_logs_previous_hash_length",
        "audit_logs",
        schema="audit",
        type_="check",
    )

    op.drop_constraint(
        "ck_audit_logs_outcome",
        "audit_logs",
        schema="audit",
        type_="check",
    )

    op.drop_constraint(
        "ck_audit_logs_severity",
        "audit_logs",
        schema="audit",
        type_="check",
    )

    # 3. Drop columns
    op.drop_column("audit_logs", "hash_version", schema="audit")
    op.drop_column("audit_logs", "event_hash", schema="audit")
    op.drop_column("audit_logs", "previous_hash", schema="audit")
    op.drop_column("audit_logs", "metadata", schema="audit")
    op.drop_column("audit_logs", "after_data", schema="audit")
    op.drop_column("audit_logs", "before_data", schema="audit")
    op.drop_column("audit_logs", "target_id", schema="audit")
    op.drop_column("audit_logs", "target_type", schema="audit")
    op.drop_column("audit_logs", "outcome", schema="audit")
    op.drop_column("audit_logs", "severity", schema="audit")
    op.drop_column("audit_logs", "event_category", schema="audit")
