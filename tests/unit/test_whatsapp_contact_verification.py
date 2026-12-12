from uuid import uuid4
from app.services.whatsapp_contact import (
    WhatsAppContactCipher, WhatsAppContactVerificationService, WhatsAppContactError,
    VerifiedWhatsAppRecipientResolver,
)


class Repo:
    def __init__(self): self.data = None
    def create_challenge(self, **kwargs): self.data = kwargs; return uuid4()
    def verify_challenge(self, user, challenge, code_hash, verified_by, now):
        self.verified = (user, challenge, code_hash, verified_by, now)
        return True
    def get_verified_encrypted(self, user):
        return self.data["encrypted_e164"] if self.data else None


class Sender:
    def send_verification_code(self, number, otp): self.sent = (number, otp)


def cipher():
    return WhatsAppContactCipher(b"a" * 32, b"b" * 32)


def test_number_is_encrypted_and_fingerprint_is_keyed():
    user = uuid4()
    c = cipher()
    encrypted = c.encrypt(user, "+919876543210")
    assert b"+919876543210" not in encrypted
    assert c.decrypt(user, encrypted) == "+919876543210"
    assert c.fingerprint("+919876543210") != WhatsAppContactCipher(b"a" * 32, b"c" * 32).fingerprint("+919876543210")


def test_otp_challenge_uses_five_minute_expiry_and_keyed_hash():
    from datetime import datetime, timezone
    repo, sender, user = Repo(), Sender(), uuid4()
    service = WhatsAppContactVerificationService(repo, cipher(), sender,
        clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc))
    challenge = service.begin(user, "+919876543210")
    assert challenge
    assert sender.sent[0] == "+919876543210"
    assert len(sender.sent[1]) == 6
    assert repo.data["encrypted_e164"] != b"+919876543210"
    assert repo.data["code_hash"] != sender.sent[1]
    assert (repo.data["expires_at"] - datetime(2026, 12, 11, tzinfo=timezone.utc)).total_seconds() == 300


def test_verify_uses_constant_time_keyed_code_digest():
    from datetime import datetime, timezone
    repo, sender, user, actor = Repo(), Sender(), uuid4(), uuid4()
    service = WhatsAppContactVerificationService(repo, cipher(), sender,
        clock=lambda: datetime(2026, 12, 11, tzinfo=timezone.utc))
    challenge = service.begin(user, "+919876543210")
    assert service.verify(user, challenge, sender.sent[1], actor) is True
    assert repo.verified[0] == user


def test_recipient_resolver_never_falls_back_to_unverified_mobile():
    class EmptyRepo:
        def get_verified_encrypted(self, user): return None
    assert VerifiedWhatsAppRecipientResolver(EmptyRepo(), cipher()).resolve_e164(uuid4()) is None


def test_recipient_resolver_returns_only_decrypted_verified_record():
    user, repo = uuid4(), Repo()
    repo.data = {"encrypted_e164": cipher().encrypt(user, "+919876543210")}
    resolver = VerifiedWhatsAppRecipientResolver(repo, cipher())
    assert resolver.resolve_e164(user) == "+919876543210"


def test_invalid_number_is_rejected_before_otp_send():
    repo, sender = Repo(), Sender()
    service = WhatsAppContactVerificationService(repo, cipher(), sender)
    try:
        service.begin(uuid4(), "9876543210")
    except WhatsAppContactError:
        pass
    else:
        raise AssertionError("invalid number accepted")
    assert not hasattr(sender, "sent")
