import hashlib
import hmac
import ipaddress

from datetime import datetime, timezone

from sqlalchemy import case, delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.models import LoginRateLimit


WINDOW = text("INTERVAL '15 minutes'")

IP_MAX_ATTEMPTS = 30
IDENTITY_MAX_ATTEMPTS = 5

IP_COOLDOWN = text("INTERVAL '15 minutes'")
IDENTITY_COOLDOWN = text("INTERVAL '5 minutes'")


def _normalize_ip(ip_address: str | None) -> str:
    if not ip_address:
        return "unknown"

    try:
        return str(ipaddress.ip_address(ip_address.strip()))
    except ValueError:
        return ip_address.strip().lower()


def _make_bucket_key(
    scope: str,
    ip_address: str | None,
    identity: str | None = None,
) -> str:
    normalized_ip = _normalize_ip(ip_address)

    if scope == "IP":
        message = f"IP|{normalized_ip}"
    else:
        normalized_identity = (identity or "").strip().casefold()
        message = (
            f"IP_IDENTITY|{normalized_ip}|{normalized_identity}"
        )

    return hmac.new(
        settings.RATE_LIMIT_HMAC_KEY.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _retry_after(blocked_until: datetime) -> int:
    remaining = (
        blocked_until - datetime.now(timezone.utc)
    ).total_seconds()

    return max(1, int(remaining) + 1)


def _get_bucket_block(
    db,
    scope: str,
    bucket_key: str,
):
    blocked_until = db.execute(
        select(LoginRateLimit.blocked_until).where(
            LoginRateLimit.bucket_key == bucket_key,
            LoginRateLimit.scope == scope,
            LoginRateLimit.blocked_until.is_not(None),
            LoginRateLimit.blocked_until > func.clock_timestamp(),
        )
    ).scalar_one_or_none()

    if blocked_until is None:
        return None

    return {
        "blocked": True,
        "scope": scope,
        "retry_after": _retry_after(blocked_until),
    }


def get_active_login_block(
    db,
    ip_address: str | None,
    identity: str,
):
    buckets = [
        (
            "IP",
            _make_bucket_key("IP", ip_address),
        ),
        (
            "IP_IDENTITY",
            _make_bucket_key(
                "IP_IDENTITY",
                ip_address,
                identity,
            ),
        ),
    ]

    for scope, bucket_key in buckets:
        block = _get_bucket_block(
            db,
            scope,
            bucket_key,
        )

        if block is not None:
            return block

    return {
        "blocked": False,
        "scope": None,
        "retry_after": 0,
    }


def _increment_bucket(
    db,
    scope: str,
    bucket_key: str,
    max_attempts: int,
    cooldown,
):
    table = LoginRateLimit.__table__
    now = func.clock_timestamp()

    window_expired = or_(
        table.c.window_started_at < now - WINDOW,
        (
            table.c.blocked_until.is_not(None)
            & (table.c.blocked_until <= now)
        ),
    )

    next_count = case(
        (window_expired, 1),
        else_=table.c.attempt_count + 1,
    )

    next_window = case(
        (window_expired, now),
        else_=table.c.window_started_at,
    )

    next_block = case(
        (next_count >= max_attempts, now + cooldown),
        (window_expired, None),
        else_=table.c.blocked_until,
    )

    statement = (
        insert(table)
        .values(
            bucket_key=bucket_key,
            scope=scope,
            attempt_count=1,
            window_started_at=now,
            blocked_until=None,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[table.c.bucket_key],
            set_={
                "attempt_count": next_count,
                "window_started_at": next_window,
                "blocked_until": next_block,
                "updated_at": now,
            },
            where=or_(
                table.c.blocked_until.is_(None),
                table.c.blocked_until <= now,
            ),
        )
        .returning(
            table.c.attempt_count,
            table.c.blocked_until,
        )
    )

    result = db.execute(statement).one_or_none()

    if result is None:
        block = _get_bucket_block(
            db,
            scope,
            bucket_key,
        )

        return block or {
            "blocked": True,
            "scope": scope,
            "retry_after": 1,
        }

    if result.blocked_until is not None:
        return {
            "blocked": True,
            "scope": scope,
            "retry_after": _retry_after(
                result.blocked_until
            ),
        }

    return {
        "blocked": False,
        "scope": scope,
        "retry_after": 0,
    }


def record_failed_login(
    db,
    ip_address: str | None,
    identity: str,
):
    ip_result = _increment_bucket(
        db=db,
        scope="IP",
        bucket_key=_make_bucket_key("IP", ip_address),
        max_attempts=IP_MAX_ATTEMPTS,
        cooldown=IP_COOLDOWN,
    )

    if ip_result["blocked"]:
        return ip_result

    identity_result = _increment_bucket(
        db=db,
        scope="IP_IDENTITY",
        bucket_key=_make_bucket_key(
            "IP_IDENTITY",
            ip_address,
            identity,
        ),
        max_attempts=IDENTITY_MAX_ATTEMPTS,
        cooldown=IDENTITY_COOLDOWN,
    )

    if identity_result["blocked"]:
        return identity_result

    return {
        "blocked": False,
        "scope": None,
        "retry_after": 0,
    }


def clear_identity_login_failures(
    db,
    ip_address: str | None,
    identity: str,
):
    bucket_key = _make_bucket_key(
        "IP_IDENTITY",
        ip_address,
        identity,
    )

    db.execute(
        delete(LoginRateLimit).where(
            LoginRateLimit.bucket_key == bucket_key,
            LoginRateLimit.scope == "IP_IDENTITY",
        )
    )
