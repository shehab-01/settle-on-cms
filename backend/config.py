"""App configuration — plain os.getenv (matches database.py; no settings lib).

Auth/OAuth + cookie settings live here so the whole flow is env-driven. In dev the
frontend (localhost:2020) and backend (localhost:3030) share host `localhost`, so a
SameSite=Lax cookie set by the backend is visible to both — no Secure/Domain needed.
In production keep them same-site (app./api. subdomains) and set COOKIE_DOMAIN=.yourdomain
so the cookie is shared; then COOKIE_SECURE=true over https.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

# Load backend/.env regardless of import order (database.py also calls this;
# load_dotenv is idempotent and does NOT override vars already in the OS env,
# so docker-compose `environment:` values still win).
load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# --- Google OAuth (backend-driven) ------------------------------------------
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI", "http://localhost:3030/auth/google/callback"
)
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = "openid email profile"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

# --- Frontend + session signing ---------------------------------------------
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:2020").rstrip("/")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-insecure-change-me")
JWT_ALGORITHM = "HS256"

# --- Token lifetimes --------------------------------------------------------
ACCESS_TTL_MINUTES = int(os.getenv("ACCESS_TTL_MINUTES", "15"))
REFRESH_TTL_DAYS = int(os.getenv("REFRESH_TTL_DAYS", "14"))
STATE_TTL_MINUTES = int(os.getenv("STATE_TTL_MINUTES", "5"))

# --- Cookies ----------------------------------------------------------------
ACCESS_COOKIE_NAME = os.getenv("ACCESS_COOKIE_NAME", "access_token")
REFRESH_COOKIE_NAME = os.getenv("REFRESH_COOKIE_NAME", "refresh_token")
COOKIE_SECURE = _bool("COOKIE_SECURE", False)          # True over https in prod
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax")  # lax | strict | none
COOKIE_DOMAIN = os.getenv("COOKIE_DOMAIN") or None     # e.g. .settleon.io in prod

# --- IEQAS / SettleOn external token ---
IEQAS_TOKEN_SECRET = os.getenv("IEQAS_TOKEN_SECRET", "")
IEQAS_TOKEN_ISSUER = os.getenv("IEQAS_TOKEN_ISSUER", "settleon")
IEQAS_TOKEN_AUDIENCE = os.getenv("IEQAS_TOKEN_AUDIENCE", "cms")
IEQAS_COOKIE_NAME = os.getenv("IEQAS_COOKIE_NAME", "ieqas_token")
