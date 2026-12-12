from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        CheckConstraint("length(trim(code)) > 0", name="ck_departments_code_nonempty"),
        CheckConstraint("length(trim(name_en)) > 0", name="ck_departments_name_en_nonempty"),
        UniqueConstraint("code", name="uq_departments_code"),
        Index("uq_departments_code_ci", func.upper(text("code")), unique=True),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_mr: Mapped[str | None] = mapped_column(String(200))
    name_hi: Mapped[str | None] = mapped_column(String(200))
    department_type: Mapped[str] = mapped_column(String(40), nullable=False, server_default=text("'government'"))
    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "coordination.departments.id", name="fk_departments_parent_id", ondelete="RESTRICT"
        )
    )
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

    parent = relationship("Department", remote_side=[id], back_populates="children")
    children = relationship("Department", back_populates="parent")


class DepartmentOffice(Base):
    __tablename__ = "department_offices"
    __table_args__ = (
        CheckConstraint("length(trim(name_en)) > 0", name="ck_department_offices_name_nonempty"),
        ForeignKeyConstraint(
            ["constituency_id", "area_id"],
            ["constituency.areas.constituency_id", "constituency.areas.id"],
            name="fk_department_offices_area_in_constituency",
        ),
        Index("ix_department_offices_constituency_id", "constituency_id"),
        Index("ix_department_offices_department_id", "department_id"),
        {"schema": "coordination"},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    department_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "coordination.departments.id", name="fk_department_offices_department_id", ondelete="RESTRICT"
        ), nullable=False
    )
    constituency_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey(
            "constituency.constituencies.id", name="fk_department_offices_constituency_id", ondelete="RESTRICT"
        ), nullable=False
    )
    area_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    name_mr: Mapped[str | None] = mapped_column(String(200))
    name_hi: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    public_phone: Mapped[str | None] = mapped_column(String(30))
    public_email: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
