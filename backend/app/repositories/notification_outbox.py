from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.contracts.audit import AuditEvent, write_audit_event
from app.contracts.events import NotificationIntent
from app.models.notification_outbox import NotificationOutbox

class NotificationOutboxRepository:
    """Persist consent-approved metadata and its audit event in one transaction."""
    def __init__(self,db:Session): self.db=db
    def enqueue_once(self,intent:NotificationIntent,audit_event:AuditEvent)->bool:
        statement=insert(NotificationOutbox).values(
            idempotency_key=intent.idempotency_key,
            recipient_user_id=intent.recipient_user_id,
            channel=intent.channel.value,
            template_key=intent.template_key,
            locale=intent.locale,
            related_resource_type=intent.related_resource_type,
            related_resource_id=intent.related_resource_id,
            requested_by_id=intent.requested_by_id,
            correlation_id=intent.correlation_id,
            status="queued",
        ).on_conflict_do_nothing(index_elements=[NotificationOutbox.idempotency_key]).returning(NotificationOutbox.id)
        inserted_id=self.db.execute(statement).scalar_one_or_none()
        if inserted_id is None: return False
        write_audit_event(self.db,audit_event)
        return True
