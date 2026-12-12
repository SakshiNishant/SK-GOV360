"""OTP-verification and encryption boundary for WhatsApp destinations."""
import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import os
import base64
import binascii
from app.core.config import settings


class WhatsAppContactError(ValueError):
    pass


@dataclass(frozen=True)
class WhatsAppContactCipher:
    encryption_key: bytes
    fingerprint_key: bytes

    @classmethod
    def from_settings(cls):
        def decode(value):
            if not value or not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value):
                raise WhatsAppContactError("WhatsApp contact encryption is not configured")
            raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
            if len(raw) != 32 or len(set(raw)) < 16:
                raise WhatsAppContactError("WhatsApp contact encryption configuration is invalid")
            return raw
        try:
            return cls(decode(settings.NOTIFICATION_CONTACT_ENCRYPTION_KEY),
                       decode(settings.NOTIFICATION_CONTACT_FINGERPRINT_KEY))
        except (ValueError, TypeError, binascii.Error) as exc:
            raise WhatsAppContactError("WhatsApp contact encryption configuration is invalid") from exc

    def encrypt(self, recipient_user_id: UUID, e164: str) -> bytes:
        nonce = os.urandom(12)
        aad = f"SK-GOV360:whatsapp-contact:{recipient_user_id}:v1".encode()
        return b"\x01" + nonce + AESGCM(self.encryption_key).encrypt(nonce, e164.encode(), aad)

    def decrypt(self, recipient_user_id: UUID, payload: bytes) -> str:
        if len(payload) < 30 or payload[:1] != b"\x01":
            raise WhatsAppContactError("Stored contact is invalid")
        aad = f"SK-GOV360:whatsapp-contact:{recipient_user_id}:v1".encode()
        try:
            value = AESGCM(self.encryption_key).decrypt(payload[1:13], payload[13:], aad).decode()
        except Exception as exc:
            raise WhatsAppContactError("Stored contact could not be decrypted") from exc
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
            raise WhatsAppContactError("Stored contact is invalid")
        return value

    def fingerprint(self, e164: str) -> str:
        return hmac.new(self.fingerprint_key, b"destination-fingerprint:" + e164.encode(), hashlib.sha256).hexdigest()

    def otp_digest(self, recipient_user_id: UUID, otp: str) -> str:
        otp_key = hmac.new(self.fingerprint_key, b"whatsapp-otp-digest-v1", hashlib.sha256).digest()
        return hmac.new(otp_key, (str(recipient_user_id) + ":" + otp).encode(), hashlib.sha256).hexdigest()


class WhatsAppContactVerificationService:
    """Persists only encrypted destination and a hash of a short-lived OTP."""
    def __init__(self, repository, cipher: WhatsAppContactCipher, otp_sender, *, clock=None):
        self.repository, self.cipher, self.otp_sender = repository, cipher, otp_sender
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def begin(self, recipient_user_id: UUID, e164: str) -> UUID:
        if not isinstance(e164, str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", e164):
            raise WhatsAppContactError("A valid E.164 number is required")
        otp = f"{int.from_bytes(os.urandom(4), 'big') % 1000000:06d}"
        code_hash = self.cipher.otp_digest(recipient_user_id, otp)
        challenge_id = self.repository.create_challenge(
            recipient_user_id=recipient_user_id,
            encrypted_e164=self.cipher.encrypt(recipient_user_id, e164),
            number_fingerprint=self.cipher.fingerprint(e164),
            code_hash=code_hash,
            expires_at=self.clock() + timedelta(minutes=5),
        )
        # OTP is sent only through an injected, independently verified channel.
        try:
            self.otp_sender.send_verification_code(e164, otp)
        except Exception as exc:
            self.repository.cancel_challenge(challenge_id, recipient_user_id)
            raise WhatsAppContactError("Verification code could not be delivered") from exc
        return challenge_id

    def verify(self, recipient_user_id: UUID, challenge_id: UUID, otp: str, verified_by_id: UUID):
        if not isinstance(otp, str) or not re.fullmatch(r"[0-9]{6}", otp):
            raise WhatsAppContactError("Verification code is invalid")
        expected = self.cipher.otp_digest(recipient_user_id, otp)
        return self.repository.verify_challenge(
            recipient_user_id, challenge_id, expected, verified_by_id, self.clock()
        )


class VerifiedWhatsAppRecipientResolver:
    """Resolve only an OTP-verified, encrypted destination; never falls back to core.users.mobile."""
    def __init__(self, repository, cipher: WhatsAppContactCipher):
        self.repository, self.cipher = repository, cipher

    def resolve_e164(self, recipient_user_id: UUID) -> str | None:
        encrypted = self.repository.get_verified_encrypted(recipient_user_id)
        if encrypted is None:
            return None
        return self.cipher.decrypt(recipient_user_id, bytes(encrypted))
