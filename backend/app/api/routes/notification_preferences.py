"""Authenticated self-service WhatsApp consent and verified-contact endpoints."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models import User
from app.models.notification_delivery import WhatsAppContact
from app.contracts.events import NotificationChannel
from app.repositories.notification_consent import NotificationConsentLedgerRepository
from app.repositories.whatsapp_contact import WhatsAppContactRepository
from app.services.whatsapp_contact import (
    WhatsAppContactCipher, WhatsAppContactVerificationService,
    WhatsAppContactError,
)
from app.services.whatsapp_cloud import (
    MetaWhatsAppOtpSender, WhatsAppCloudConfig, WhatsAppOtpTemplateConfig,
)

router = APIRouter(prefix="/api/v1/notifications/me", tags=["Notification Preferences"])


class ConsentUpdate(BaseModel):
    enabled: bool


class ContactChallengeCreate(BaseModel):
    phone_e164: str = Field(min_length=9, max_length=16, pattern=r"^\+[1-9][0-9]{7,14}$")


class ContactChallengeVerify(BaseModel):
    challenge_id: UUID
    otp: str = Field(pattern=r"^[0-9]{6}$")


def _otp_provider_config():
    if not all((
        settings.NOTIFICATION_CONTACT_ENCRYPTION_KEY,
        settings.NOTIFICATION_CONTACT_FINGERPRINT_KEY,
        settings.WHATSAPP_PHONE_NUMBER_ID,
        settings.WHATSAPP_ACCESS_TOKEN,
        settings.WHATSAPP_GRAPH_API_VERSION,
        settings.WHATSAPP_OTP_TEMPLATE_NAME,
    )):
        return None
    try:
        config = WhatsAppCloudConfig(
            phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
            access_token=settings.WHATSAPP_ACCESS_TOKEN,
            api_version=settings.WHATSAPP_GRAPH_API_VERSION,
        )
        template = WhatsAppOtpTemplateConfig(
            template_name=settings.WHATSAPP_OTP_TEMPLATE_NAME,
            language_code=settings.WHATSAPP_OTP_TEMPLATE_LOCALE,
        )
        return config, template
    except (ValueError, TypeError):
        return None


def _contact_service(db: Session):
    provider_config = _otp_provider_config()
    if provider_config is None:
        raise HTTPException(status_code=503, detail="WhatsApp OTP verification is not configured")
    try:
        config, otp_template = provider_config
        sender = MetaWhatsAppOtpSender(config, otp_template)
        cipher = WhatsAppContactCipher.from_settings()
        repository = WhatsAppContactRepository(db)
        return WhatsAppContactVerificationService(repository, cipher, sender)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=503, detail="WhatsApp OTP verification configuration is invalid") from exc


@router.get("")
def get_my_notification_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    consent = NotificationConsentLedgerRepository(db).get_consent(
        current_user.id, NotificationChannel.WHATSAPP
    )
    contact = db.execute(
        select(WhatsAppContact.id, WhatsAppContact.verified_at)
        .where(
            WhatsAppContact.recipient_user_id == current_user.id,
            WhatsAppContact.verification_status == "verified",
            WhatsAppContact.verified_at.is_not(None),
        )
        .order_by(WhatsAppContact.verified_at.desc())
        .limit(1)
    ).one_or_none()
    otp_available = _otp_provider_config() is not None
    return {
        "channel": "whatsapp",
        "consent_status": consent.value,
        "contact_verified": contact is not None,
        "contact_id": str(contact.id) if contact else None,
        "verified_at": contact.verified_at.isoformat() if contact and contact.verified_at else None,
        "otp_verification_available": otp_available,
        "delivery_enabled": settings.NOTIFICATION_DELIVERY_ENABLED,
    }


@router.put("/consent")
def update_my_whatsapp_consent(
    payload: ConsentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    status_value = "allowed" if payload.enabled else "revoked"
    evidence_ref = f"portal-action:{uuid4()}"
    try:
        NotificationConsentLedgerRepository(db).record_consent(
            recipient_user_id=current_user.id,
            channel=NotificationChannel.WHATSAPP,
            consent_status=status_value,
            source="authenticated_portal_explicit_action",
            evidence_ref=evidence_ref,
            recorded_by_id=current_user.id,
            effective_at=datetime.now(timezone.utc),
        )
    except Exception:
        db.rollback()
        raise
    return {"consent_status": "allowed" if payload.enabled else "denied"}


@router.post("/whatsapp/challenges", status_code=status.HTTP_201_CREATED)
def begin_my_whatsapp_contact_verification(
    payload: ContactChallengeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = _contact_service(db)
    try:
        challenge_id = service.begin(current_user.id, payload.phone_e164)
    except WhatsAppContactError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=429, detail="Verification rate limit reached") from exc
    return {
        "challenge_id": str(challenge_id),
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    }


@router.post("/whatsapp/challenges/verify")
def verify_my_whatsapp_contact(
    payload: ContactChallengeVerify,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = _contact_service(db)
    try:
        verified = service.verify(
            current_user.id, payload.challenge_id, payload.otp, current_user.id
        )
    except WhatsAppContactError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not verified:
        raise HTTPException(status_code=400, detail="Verification code is invalid, expired or locked")
    return {"contact_verified": True}


@router.delete("/whatsapp/contact", status_code=status.HTTP_204_NO_CONTENT)
def revoke_my_whatsapp_contact(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repository = WhatsAppContactRepository(db)
    contact = db.execute(
        select(WhatsAppContact.id)
        .where(
            WhatsAppContact.recipient_user_id == current_user.id,
            WhatsAppContact.verification_status == "verified",
        )
        .order_by(WhatsAppContact.verified_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if contact is None or not repository.revoke_contact(current_user.id, contact, current_user.id):
        raise HTTPException(status_code=404, detail="Verified WhatsApp contact not found")
    return None
