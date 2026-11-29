from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, String, Text, UniqueConstraint, func, text
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class Constituency(Base):
    __tablename__ = "constituencies"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_constituency_name_nonempty"),
        CheckConstraint("length(trim(code)) > 0", name="ck_constituency_code_nonempty"),
        UniqueConstraint("code", name="uq_constituency_code"),
        Index(
            "uq_constituency_code_ci", func.upper(text("code")),
            unique=True,
        ),
        {"schema": "constituency"},
    )

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    district: Mapped[str] = mapped_column(String(150), nullable=False)
    state: Mapped[str] = mapped_column(String(150), nullable=False, default="Maharashtra")
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_by: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    areas = relationship("ConstituencyArea", back_populates="constituency")


class ConstituencyArea(Base):
    __tablename__ = "areas"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_constituency_area_name"),
        CheckConstraint(
            "area_type IN ('village', 'gram_panchayat', 'municipal_council', 'ward', 'other')",
            name="ck_constituency_area_type"
        ),
        UniqueConstraint("constituency_id", "code", name="uq_constituency_area_code"),
        UniqueConstraint(
            "constituency_id", "id",
            name="uq_constituency_areas_constituency_id_id",
        ),
        ForeignKeyConstraint(
            ["constituency_id", "parent_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_constituency_area_parent_same_constituency",
            ondelete="RESTRICT",
        ),
        Index("ix_constituency_areas_constituency_id", "constituency_id"),
        Index(
            "uq_constituency_area_code_ci",
            "constituency_id", func.upper(text("code")),
            unique=True,
        ),
        {"schema": "constituency"},
    )

    id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True,
        server_default=text("gen_random_uuid()")
    )
    constituency_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("constituency.constituencies.id", ondelete="RESTRICT"),
        nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    area_type: Mapped[str] = mapped_column(String(30), nullable=False, default="village")
    parent_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_by: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    constituency = relationship("Constituency", back_populates="areas")
