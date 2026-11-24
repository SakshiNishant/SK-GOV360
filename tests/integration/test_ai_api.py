import pytest

from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from ai_engine.core.contracts import AIResponse

from app.main import app
from app.core import dependencies as auth_dependencies
from app.core import permissions as permission_dependencies
from app.db.session import get_db
from app.api.routes import ai as ai_routes


@pytest.fixture(autouse=True)
def clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def make_test_user():
    return SimpleNamespace(
        id=uuid4(),
        full_name="AI Test User",
        username="ai_test_user",
        is_super_admin=False,
    )


def configure_authorized_user(monkeypatch):
    user = make_test_user()

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[
        get_db
    ] = lambda: object()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: code == "ai.assistant.use",
    )

    return user


def test_ai_api_returns_401_without_authentication():
    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "नमस्कार",
            "language": "mr",
        },
    )

    assert response.status_code == 401


def test_ai_api_returns_403_without_permission(monkeypatch):
    user = make_test_user()

    app.dependency_overrides[
        auth_dependencies.get_current_user
    ] = lambda: user

    app.dependency_overrides[
        get_db
    ] = lambda: object()

    monkeypatch.setattr(
        permission_dependencies,
        "user_is_super_admin",
        lambda db, user_id: False,
    )

    monkeypatch.setattr(
        permission_dependencies,
        "user_has_permission",
        lambda db, user_id, code: False,
    )

    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "नमस्कार",
            "language": "mr",
        },
    )

    assert response.status_code == 403


def test_ai_api_returns_503_when_ai_is_disabled(monkeypatch):
    configure_authorized_user(monkeypatch)

    audit_events = []

    def fake_audit(**kwargs):
        audit_events.append(kwargs)

    monkeypatch.setattr(
        ai_routes,
        "_record_ai_audit",
        fake_audit,
    )

    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "नागरिकांच्या तक्रारींचा सारांश तयार करा.",
            "language": "mr",
        },
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "AI Assistant is currently unavailable."
    )

    assert len(audit_events) == 1
    assert audit_events[0]["action_outcome"] == "BLOCKED"
    assert audit_events[0]["event_metadata"]["reason"] == (
        "AI_ENGINE_DISABLED"
    )

    assert response.headers.get("X-Request-ID")


@pytest.mark.parametrize("language", ["mr", "hi", "en"])
def test_ai_api_accepts_supported_languages_when_disabled(
    monkeypatch,
    language,
):
    configure_authorized_user(monkeypatch)

    monkeypatch.setattr(
        ai_routes,
        "_record_ai_audit",
        lambda **kwargs: None,
    )

    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "Test prompt",
            "language": language,
        },
    )

    assert response.status_code == 503


@pytest.mark.parametrize(
    "extra_field",
    [
        {"request_id": "client-controlled-id"},
        {"provider": "mock"},
    ],
)
def test_ai_api_rejects_client_controlled_fields(
    monkeypatch,
    extra_field,
):
    configure_authorized_user(monkeypatch)

    client = TestClient(app)

    payload = {
        "prompt": "Test prompt",
        "language": "en",
        **extra_field,
    }

    response = client.post(
        "/api/v1/ai/assistant",
        json=payload,
    )

    assert response.status_code == 422


def test_ai_api_rejects_empty_prompt(monkeypatch):
    configure_authorized_user(monkeypatch)

    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "",
            "language": "mr",
        },
    )

    assert response.status_code == 422


def test_ai_api_success_returns_response_and_safe_audit(
    monkeypatch,
):
    configure_authorized_user(monkeypatch)

    generated_requests = []
    audit_events = []

    async def fake_generate(ai_request):
        generated_requests.append(ai_request)

        return AIResponse(
            request_id=ai_request.request_id,
            content="हा चाचणी AI प्रतिसाद आहे.",
            language=ai_request.language,
            provider="mock",
            input_tokens=10,
            output_tokens=20,
        )

    def fake_audit(**kwargs):
        audit_events.append(kwargs)

    monkeypatch.setattr(
        ai_routes.ai_assistant,
        "generate",
        fake_generate,
    )

    monkeypatch.setattr(
        ai_routes,
        "_record_ai_audit",
        fake_audit,
    )

    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "नागरिकांच्या तक्रारींचा सारांश तयार करा.",
            "language": "mr",
            "max_output_tokens": 500,
        },
    )

    assert response.status_code == 200
    assert response.json()["provider"] == "mock"
    assert response.json()["language"] == "mr"

    assert len(generated_requests) == 1

    request_id = response.headers["X-Request-ID"]

    assert generated_requests[0].request_id == request_id
    assert response.json()["request_id"] == request_id

    assert len(audit_events) == 1

    audit_event = audit_events[0]

    assert audit_event["action_outcome"] == "SUCCESS"
    assert audit_event["severity"] == "INFO"

    assert "prompt" not in audit_event
    assert "content" not in audit_event
    assert "prompt" not in audit_event["event_metadata"]
    assert "content" not in audit_event["event_metadata"]

    assert audit_event["event_metadata"]["provider"] == "mock"

def test_ai_api_does_not_return_response_when_audit_commit_fails(
    monkeypatch,
):
    configure_authorized_user(monkeypatch)

    class FakeDB:
        committed = False
        rolled_back = False

        def commit(self):
            raise RuntimeError("Simulated database commit failure")

        def rollback(self):
            self.rolled_back = True

    fake_db = FakeDB()

    app.dependency_overrides[get_db] = lambda: fake_db

    async def fake_generate(ai_request):
        return AIResponse(
            request_id=ai_request.request_id,
            content="हा गोपनीय AI प्रतिसाद आहे.",
            language=ai_request.language,
            provider="mock",
            input_tokens=10,
            output_tokens=20,
        )

    monkeypatch.setattr(
        ai_routes.ai_assistant,
        "generate",
        fake_generate,
    )

    monkeypatch.setattr(
        ai_routes,
        "create_audit_log",
        lambda **kwargs: None,
    )

    client = TestClient(app)

    response = client.post(
        "/api/v1/ai/assistant",
        json={
            "prompt": "Test prompt",
            "language": "mr",
        },
    )

    assert response.status_code == 503

    assert response.json()["detail"] == (
        "AI audit logging is currently unavailable."
    )

    assert fake_db.rolled_back is True
    assert fake_db.committed is False

    assert "हा गोपनीय AI प्रतिसाद आहे." not in response.text
    assert "Simulated database commit failure" not in response.text
