"""Add document processing job lifecycle fields."""

from alembic import op
import sqlalchemy as sa


revision = "a7f4c92d1e60"
down_revision = "9e1ca5fed254"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "document_processing_jobs",
        sa.Column("worker_id", sa.String(length=100), nullable=True),
        schema="knowledge",
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        schema="knowledge",
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        schema="knowledge",
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        schema="knowledge",
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        schema="knowledge",
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column(
            "max_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3"),
        ),
        schema="knowledge",
    )
    op.add_column(
        "document_processing_jobs",
        sa.Column(
            "lease_generation",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        schema="knowledge",
    )

    op.create_check_constraint(
        "ck_knowledge_jobs_max_attempts",
        "document_processing_jobs",
        "max_attempts >= 1",
        schema="knowledge",
    )
    op.create_check_constraint(
        "ck_knowledge_jobs_lease_generation",
        "document_processing_jobs",
        "lease_generation >= 0",
        schema="knowledge",
    )
    op.create_check_constraint(
        "ck_knowledge_version_sha256_format",
        "document_versions",
        "sha256 ~ '^[0-9a-f]{64}$'",
        schema="knowledge",
    )
    op.create_check_constraint(
        "ck_knowledge_chunk_content_hash",
        "document_chunks",
        "content_hash ~ '^[0-9a-f]{64}$'",
        schema="knowledge",
    )
    op.create_unique_constraint(
        "uq_knowledge_job_version_type",
        "document_processing_jobs",
        ["document_version_id", "job_type"],
        schema="knowledge",
    )

    op.create_index(
        "ix_knowledge_jobs_retry",
        "document_processing_jobs",
        ["status", "next_retry_at", "created_at"],
        schema="knowledge",
    )
    op.create_index(
        "ix_knowledge_jobs_lease",
        "document_processing_jobs",
        ["status", "lease_expires_at"],
        schema="knowledge",
    )


def downgrade():
    op.drop_index(
        "ix_knowledge_jobs_lease",
        table_name="document_processing_jobs",
        schema="knowledge",
    )
    op.drop_index(
        "ix_knowledge_jobs_retry",
        table_name="document_processing_jobs",
        schema="knowledge",
    )
    op.drop_constraint(
        "ck_knowledge_jobs_lease_generation",
        "document_processing_jobs",
        schema="knowledge",
        type_="check",
    )
    op.drop_constraint(
        "ck_knowledge_jobs_max_attempts",
        "document_processing_jobs",
        schema="knowledge",
        type_="check",
    )
    op.drop_constraint(
        "uq_knowledge_job_version_type",
        "document_processing_jobs",
        schema="knowledge",
        type_="unique",
    )
    op.drop_constraint(
        "ck_knowledge_chunk_content_hash",
        "document_chunks",
        schema="knowledge",
        type_="check",
    )
    op.drop_constraint(
        "ck_knowledge_version_sha256_format",
        "document_versions",
        schema="knowledge",
        type_="check",
    )

    for column in (
        "lease_generation",
        "max_attempts",
        "last_error_at",
        "next_retry_at",
        "heartbeat_at",
        "lease_expires_at",
        "worker_id",
    ):
        op.drop_column(
            "document_processing_jobs",
            column,
            schema="knowledge",
        )
