from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Grievance(Base):
    __tablename__ = "grievances"
    __table_args__ = (
        CheckConstraint(
            "status IN ('submitted', 'triaged', 'in_progress', 'waiting_on_department', 'resolved', 'closed', 'rejected')",
            name="ck_grievances_status",
        ),
        CheckConstraint("priority IN ('low', 'normal', 'high', 'urgent')", name="ck_grievances_priority"),
        CheckConstraint("language IN ('mr', 'hi', 'en')", name="ck_grievances_language"),
        CheckConstraint(
            "channel IN ('office', 'phone', 'email', 'whatsapp', 'web', 'other')",
            name="ck_grievances_channel",
        ),
        CheckConstraint("category ~ '^[a-z][a-z0-9_]{1,79}$'", name="ck_grievances_category"),
        CheckConstraint("length(trim(reference_code)) > 0", name="ck_grievances_reference_nonempty"),
        CheckConstraint(
            "CASE WHEN octet_length(contact_encrypted) >= 30 THEN get_byte(contact_encrypted, 0) = 1 ELSE false END",
            name="ck_grievances_contact_ciphertext_format",
        ),
        CheckConstraint(
            "CASE WHEN octet_length(content_encrypted) >= 30 THEN get_byte(content_encrypted, 0) = 1 ELSE false END",
            name="ck_grievances_content_ciphertext_format",
        ),
        CheckConstraint(
            "resolution_encrypted IS NULL OR CASE WHEN octet_length(resolution_encrypted) >= 30 THEN get_byte(resolution_encrypted, 0) = 1 ELSE false END",
            name="ck_grievances_resolution_ciphertext_format",
        ),
        ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_grievances_area_in_constituency",
        ),
        Index("uq_grievances_reference_code", "reference_code", unique=True),
        Index("ix_grievances_constituency_status_created", "constituency_id", "status", "created_at"),
        Index("ix_grievances_department_status", "department_id", "status"),
        Index("ix_grievances_assignee_status", "assigned_to_id", "status"),
        {"schema": "grievances"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    reference_code: Mapped[str] = mapped_column(String(40), nullable=False)
    constituency_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "constituency.constituencies.id", name="fk_grievances_constituency_id", ondelete="RESTRICT"
        ), nullable=False
    )
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    department_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "coordination.departments.id", name="fk_grievances_department_id", ondelete="RESTRICT"
        )
    )
    assigned_to_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "core.users.id", name="fk_grievances_assigned_to_id", ondelete="RESTRICT"
        )
    )
    created_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "core.users.id", name="fk_grievances_created_by_id", ondelete="RESTRICT"
        ), nullable=False
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'normal'"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'submitted'"))
    language: Mapped[str] = mapped_column(String(5), nullable=False, server_default=text("'mr'"))
    channel: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'office'"))
    contact_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    resolution_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
