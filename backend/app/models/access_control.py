from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    CheckConstraint,
    Index,
    SmallInteger,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint(
            "role_id",
            "permission_id",
            name="uq_role_permissions_role_permission",
        ),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    role_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("core.roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("core.permissions.id", ondelete="CASCADE"),
        nullable=False,
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    __table_args__ = (
        CheckConstraint(
            "severity IN ('INFO', 'WARNING', 'ERROR', 'CRITICAL')",
            name="ck_audit_logs_severity",
        ),
        CheckConstraint(
            "outcome IN ('SUCCESS', 'FAILURE', 'DENIED', 'BLOCKED')",
            name="ck_audit_logs_outcome",
        ),
        CheckConstraint(
            "previous_hash IS NULL OR length(previous_hash) = 64",
            name="ck_audit_logs_previous_hash_length",
        ),
        CheckConstraint(
            "event_hash IS NULL OR length(event_hash) = 64",
            name="ck_audit_logs_event_hash_length",
        ),
        CheckConstraint(
            "hash_version IS NULL OR hash_version >= 1",
            name="ck_audit_logs_hash_version",
        ),
        Index(
            "ix_audit_logs_created_at_id",
            "created_at",
            "id",
        ),
        Index(
            "ix_audit_logs_action_created_at",
            "action",
            "created_at",
        ),
        Index(
            "ix_audit_logs_module_created_at",
            "module",
            "created_at",
        ),
        Index(
            "ix_audit_logs_user_id_created_at",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_audit_logs_event_category_created_at",
            "event_category",
            "created_at",
        ),
        Index(
            "ix_audit_logs_severity_created_at",
            "severity",
            "created_at",
        ),
        Index(
            "ix_audit_logs_request_id",
            "request_id",
        ),
        Index(
            "uq_audit_logs_event_hash",
            "event_hash",
            unique=True,
        ),
        {"schema": "audit"},
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("core.users.id", ondelete="SET NULL"),
        nullable=True,
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    module: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    record_id: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(45))

    request_id: Mapped[str | None] = mapped_column(String(100))
    user_agent: Mapped[str | None] = mapped_column(String(500))

    actor_roles: Mapped[list[str] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    event_category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        server_default="GENERAL",
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="INFO",
    )

    outcome: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="SUCCESS",
    )

    target_type: Mapped[str | None] = mapped_column(String(100))
    target_id: Mapped[str | None] = mapped_column(String(100))

    before_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    after_data: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # SQLAlchemy Base.metadata is reserved.
    # Database column name remains "metadata".
    event_metadata: Mapped[dict | None] = mapped_column(
        "metadata",
        JSONB,
        nullable=True,
    )

    previous_hash: Mapped[str | None] = mapped_column(String(64))
    event_hash: Mapped[str | None] = mapped_column(String(64))
    hash_version: Mapped[int | None] = mapped_column(SmallInteger)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
