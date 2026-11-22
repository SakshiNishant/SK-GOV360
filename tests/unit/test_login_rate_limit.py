from datetime import datetime, timedelta, timezone

from app.services.login_rate_limit import (
    IP_MAX_ATTEMPTS,
    IDENTITY_MAX_ATTEMPTS,
    _make_bucket_key,
    _normalize_ip,
    _retry_after,
)


def test_ip_normalization():
    assert _normalize_ip(" 127.0.0.1 ") == "127.0.0.1"
    assert _normalize_ip("UNKNOWN") == "unknown"
    assert _normalize_ip(None) == "unknown"


def test_equivalent_ip_addresses_produce_same_bucket():
    key_one = _make_bucket_key("IP", "127.0.0.1")
    key_two = _make_bucket_key("IP", " 127.0.0.1 ")

    assert key_one == key_two


def test_identity_is_case_insensitive():
    key_one = _make_bucket_key(
        "IP_IDENTITY",
        "127.0.0.1",
        "AdminUser",
    )
    key_two = _make_bucket_key(
        "IP_IDENTITY",
        "127.0.0.1",
        "adminuser",
    )

    assert key_one == key_two


def test_different_ips_produce_different_buckets():
    key_one = _make_bucket_key("IP", "127.0.0.1")
    key_two = _make_bucket_key("IP", "127.0.0.2")

    assert key_one != key_two


def test_different_identities_produce_different_buckets():
    key_one = _make_bucket_key(
        "IP_IDENTITY",
        "127.0.0.1",
        "user-one",
    )
    key_two = _make_bucket_key(
        "IP_IDENTITY",
        "127.0.0.1",
        "user-two",
    )

    assert key_one != key_two


def test_bucket_key_is_sha256_hex_digest():
    key = _make_bucket_key(
        "IP_IDENTITY",
        "127.0.0.1",
        "test-user",
    )

    assert len(key) == 64
    assert all(c in "0123456789abcdef" for c in key)


def test_raw_identity_is_not_present_in_bucket_key():
    identity = "private-test-identity@example.invalid"

    key = _make_bucket_key(
        "IP_IDENTITY",
        "127.0.0.1",
        identity,
    )

    assert identity not in key


def test_retry_after_returns_positive_seconds():
    blocked_until = datetime.now(timezone.utc) + timedelta(
        seconds=30
    )

    result = _retry_after(blocked_until)

    assert 1 <= result <= 31


def test_rate_limit_thresholds():
    assert IP_MAX_ATTEMPTS == 30
    assert IDENTITY_MAX_ATTEMPTS == 5
