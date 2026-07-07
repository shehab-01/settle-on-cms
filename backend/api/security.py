"""JWT encode/decode + auth-cookie helpers (PyJWT).

Three token kinds, distinguished by the `typ` claim:
  - access  : short-lived session token (cookie ACCESS_COOKIE_NAME)
  - refresh : long-lived, carries a `jti` backed by a refresh_tokens row (rotation)
  - state   : short-lived OAuth CSRF state, round-tripped through Google

decode_token raises jwt exceptions (ExpiredSignatureError, InvalidTokenError) on
bad/expired tokens — callers translate to 401/403.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt

import config


def _now() -> datetime:
    return datetime.now(timezone.utc)


def encode_access(*, user_id: str, role: str, tenant_id: str | None) -> str:
    payload = {
        "typ": "access",
        "sub": user_id,
        "role": role,
        "tid": tenant_id,
        "iat": _now(),
        "exp": _now() + timedelta(minutes=config.ACCESS_TTL_MINUTES),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def encode_refresh(*, user_id: str, jti: str) -> str:
    payload = {
        "typ": "refresh",
        "sub": user_id,
        "jti": jti,
        "iat": _now(),
        "exp": _now() + timedelta(days=config.REFRESH_TTL_DAYS),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def encode_state(*, nonce: str, next_path: str | None = None) -> str:
    payload = {
        "typ": "state",
        "nonce": nonce,
        "next": next_path,
        "iat": _now(),
        "exp": _now() + timedelta(minutes=config.STATE_TTL_MINUTES),
    }
    return jwt.encode(payload, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode + verify signature/exp. Raises on invalid/expired."""
    return jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])


# --- cookie helpers ---------------------------------------------------------
def _set_cookie(response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        key=name,
        value=value,
        max_age=max_age,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite=config.COOKIE_SAMESITE,
        domain=config.COOKIE_DOMAIN,
        path="/",
    )


def set_auth_cookies(response, *, access: str, refresh: str) -> None:
    _set_cookie(response, config.ACCESS_COOKIE_NAME, access, config.ACCESS_TTL_MINUTES * 60)
    _set_cookie(
        response, config.REFRESH_COOKIE_NAME, refresh, config.REFRESH_TTL_DAYS * 24 * 3600
    )


def clear_auth_cookies(response) -> None:
    for name in (config.ACCESS_COOKIE_NAME, config.REFRESH_COOKIE_NAME):
        response.delete_cookie(
            key=name,
            httponly=True,
            secure=config.COOKIE_SECURE,
            samesite=config.COOKIE_SAMESITE,
            domain=config.COOKIE_DOMAIN,
            path="/",
        )
