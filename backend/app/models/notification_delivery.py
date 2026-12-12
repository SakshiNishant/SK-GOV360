"""Encrypted, verified WhatsApp destinations and durable delivery metadata."""
from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, LargeBinary, String, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class WhatsAppContact(Base):
    __tablename__ = "whatsapp_verified_contacts"
    __table_args__ = (
        CheckConstraint("length(number_fingerprint) = 64", name="ck_whatsapp_contact_fingerprint"),
        CheckConstraint("verification_status IN ('pending','verified','revoked')", name="ck_whatsapp_contact_status"),
        Index("uq_whatsapp_contact_fingerprint", "number_fingerprint", unique=True),
        Index("ix_whatsapp_contact_user_status", "recipient_user_id", "verification_status"),
        {"schema": "research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    recipient_user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    encrypted_e164: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    number_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'pending'"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class WhatsAppVerificationChallenge(Base):
    __tablename__ = "whatsapp_verification_challenges"
    __table_args__ = (
        CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_whatsapp_challenge_attempts"),
        CheckConstraint("status IN ('pending','verified','expired','locked','cancelled')", name="ck_whatsapp_challenge_status"),
        Index("ix_whatsapp_challenge_user_status", "recipient_user_id", "status", "expires_at"),
        {"schema": "research"},
    )
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    recipient_user_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("core.users.id", ondelete="RESTRICT"), nullable=False)
    encrypted_e164: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    number_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'pending'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
