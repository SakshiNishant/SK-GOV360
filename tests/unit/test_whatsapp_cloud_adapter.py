from urllib.error import URLError
from uuid import uuid4

import pytest

from app.contracts.events import NotificationIntent
from app.services.whatsapp_cloud import WhatsAppCloudApiAdapter, WhatsAppCloudConfig, WhatsAppDeliveryError


class FakeClient:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result or {"messages": [{"id": "wamid.ABC123"}]}, error, []

    def post(self, url, *, headers, json_body, timeout):
        self.calls.append((url, headers, json_body, timeout))
        if self.error:
            raise self.error
        return self.result


class RecipientResolver:
    def __init__(self, value="+919876543210"):
        self.value = value

    def resolve_e164(self, recipient_user_id):
        return self.value


class TemplateRenderer:
    def render(self, intent):
        return {"name": "office_task_update", "language": {"code": "mr"}, "components": []}


def make_intent(channel="whatsapp"):
    return NotificationIntent(idempotency_key="task-123-update-v1", recipient_user_id=uuid4(), channel=channel,
        template_key="office_task.update", locale="mr", related_resource_type="office_task",
        related_resource_id=uuid4(), requested_by_id=uuid4(), correlation_id="req-123")


def make_config():
    return WhatsAppCloudConfig(phone_number_id="123456789012345", access_token="test-token-never-log", api_version="v99.0", timeout_seconds=5)


def test_cloud_adapter_sends_only_template_payload_and_returns_provider_id():
    client = FakeClient()
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(), client=client)
    assert adapter.deliver(make_intent()) == "wamid.ABC123"
    url, headers, payload, timeout = client.calls[0]
    assert url.endswith("/123456789012345/messages")
    assert headers["Authorization"] == "Bearer test-token-never-log"
    assert payload["type"] == "template" and payload["template"]["name"] == "office_task_update"
    assert "text" not in payload and timeout == 5


def test_adapter_rejects_wrong_channel_before_network_call():
    client = FakeClient()
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(), client=client)
    with pytest.raises(WhatsAppDeliveryError, match="different channel"):
        adapter.deliver(make_intent("email"))
    assert client.calls == []


@pytest.mark.parametrize("number", [None, "12345", "+0123456789", "+123abc45678"])
def test_adapter_rejects_invalid_recipient(number):
    client = FakeClient()
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(number), TemplateRenderer(), client=client)
    with pytest.raises(WhatsAppDeliveryError, match="valid verified WhatsApp number"):
        adapter.deliver(make_intent())
    assert client.calls == []


def test_adapter_never_retries_ambiguous_transport_error():
    client = FakeClient(error=TimeoutError("simulated timeout"))
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(), client=client)
    with pytest.raises(WhatsAppDeliveryError, match="outcome is unknown"):
        adapter.deliver(make_intent())
    assert len(client.calls) == 1


def test_config_hides_access_token_from_repr():
    assert "test-token-never-log" not in repr(make_config())


def test_renderer_cannot_inject_arbitrary_body_fields():
    class UnsafeRenderer:
        def render(self, intent):
            return {"name": "office_task_update", "language": {"code": "mr"}, "body": "unsafe"}
    client = FakeClient()
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), UnsafeRenderer(), client=client)
    with pytest.raises(WhatsAppDeliveryError, match="unsupported payload"):
        adapter.deliver(make_intent())
    assert client.calls == []


def test_invalid_provider_response_is_not_marked_delivered():
    client = FakeClient(result={"messages": []})
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(), client=client)
    with pytest.raises(WhatsAppDeliveryError, match="valid message ID"):
        adapter.deliver(make_intent())


def test_http_429_is_definite_rejection_and_can_be_bounded_retry():
    from urllib.error import HTTPError
    error = HTTPError("https://graph.facebook.com/test", 429, "rate limit", {}, None)
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(),
                                      client=FakeClient(error=error))
    with pytest.raises(WhatsAppDeliveryError) as caught:
        adapter.deliver(make_intent())
    assert caught.value.retryable is True
    assert caught.value.outcome_unknown is False


def test_http_5xx_is_ambiguous_and_must_not_be_retried():
    from urllib.error import HTTPError
    error = HTTPError("https://graph.facebook.com/test", 500, "server error", {}, None)
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(),
                                      client=FakeClient(error=error))
    with pytest.raises(WhatsAppDeliveryError) as caught:
        adapter.deliver(make_intent())
    assert caught.value.outcome_unknown is True
    assert caught.value.retryable is False


def test_malformed_success_response_is_marked_outcome_unknown():
    client = FakeClient(result={"messages": []})
    adapter = WhatsAppCloudApiAdapter(make_config(), RecipientResolver(), TemplateRenderer(), client=client)
    with pytest.raises(WhatsAppDeliveryError) as caught:
        adapter.deliver(make_intent())
    assert caught.value.outcome_unknown is True


def test_meta_otp_sender_uses_only_configured_utility_template_and_code():
    from app.services.whatsapp_cloud import MetaWhatsAppOtpSender, WhatsAppOtpTemplateConfig
    client = FakeClient()
    sender = MetaWhatsAppOtpSender(
        make_config(), WhatsAppOtpTemplateConfig("sk_gov360_login_otp", "mr"),
        client=client,
    )
    provider_id = sender.send_verification_code("+919876543210", "381924")
    assert provider_id == "wamid.ABC123"
    url, headers, payload, timeout = client.calls[0]
    assert url.endswith("/123456789012345/messages")
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "sk_gov360_login_otp"
    assert payload["template"]["language"] == {"code": "mr"}
    assert payload["template"]["components"][0]["parameters"][0]["text"] == "381924"
    assert headers["Authorization"] == "Bearer test-token-never-log"


@pytest.mark.parametrize("recipient,otp", [
    ("9876543210", "123456"), ("+919876543210", "12AB56"),
])
def test_meta_otp_sender_rejects_invalid_input_before_network(recipient, otp):
    from app.services.whatsapp_cloud import MetaWhatsAppOtpSender, WhatsAppOtpTemplateConfig
    client = FakeClient()
    sender = MetaWhatsAppOtpSender(
        make_config(), WhatsAppOtpTemplateConfig("sk_gov360_login_otp", "en"),
        client=client,
    )
    with pytest.raises(WhatsAppDeliveryError):
        sender.send_verification_code(recipient, otp)
    assert client.calls == []


def test_meta_otp_sender_marks_timeout_as_ambiguous_without_retry():
    from app.services.whatsapp_cloud import MetaWhatsAppOtpSender, WhatsAppOtpTemplateConfig
    client = FakeClient(error=TimeoutError("sensitive transport detail"))
    sender = MetaWhatsAppOtpSender(
        make_config(), WhatsAppOtpTemplateConfig("sk_gov360_login_otp", "en"),
        client=client,
    )
    with pytest.raises(WhatsAppDeliveryError) as caught:
        sender.send_verification_code("+919876543210", "381924")
    assert caught.value.outcome_unknown is True
    assert "381924" not in str(caught.value)
    assert len(client.calls) == 1
