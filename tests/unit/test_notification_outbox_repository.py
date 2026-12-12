from uuid import uuid4
from app.contracts.events import NotificationIntent
from app.contracts.audit import AuditEvent
from app.repositories import notification_outbox as outbox_module
from app.repositories.notification_outbox import NotificationOutboxRepository

class Result:
    def __init__(self,value): self.value=value
    def scalar_one_or_none(self): return self.value
class FakeDB:
    def __init__(self,value): self.value=value; self.statements=[]
    def execute(self,statement): self.statements.append(statement); return Result(self.value)

def make_intent():
    return NotificationIntent(idempotency_key="task-123-status-v2",recipient_user_id=uuid4(),channel="in_app",template_key="task.status_changed",locale="mr",related_resource_type="office_task",related_resource_id=uuid4(),requested_by_id=uuid4(),correlation_id="req-123")
def make_audit():
    return AuditEvent(actor_id=uuid4(),action="NOTIFICATION_INTENT_ENQUEUE",module="NOTIFICATIONS",target_type="NOTIFICATION_INTENT",target_id="task-123-status-v2",request_id="req-123",event_category="NOTIFICATION",metadata={"channel":"in_app","template_key":"task.status_changed"})

def test_outbox_insert_and_audit_share_repository_transaction(monkeypatch):
    db=FakeDB(uuid4()); calls=[]
    monkeypatch.setattr(outbox_module,"write_audit_event",lambda session,event:calls.append((session,event)))
    assert NotificationOutboxRepository(db).enqueue_once(make_intent(),make_audit()) is True
    assert len(db.statements)==1 and calls[0][0] is db
    assert calls[0][1].action=="NOTIFICATION_INTENT_ENQUEUE"

def test_duplicate_idempotency_key_does_not_write_second_audit(monkeypatch):
    db=FakeDB(None); calls=[]
    monkeypatch.setattr(outbox_module,"write_audit_event",lambda session,event:calls.append(event))
    assert NotificationOutboxRepository(db).enqueue_once(make_intent(),make_audit()) is False
    assert calls==[]
