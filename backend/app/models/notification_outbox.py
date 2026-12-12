from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class NotificationOutbox(Base):
    __tablename__="notification_outbox"
    __table_args__=(
        UniqueConstraint("idempotency_key",name="uq_notification_outbox_idempotency"),
        CheckConstraint("channel IN ('in_app','whatsapp','email','sms')",name="ck_notification_outbox_channel"),
        CheckConstraint("locale IN ('mr','hi','en')",name="ck_notification_outbox_locale"),
        CheckConstraint("status IN ('queued','processing','delivered','failed','cancelled','outcome_unknown')",name="ck_notification_outbox_status"),
        CheckConstraint("attempts >= 0 AND max_attempts BETWEEN 1 AND 10 AND lease_generation >= 0",name="ck_notification_outbox_attempts"),
        Index("ix_notification_outbox_claim", "channel", "status", "next_attempt_at", "created_at"),
        CheckConstraint("length(trim(template_key)) > 0 AND length(trim(related_resource_type)) > 0",name="ck_notification_outbox_reference"),
        Index("ix_notification_outbox_recipient_created","recipient_user_id","created_at"),
        {"schema":"research"},
    )
    id:Mapped[UUID]=mapped_column(PG_UUID(as_uuid=True),primary_key=True,server_default=func.gen_random_uuid())
    idempotency_key:Mapped[str]=mapped_column(String(160),nullable=False)
    recipient_user_id:Mapped[UUID]=mapped_column(PG_UUID(as_uuid=True),ForeignKey("core.users.id",ondelete="RESTRICT"),nullable=False)
    channel:Mapped[str]=mapped_column(String(16),nullable=False)
    template_key:Mapped[str]=mapped_column(String(120),nullable=False)
    locale:Mapped[str]=mapped_column(String(2),nullable=False)
    related_resource_type:Mapped[str]=mapped_column(String(80),nullable=False)
    related_resource_id:Mapped[UUID]=mapped_column(PG_UUID(as_uuid=True),nullable=False)
    requested_by_id:Mapped[UUID|None]=mapped_column(PG_UUID(as_uuid=True),ForeignKey("core.users.id",ondelete="RESTRICT"))
    correlation_id:Mapped[str]=mapped_column(String(100),nullable=False)
    status:Mapped[str]=mapped_column(String(20),nullable=False,server_default=text("'queued'"))
    attempts:Mapped[int]=mapped_column(Integer,nullable=False,server_default=text("0"))
    max_attempts:Mapped[int]=mapped_column(Integer,nullable=False,server_default=text("3"))
    next_attempt_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
    worker_id:Mapped[str|None]=mapped_column(String(100))
    lease_generation:Mapped[int]=mapped_column(Integer,nullable=False,server_default=text("0"))
    lease_expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    provider_message_id:Mapped[str|None]=mapped_column(String(200))
    delivered_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    error_code:Mapped[str|None]=mapped_column(String(80))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
