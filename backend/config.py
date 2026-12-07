"""App configuration — plain os.getenv (matches database.py; no settings lib).

Auth is local: email + password, with an httpOnly session cookie issued by this
backend. The cookie is HOST-ONLY (no Domain attribute) — it is never shared with a
parent domain or another app. Invites and password resets are sent by email over
SMTP (Gmail with an App Password works out of the box).

Dev: frontend (localhost:2020) and backend (localhost:3030) share host `localhost`,
so a SameSite=Lax cookie set by the backend is visible to both.
Prod: everything is same-origin behind Caddy (/api/* -> backend), COOKIE_SECURE=true.
"""

from __future__ import annotations

import os
import secrets
from email.utils import parseaddr

from dotenv import load_dotenv

# Load backend/.env regardless of import order (database.py also calls this;
# load_dotenv is idempotent and does NOT override vars already in the OS env,
# so docker-compose `environment:` values still win).
load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


# --- Public URL --------------------------------------------------------------
# The browser-facing origin (scheme + host, no trailing slash), e.g.
# https://cms.example.com. Used for CORS and to build invite / reset links.
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:2020").rstrip("/")

# --- Session -----------------------------------------------------------------
# Signs the session cookie. If unset, a random per-process secret is used: safe
# (never a guessable default) but every restart logs everyone out. main.py warns.
SESSION_SECRET = os.getenv("SESSION_SECRET", "")
SESSION_SECRET_IS_EPHEMERAL = not SESSION_SECRET
if SESSION_SECRET_IS_EPHEMERAL:
    SESSION_SECRET = secrets.token_urlsafe(48)
SESSION_ALGORITHM = "HS256"
SESSION_TTL_HOURS = _int("SESSION_TTL_HOURS", 12)  # sliding: renewed past half-life
SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "cms_session")

COOKIE_SECURE = _bool("COOKIE_SECURE", False)          # True over https in prod
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax")  # lax | strict | none

# --- Password / login policy -------------------------------------------------
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
LOGIN_MAX_FAILURES = _int("LOGIN_MAX_FAILURES", 10)       # consecutive, per account
LOGIN_LOCKOUT_MINUTES = _int("LOGIN_LOCKOUT_MINUTES", 15)

# --- One-time email links ----------------------------------------------------
INVITE_TTL_HOURS = _int("INVITE_TTL_HOURS", 168)   # 7 days
RESET_TTL_MINUTES = _int("RESET_TTL_MINUTES", 60)
RESET_THROTTLE_SECONDS = 60  # min gap between reset emails to the same account

# --- SMTP (outgoing mail) ----------------------------------------------------
# Gmail / Google Workspace: SMTP_HOST=smtp.gmail.com, SMTP_PORT=587,
# SMTP_USER=<the account's address>, SMTP_PASSWORD=<16-char App Password>,
# MAIL_FROM="Display Name <address>" (optional; defaults to SMTP_USER).
# Both naming styles are accepted: SMTP_USER or SMTP_USERNAME, MAIL_FROM or SMTP_FROM.
# No user/from address -> emails are not sent; links are logged / shown to the admin.
def _first_env(*names: str) -> str:
    for n in names:
        v = os.getenv(n, "").strip()
        if v:
            return v
    return ""


SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = _int("SMTP_PORT", 587)
# starttls | ssl | none. Unset -> ssl on port 465 (implicit TLS), else starttls.
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "").strip().lower() or (
    "ssl" if SMTP_PORT == 465 else "starttls"
)
SMTP_USERNAME = _first_env("SMTP_USERNAME", "SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
if SMTP_HOST.endswith("gmail.com"):
    # Google shows App Passwords as "abcd efgh ijkl mnop"; the spaces aren't part of it.
    SMTP_PASSWORD = SMTP_PASSWORD.replace(" ", "")

# MAIL_FROM may be a bare address or "Display Name <address>".
_from_name, _from_addr = parseaddr(_first_env("SMTP_FROM", "MAIL_FROM"))
SMTP_FROM = _from_addr or SMTP_USERNAME
SMTP_FROM_NAME = (
    os.getenv("SMTP_FROM_NAME", "").strip() or _from_name or "SettleOn 인증관리"
)
SMTP_TIMEOUT_SECONDS = 20

# Product name used in email subjects/bodies.
MAIL_BRAND = os.getenv("MAIL_BRAND", "SettleOn")
