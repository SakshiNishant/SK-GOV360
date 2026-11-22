from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    ALGORITHM,
    create_access_token,
    decode_access_token,
)


def test_valid_access_token():
    token = create_access_token("test-user-001")
    payload = decode_access_token(token)

    assert payload["sub"] == "test-user-001"
    assert payload["type"] == "access"
    assert isinstance(UUID(payload["jti"]), UUID)
    assert isinstance(payload["iat"], int)
    assert isinstance(payload["exp"], int)
    assert payload["exp"] > payload["iat"]


def test_unique_jti_for_each_token():
    token_one = decode_access_token(
        create_access_token("test-user-001")
    )
    token_two = decode_access_token(
        create_access_token("test-user-001")
    )

    assert token_one["jti"] != token_two["jti"]


def test_expired_token_is_rejected():
    token = create_access_token(
        "test-user-001",
        expires_delta=timedelta(seconds=-1),
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_invalid_signature_is_rejected(monkeypatch):
    monkeypatch.setattr(
        settings,
        "JWT_SECRET_KEY",
        "test-only-jwt-secret-key-one-32-bytes",
    )

    token = create_access_token("test-user-001")

    monkeypatch.setattr(
        settings,
        "JWT_SECRET_KEY",
        "test-only-jwt-secret-key-two-32-bytes",
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


def test_wrong_token_type_is_rejected():
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "test-user-001",
        "jti": "test-jti-001",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "type": "refresh",
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


def test_missing_required_claim_is_rejected():
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "test-user-001",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


def test_non_string_jti_is_rejected():
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "test-user-001",
        "jti": 12345,
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=ALGORITHM,
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)
