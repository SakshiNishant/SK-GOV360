from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserScopeAssignment(Base):
    """Explicit geography/organization grant, optionally as one exact tuple."""

    __tablename__ = "user_scope_assignments"
    __table_args__ = (
        CheckConstraint(
            "(geography_level IS NULL AND constituency_id IS NULL AND geography_name IS NULL) "
            "OR (geography_level = 'constituency' AND constituency_id IS NOT NULL AND geography_name IS NULL) "
            "OR (geography_level IN ('district', 'state') AND constituency_id IS NULL AND geography_name IS NOT NULL)",
            name="ck_user_scope_assignments_geography_shape",
        ),
        CheckConstraint(
            "(organization_level IS NULL AND department_id IS NULL AND office_id IS NULL) "
            "OR (organization_level = 'department' AND department_id IS NOT NULL AND office_id IS NULL) "
            "OR (organization_level = 'office' AND department_id IS NULL AND office_id IS NOT NULL)",
            name="ck_user_scope_assignments_organization_shape",
        ),
        CheckConstraint(
            "geography_level IS NOT NULL OR organization_level IS NOT NULL",
            name="ck_user_scope_assignments_nonempty_scope",
        ),
        CheckConstraint("length(trim(scope_key)) > 0", name="ck_user_scope_assignments_key_nonempty"),
        CheckConstraint("length(trim(reason)) > 0", name="ck_user_scope_assignments_reason_nonempty"),
        CheckConstraint(
            "(revoked_at IS NULL AND revoked_by_id IS NULL) OR "
            "(revoked_at IS NOT NULL AND revoked_by_id IS NOT NULL)",
            name="ck_user_scope_assignments_revocation_pair",
        ),
        Index("ix_user_scope_assignments_user", "user_id"),
        Index(
            "uq_user_scope_assignments_active_key",
            "user_id",
            "scope_key",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        {"schema": "core"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("core.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    geography_level: Mapped[str | None] = mapped_column(String(20))
    constituency_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"),
    )
    geography_name: Mapped[str | None] = mapped_column(String(150))
    organization_level: Mapped[str | None] = mapped_column(String(20))
    department_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("coordination.departments.id", ondelete="RESTRICT"),
    )
    office_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("coordination.department_offices.id", ondelete="RESTRICT"),
    )
    scope_key: Mapped[str] = mapped_column(String(500), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    granted_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("core.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT")
    )
    revoked_by_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
