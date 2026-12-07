"""Local auth primitives: password hashing, session tokens, one-time link tokens.

  - Passwords: argon2id (argon2-cffi defaults).
  - Session:   a signed JWT in a host-only httpOnly cookie. Stateless; revoked by
               bumping users.password_changed_at (any token issued before it is
               rejected) or by deactivating the user (checked on every request).
  - Links:     invite / password-reset tokens are random 256-bit strings; only
               their SHA-256 is stored (auth_tokens.token_hash).
"""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from starlette.responses import Response

import config

_hasher = PasswordHasher()
# Verified against when the email is unknown, so a miss costs the same time as a
# wrong password (no user enumeration by timing).
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


# --- passwords ---------------------------------------------------------------
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-ish time: always runs one argon2 verify, even with no hash."""
    try:
        if not password_hash:
            _hasher.verify(_DUMMY_HASH, password)
            return False
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def password_problem(password: str) -> str | None:
    """Return a user-facing (Korean) reason the password is unacceptable, or None."""
    if len(password) < config.PASSWORD_MIN_LENGTH:
        return f"비밀번호는 {config.PASSWORD_MIN_LENGTH}자 이상이어야 합니다."
    if len(password) > config.PASSWORD_MAX_LENGTH:
        return f"비밀번호는 {config.PASSWORD_MAX_LENGTH}자 이하여야 합니다."
    if not password.strip():
        return "공백만으로는 비밀번호를 만들 수 없습니다."
    return None


# --- session token -----------------------------------------------------------
SESSION_TTL_SECONDS = config.SESSION_TTL_HOURS * 3600


def create_session_token(user_id: uuid.UUID) -> str:
    now = int(time.time())
    payload = {
        "typ": "session",
        "sub": str(user_id),
        "iat": now,
        "exp": now + SESSION_TTL_SECONDS,
    }
    return jwt.encode(payload, config.SESSION_SECRET, algorithm=config.SESSION_ALGORITHM)


def decode_session_token(token: str) -> dict | None:
    """Claims if the token is authentic, unexpired and a session token; else None."""
    try:
        claims = jwt.decode(
            token,
            config.SESSION_SECRET,
            algorithms=[config.SESSION_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError:
        return None
    if claims.get("typ") != "session":
        return None
    return claims


def set_session_cookie(response: Response, user_id: uuid.UUID) -> None:
    response.set_cookie(
        key=config.SESSION_COOKIE_NAME,
        value=create_session_token(user_id),
        max_age=SESSION_TTL_SECONDS,
        path="/",
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite=config.COOKIE_SAMESITE,
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=config.SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite=config.COOKIE_SAMESITE,
    )


def clear_session_cookie_header() -> str:
    """The Set-Cookie value that deletes the session cookie (for HTTPException headers)."""
    r = Response()
    clear_session_cookie(r)
    return r.headers["set-cookie"]


# --- one-time link tokens ----------------------------------------------------
def new_link_token() -> tuple[str, str]:
    """(raw token for the email link, hash to store)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_link_token(raw)


def hash_link_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
