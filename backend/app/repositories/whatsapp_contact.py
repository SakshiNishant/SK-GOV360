"""Transactional OTP challenge and verified WhatsApp destination repository."""
from datetime import datetime, timezone, timedelta
from uuid import UUID
from sqlalchemy import select, update, func
from app.models.notification_delivery import WhatsAppContact, WhatsAppVerificationChallenge
from app.services.audit import create_audit_log


class WhatsAppContactRepository:
    def __init__(self, db):
        self.db = db

    def create_challenge(self, *, recipient_user_id, encrypted_e164, number_fingerprint, code_hash, expires_at):
        recent = self.db.scalar(select(func.count()).select_from(WhatsAppVerificationChallenge).where(
            WhatsAppVerificationChallenge.recipient_user_id == recipient_user_id,
            WhatsAppVerificationChallenge.created_at >= datetime.now(timezone.utc) - timedelta(hours=1),
        ))
        if recent >= 5:
            raise ValueError("WhatsApp contact verification rate limit exceeded")
        self.db.execute(update(WhatsAppVerificationChallenge).where(
            WhatsAppVerificationChallenge.recipient_user_id == recipient_user_id,
            WhatsAppVerificationChallenge.status == "pending",
        ).values(status="cancelled"))
        row = WhatsAppVerificationChallenge(
            recipient_user_id=recipient_user_id, encrypted_e164=encrypted_e164,
            number_fingerprint=number_fingerprint, code_hash=code_hash, expires_at=expires_at,
        )
        self.db.add(row)
        self.db.flush()
        create_audit_log(
            self.db, recipient_user_id, "WHATSAPP_CONTACT_VERIFICATION_STARTED", "NOTIFICATIONS",
            record_id=str(row.id), description="WhatsApp destination verification started",
            event_category="NOTIFICATION", target_type="WHATSAPP_VERIFICATION_CHALLENGE",
            target_id=str(row.id), event_metadata={"channel": "whatsapp", "expires_in_seconds": 300},
        )
        self.db.commit()
        return row.id

    def cancel_challenge(self, challenge_id: UUID, recipient_user_id: UUID):
        self.db.execute(update(WhatsAppVerificationChallenge).where(
            WhatsAppVerificationChallenge.id == challenge_id,
            WhatsAppVerificationChallenge.recipient_user_id == recipient_user_id,
            WhatsAppVerificationChallenge.status == "pending",
        ).values(status="cancelled"))
        self.db.commit()

    def verify_challenge(self, recipient_user_id: UUID, challenge_id: UUID, code_hash: str,
                         verified_by_id: UUID, now: datetime) -> bool:
        row = self.db.execute(select(WhatsAppVerificationChallenge).where(
            WhatsAppVerificationChallenge.id == challenge_id,
            WhatsAppVerificationChallenge.recipient_user_id == recipient_user_id,
        ).with_for_update()).scalar_one_or_none()
        if row is None or row.status != "pending":
            self.db.rollback()
            return False
        if row.expires_at <= now:
            row.status = "expired"
            self.db.commit()
            return False
        if row.attempts >= 5:
            row.status = "locked"
            self.db.commit()
            return False
        import hmac
        if not hmac.compare_digest(row.code_hash, code_hash):
            row.attempts += 1
            if row.attempts >= 5:
                row.status = "locked"
            self.db.commit()
            return False
        row.status = "verified"
        self.db.execute(update(WhatsAppContact).where(
            WhatsAppContact.recipient_user_id == recipient_user_id,
            WhatsAppContact.verification_status == "verified",
            WhatsAppContact.number_fingerprint != row.number_fingerprint,
        ).values(verification_status="revoked"))
        contact = self.db.execute(select(WhatsAppContact).where(
            WhatsAppContact.number_fingerprint == row.number_fingerprint
        ).with_for_update()).scalar_one_or_none()
        if contact is not None and contact.recipient_user_id != recipient_user_id:
            self.db.rollback()
            return False
        if contact is None:
            contact = WhatsAppContact(
                recipient_user_id=recipient_user_id, encrypted_e164=row.encrypted_e164,
                number_fingerprint=row.number_fingerprint, verification_status="verified",
                verified_at=now, verified_by_id=verified_by_id,
            )
            self.db.add(contact)
        else:
            contact.encrypted_e164 = row.encrypted_e164
            contact.verification_status = "verified"
            contact.verified_at = now
            contact.verified_by_id = verified_by_id
            contact.updated_at = now
        self.db.flush()
        create_audit_log(
            self.db, verified_by_id, "WHATSAPP_CONTACT_VERIFIED", "NOTIFICATIONS",
            record_id=str(contact.id), description="WhatsApp destination OTP verified",
            event_category="NOTIFICATION", target_type="WHATSAPP_CONTACT",
            target_id=str(contact.id), event_metadata={"channel": "whatsapp", "method": "otp"},
        )
        self.db.commit()
        return True

    def get_verified_encrypted(self, recipient_user_id: UUID):
        return self.db.execute(select(WhatsAppContact.encrypted_e164).where(
            WhatsAppContact.recipient_user_id == recipient_user_id,
            WhatsAppContact.verification_status == "verified",
            WhatsAppContact.verified_at.is_not(None),
        ).order_by(WhatsAppContact.verified_at.desc()).limit(1)).scalar_one_or_none()


    def revoke_contact(self, recipient_user_id: UUID, contact_id: UUID, actor_id: UUID) -> bool:
        contact = self.db.execute(select(WhatsAppContact).where(
            WhatsAppContact.id == contact_id,
            WhatsAppContact.recipient_user_id == recipient_user_id,
            WhatsAppContact.verification_status == "verified",
        ).with_for_update()).scalar_one_or_none()
        if contact is None:
            self.db.rollback()
            return False
        contact.verification_status = "revoked"
        contact.updated_at = datetime.now(timezone.utc)
        create_audit_log(
            self.db, actor_id, "WHATSAPP_CONTACT_REVOKED", "NOTIFICATIONS",
            record_id=str(contact.id), description="WhatsApp destination verification revoked",
            event_category="NOTIFICATION", target_type="WHATSAPP_CONTACT",
            target_id=str(contact.id), event_metadata={"channel": "whatsapp"},
        )
        self.db.commit()
        return True
