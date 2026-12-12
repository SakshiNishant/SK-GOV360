"""Strict WhatsApp Cloud API adapter for approved, server-rendered templates.

Uses only the Python standard library. Ambiguous transport outcomes are never
retried automatically because the provider may already have accepted a message.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from app.contracts.events import NotificationChannel, NotificationIntent


class WhatsAppDeliveryError(RuntimeError):
    """Sanitized provider failure; never includes credentials or response bodies."""
    def __init__(self, message: str, *, outcome_unknown: bool = False, retryable: bool = False):
        super().__init__(message)
        self.outcome_unknown = outcome_unknown
        self.retryable = retryable


@dataclass(frozen=True)
class WhatsAppCloudConfig:
    phone_number_id: str
    access_token: str = field(repr=False)
    api_version: str
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9]{5,30}", self.phone_number_id):
            raise ValueError("A valid WhatsApp phone number ID is required")
        if not self.access_token or not self.access_token.strip() or any(c in self.access_token for c in "\r\n"):
            raise ValueError("A valid WhatsApp access token is required")
        if not re.fullmatch(r"v[0-9]{1,2}\.[0-9]{1,2}", self.api_version):
            raise ValueError("WhatsApp Graph API version must use vNN.NN format")
        if not 1 <= self.timeout_seconds <= 30:
            raise ValueError("WhatsApp timeout must be between 1 and 30 seconds")


class WhatsAppRecipientResolver(Protocol):
    def resolve_e164(self, recipient_user_id: UUID) -> str | None: ...


class WhatsAppTemplateRenderer(Protocol):
    def render(self, intent: NotificationIntent) -> dict: ...


class WhatsAppHttpClient(Protocol):
    def post(self, url: str, *, headers: dict, json_body: dict, timeout: float) -> dict: ...


class _UrllibWhatsAppClient:
    def post(self, url: str, *, headers: dict, json_body: dict, timeout: float) -> dict:
        request = Request(url, data=json.dumps(json_body).encode("utf-8"), headers=headers, method="POST")
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(65537).decode("utf-8"))


class WhatsAppCloudApiAdapter:
    """Sends only allowlisted WhatsApp template payloads through Graph API."""

    def __init__(self, config: WhatsAppCloudConfig, recipient_resolver: WhatsAppRecipientResolver,
                 template_renderer: WhatsAppTemplateRenderer, *, client: WhatsAppHttpClient | None = None) -> None:
        self._config = config
        self._recipient_resolver = recipient_resolver
        self._template_renderer = template_renderer
        self._client = client or _UrllibWhatsAppClient()

    def deliver(self, intent: NotificationIntent) -> str:
        if intent.channel is not NotificationChannel.WHATSAPP:
            raise WhatsAppDeliveryError("WhatsApp adapter received a different channel")
        recipient = self._recipient_resolver.resolve_e164(intent.recipient_user_id)
        if not isinstance(recipient, str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", recipient):
            raise WhatsAppDeliveryError("Recipient has no valid verified WhatsApp number")
        template = self._template_renderer.render(intent)
        if not isinstance(template, dict) or set(template) - {"name", "language", "components"}:
            raise WhatsAppDeliveryError("Template renderer returned an unsupported payload")
        name, language = template.get("name"), template.get("language")
        components = template.get("components", [])
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_]{3,120}", name):
            raise WhatsAppDeliveryError("An approved WhatsApp template is required")
        if not isinstance(language, dict) or set(language) != {"code"} or not re.fullmatch(r"[a-z]{2}(?:_[A-Z]{2})?", str(language.get("code", ""))):
            raise WhatsAppDeliveryError("A valid approved template language is required")
        if not isinstance(components, list) or len(components) > 10:
            raise WhatsAppDeliveryError("Template components are invalid")
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": recipient,
                   "type": "template", "template": {"name": name, "language": language, "components": components}}
        url = f"https://graph.facebook.com/{self._config.api_version}/{self._config.phone_number_id}/messages"
        headers = {"Authorization": f"Bearer {self._config.access_token}", "Content-Type": "application/json"}
        try:
            data = self._client.post(url, headers=headers, json_body=payload, timeout=self._config.timeout_seconds)
        except HTTPError as exc:
            if exc.code >= 500:
                raise WhatsAppDeliveryError(
                    "WhatsApp provider outcome is unknown after a server error",
                    outcome_unknown=True,
                ) from exc
            if exc.code == 429:
                raise WhatsAppDeliveryError(
                    "WhatsApp provider rate-limited the request",
                    retryable=True,
                ) from exc
            raise WhatsAppDeliveryError(f"WhatsApp provider rejected the request (HTTP {exc.code})") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise WhatsAppDeliveryError(
                "WhatsApp provider outcome is unknown; automatic retry is blocked",
                outcome_unknown=True,
            ) from exc
        except Exception as exc:
            raise WhatsAppDeliveryError(
                "WhatsApp provider request failed; outcome requires review",
                outcome_unknown=True,
            ) from exc
        messages = data.get("messages") if isinstance(data, dict) else None
        message_id = messages[0].get("id") if isinstance(messages, list) and messages and isinstance(messages[0], dict) else None
        if not isinstance(message_id, str) or not re.fullmatch(r"wamid\.[A-Za-z0-9._-]+", message_id):
            raise WhatsAppDeliveryError("WhatsApp provider response did not include a valid message ID", outcome_unknown=True)
        return message_id


class ApprovedWhatsAppTemplateRenderer:
    """Only explicitly allowlisted Meta templates can be rendered for delivery."""
    def __init__(self, approved_templates: dict[tuple[str, str], tuple[str, list]]):
        self._templates = dict(approved_templates)

    def render(self, intent: NotificationIntent) -> dict:
        entry = self._templates.get((intent.template_key, intent.locale))
        if entry is None:
            raise WhatsAppDeliveryError("No approved WhatsApp template is configured")
        name, components = entry
        if not isinstance(components, list):
            raise WhatsAppDeliveryError("Approved WhatsApp template components are invalid")
        # Deep-copy through JSON to reject non-serializable values and prevent mutation.
        try:
            safe_components = json.loads(json.dumps(components, ensure_ascii=False))
        except (TypeError, ValueError) as exc:
            raise WhatsAppDeliveryError("Approved WhatsApp template components are invalid") from exc
        return {"name": name, "language": {"code": {"mr": "mr", "hi": "hi", "en": "en"}[intent.locale]},
                "components": safe_components}


@dataclass(frozen=True)
class WhatsAppOtpTemplateConfig:
    template_name: str
    language_code: str = "en"

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9_]{3,120}", self.template_name):
            raise ValueError("A Meta-approved OTP template name is required")
        if not re.fullmatch(r"[a-z]{2}(?:_[A-Z]{2})?", self.language_code):
            raise ValueError("A valid OTP template language is required")


class MetaWhatsAppOtpSender:
    """Send a short-lived verification code using a Meta-approved Utility template.

    The template must contain exactly one body text placeholder. The OTP is never
    logged, persisted in plaintext, or included in raised exception messages.
    """
    def __init__(
        self, config: WhatsAppCloudConfig, otp_template: WhatsAppOtpTemplateConfig,
        *, client: WhatsAppHttpClient | None = None,
    ) -> None:
        self._config = config
        self._otp_template = otp_template
        self._client = client or _UrllibWhatsAppClient()

    def send_verification_code(self, recipient_e164: str, otp: str) -> str:
        if not isinstance(recipient_e164, str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", recipient_e164):
            raise WhatsAppDeliveryError("Verification destination is invalid")
        if not isinstance(otp, str) or not re.fullmatch(r"[0-9]{6}", otp):
            raise WhatsAppDeliveryError("Verification code is invalid")
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_e164,
            "type": "template",
            "template": {
                "name": self._otp_template.template_name,
                "language": {"code": self._otp_template.language_code},
                "components": [{
                    "type": "body",
                    "parameters": [{"type": "text", "text": otp}],
                }],
            },
        }
        url = f"https://graph.facebook.com/{self._config.api_version}/{self._config.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self._config.access_token}",
            "Content-Type": "application/json",
        }
        try:
            data = self._client.post(
                url, headers=headers, json_body=payload,
                timeout=self._config.timeout_seconds,
            )
        except HTTPError as exc:
            if exc.code >= 500:
                raise WhatsAppDeliveryError(
                    "WhatsApp OTP provider outcome is unknown",
                    outcome_unknown=True,
                ) from exc
            if exc.code == 429:
                raise WhatsAppDeliveryError(
                    "WhatsApp OTP provider rate-limited the request",
                    retryable=True,
                ) from exc
            raise WhatsAppDeliveryError(
                f"WhatsApp OTP provider rejected the request (HTTP {exc.code})"
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise WhatsAppDeliveryError(
                "WhatsApp OTP provider outcome is unknown",
                outcome_unknown=True,
            ) from exc
        except Exception as exc:
            raise WhatsAppDeliveryError(
                "WhatsApp OTP provider outcome requires review",
                outcome_unknown=True,
            ) from exc
        messages = data.get("messages") if isinstance(data, dict) else None
        message_id = messages[0].get("id") if isinstance(messages, list) and messages and isinstance(messages[0], dict) else None
        if not isinstance(message_id, str) or not re.fullmatch(r"wamid\.[A-Za-z0-9._-]+", message_id):
            raise WhatsAppDeliveryError(
                "WhatsApp OTP provider response did not include a valid message ID",
                outcome_unknown=True,
            )
        return message_id
