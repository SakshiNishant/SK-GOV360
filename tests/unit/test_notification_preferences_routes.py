from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.main import app
from app.api.routes import notification_preferences as routes


class _Result:
    def __init__(self, row=None, scalar=None):
        self.row, self.scalar = row, scalar
    def one_or_none(self):
        return self.row
    def scalar_one_or_none(self):
        return self.scalar


class _DB:
    def execute(self, statement):
        return _Result(row=None, scalar=None)
    def rollback(self):
        pass


def _client(monkeypatch, db=None):
    user = SimpleNamespace(id=uuid4(), is_active=True)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db or _DB()
    return TestClient(app), user


def test_notification_preferences_status_is_self_scoped(monkeypatch):
    monkeypatch.setattr(routes, "NotificationConsentLedgerRepository", lambda _db: SimpleNamespace(
        get_consent=lambda *_: SimpleNamespace(value="unknown")
    ))
    client, user = _client(monkeypatch)
    try:
        response = client.get("/api/v1/notifications/me")
        assert response.status_code == 200
        body = response.json()
        assert body["consent_status"] == "unknown"
        assert body["contact_verified"] is False
        assert body["contact_id"] is None
    finally:
        app.dependency_overrides.clear()


def test_consent_api_records_only_authenticated_users_own_choice(monkeypatch):
    captured = {}
    class Ledger:
        def __init__(self, _db): pass
        def record_consent(self, **kwargs): captured.update(kwargs)
    monkeypatch.setattr(routes, "NotificationConsentLedgerRepository", Ledger)
    client, user = _client(monkeypatch)
    try:
        response = client.put("/api/v1/notifications/me/consent", json={"enabled": True})
        assert response.status_code == 200
        assert response.json() == {"consent_status": "allowed"}
        assert captured["recipient_user_id"] == user.id
        assert captured["recorded_by_id"] == user.id
        assert captured["consent_status"] == "allowed"
        assert captured["source"] == "authenticated_portal_explicit_action"
        assert captured["evidence_ref"].startswith("portal-action:")
    finally:
        app.dependency_overrides.clear()


def test_otp_endpoint_fails_closed_when_provider_is_unconfigured(monkeypatch):
    client, _user = _client(monkeypatch)
    monkeypatch.setattr(routes.settings, "NOTIFICATION_CONTACT_ENCRYPTION_KEY", None)
    monkeypatch.setattr(routes.settings, "NOTIFICATION_CONTACT_FINGERPRINT_KEY", None)
    monkeypatch.setattr(routes.settings, "WHATSAPP_PHONE_NUMBER_ID", None)
    monkeypatch.setattr(routes.settings, "WHATSAPP_ACCESS_TOKEN", None)
    monkeypatch.setattr(routes.settings, "WHATSAPP_GRAPH_API_VERSION", "")
    monkeypatch.setattr(routes.settings, "WHATSAPP_OTP_TEMPLATE_NAME", None)
    try:
        response = client.post(
            "/api/v1/notifications/me/whatsapp/challenges",
            json={"phone_e164": "+919876543210"},
        )
        assert response.status_code == 503
        assert "not configured" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()
