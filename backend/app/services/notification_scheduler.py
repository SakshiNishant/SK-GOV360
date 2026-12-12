"""Standalone notification worker loop. Never imported by API startup."""
from __future__ import annotations
import asyncio
import json
import logging
from app.core.config import settings

logger = logging.getLogger(__name__)


class _WorkerConsentProvider:
    def get_consent(self, recipient_user_id, channel):
        from app.db.session import create_worker_session
        from app.repositories.notification_consent import NotificationConsentLedgerRepository
        with create_worker_session() as db:
            return NotificationConsentLedgerRepository(db).get_consent(recipient_user_id, channel)


def build_whatsapp_otp_sender():
    """Build the Meta WhatsApp OTP sender; does not send until explicitly invoked."""
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp Cloud API credentials are not configured")
    if not settings.WHATSAPP_GRAPH_API_VERSION or not settings.WHATSAPP_OTP_TEMPLATE_NAME:
        raise RuntimeError("WhatsApp Graph API version and approved OTP template are required")
    from app.services.whatsapp_cloud import (
        WhatsAppCloudConfig, WhatsAppOtpTemplateConfig, MetaWhatsAppOtpSender,
    )
    return MetaWhatsAppOtpSender(
        WhatsAppCloudConfig(
            phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
            access_token=settings.WHATSAPP_ACCESS_TOKEN,
            api_version=settings.WHATSAPP_GRAPH_API_VERSION,
        ),
        WhatsAppOtpTemplateConfig(
            template_name=settings.WHATSAPP_OTP_TEMPLATE_NAME,
            language_code=settings.WHATSAPP_OTP_TEMPLATE_LOCALE,
        ),
    )


def build_notification_worker():
    """Build the production adapter graph; requires explicit secrets and approved templates."""
    if not settings.NOTIFICATION_DELIVERY_ENABLED:
        raise RuntimeError("Notification delivery worker is disabled")
    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WhatsApp Cloud API credentials are not configured")
    from app.db.session import create_worker_session
    from app.repositories.notification_delivery import PostgresNotificationDeliveryStore
    from app.services.whatsapp_contact import WhatsAppContactCipher, VerifiedWhatsAppRecipientResolver
    from app.services.whatsapp_cloud import (
        WhatsAppCloudConfig, WhatsAppCloudApiAdapter, ApprovedWhatsAppTemplateRenderer,
    )
    from app.services.notification_delivery_worker import NotificationDeliveryWorker

    try:
        raw_templates = json.loads(settings.WHATSAPP_APPROVED_TEMPLATES_JSON)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Approved WhatsApp template configuration is invalid") from exc
    if not isinstance(raw_templates, dict) or not raw_templates:
        raise RuntimeError("At least one approved WhatsApp template must be configured")
    templates = {}
    for key, value in raw_templates.items():
        if not isinstance(key, str) or "|" not in key or not isinstance(value, dict):
            raise RuntimeError("Approved WhatsApp template configuration is invalid")
        template_key, locale = key.rsplit("|", 1)
        if locale not in {"mr", "hi", "en"} or set(value) - {"name", "components"}:
            raise RuntimeError("Approved WhatsApp template configuration is invalid")
        templates[(template_key, locale)] = (value.get("name"), value.get("components", []))

    cipher = WhatsAppContactCipher.from_settings()
    store = PostgresNotificationDeliveryStore(create_worker_session)
    resolver = VerifiedWhatsAppRecipientResolver(store, cipher)
    renderer = ApprovedWhatsAppTemplateRenderer(templates)
    adapter = WhatsAppCloudApiAdapter(
        WhatsAppCloudConfig(
            phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
            access_token=settings.WHATSAPP_ACCESS_TOKEN,
            api_version=settings.WHATSAPP_GRAPH_API_VERSION,
        ),
        resolver, renderer,
    )
    return NotificationDeliveryWorker(
        store, _WorkerConsentProvider(), adapter, enabled=True,
    )


async def run_notification_worker(worker, worker_id: str, *, stop_event: asyncio.Event | None = None):
    """Run only when explicitly enabled by deployment configuration."""
    if not settings.NOTIFICATION_DELIVERY_ENABLED:
        raise RuntimeError("Notification delivery worker is disabled")
    if stop_event is None:
        stop_event = asyncio.Event()
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(worker.store.recover_expired, 100)
            processed = await asyncio.to_thread(worker.process_one, worker_id)
        except Exception:
            logger.exception("Notification worker iteration failed")
            processed = False
        if not processed:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass


async def main():
    worker = build_notification_worker()
    stop_event = asyncio.Event()
    await asyncio.gather(*(
        run_notification_worker(worker, f"notification-worker-{index + 1}", stop_event=stop_event)
        for index in range(settings.NOTIFICATION_WORKER_CONCURRENCY)
    ))


if __name__ == "__main__":
    asyncio.run(main())
