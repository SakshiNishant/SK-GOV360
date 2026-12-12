import base64
import binascii
import json
import os
import re
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings


class GrievanceCryptoError(Exception):
    pass


@dataclass(frozen=True)
class GrievanceCipher:
    """Versioned AES-256-GCM envelope for grievance PII and free text."""

    key: bytes = field(repr=False, compare=False)
    VERSION = b"\x01"

    @classmethod
    def from_settings(cls) -> "GrievanceCipher":
        encoded_key = settings.GRIEVANCE_ENCRYPTION_KEY
        if not encoded_key:
            raise GrievanceCryptoError("Grievance encryption is not configured")
        try:
            if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", encoded_key):
                raise ValueError("invalid base64url encoding")
            unpadded = encoded_key.rstrip("=")
            padding = "=" * (-len(unpadded) % 4)
            key = base64.b64decode(unpadded + padding, altchars=b"-_", validate=True)
            canonical = base64.urlsafe_b64encode(key).decode("ascii").rstrip("=")
            if canonical != unpadded:
                raise ValueError("non-canonical base64url encoding")
        except (ValueError, TypeError, binascii.Error) as exc:
            raise GrievanceCryptoError("Grievance encryption configuration is invalid") from exc
        # Reject common placeholders and degenerate encodings as well as wrong lengths.
        # This is only a sanity check; callers must still supply a CSPRNG-generated key.
        if len(key) != 32 or len(set(key)) < 16:
            raise GrievanceCryptoError("Grievance encryption configuration is invalid")
        return cls(key)

    def encrypt_json(self, value: dict, purpose: str) -> bytes:
        try:
            plaintext = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise GrievanceCryptoError("Grievance content could not be encrypted") from exc
        nonce = os.urandom(12)
        aad = f"SK-GOV360:grievance:{purpose}:v1".encode("ascii")
        return self.VERSION + nonce + AESGCM(self.key).encrypt(nonce, plaintext, aad)

    def decrypt_json(self, payload: bytes, purpose: str) -> dict:
        if not isinstance(payload, (bytes, bytearray, memoryview)):
            raise GrievanceCryptoError("Stored grievance data has an invalid format")
        payload = bytes(payload)
        if len(payload) < 30 or payload[:1] != self.VERSION:
            raise GrievanceCryptoError("Stored grievance data uses an unsupported encryption format")
        nonce = payload[1:13]
        aad = f"SK-GOV360:grievance:{purpose}:v1".encode("ascii")
        try:
            plaintext = AESGCM(self.key).decrypt(nonce, payload[13:], aad)
            value = json.loads(plaintext.decode("utf-8"))
        except (InvalidTag, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, OverflowError) as exc:
            raise GrievanceCryptoError("Stored grievance data could not be decrypted") from exc
        if not isinstance(value, dict):
            raise GrievanceCryptoError("Stored grievance data has an invalid format")
        return value
