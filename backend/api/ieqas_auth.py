"""IEQAS external-token verification (SettleOn -> CMS handoff).

Deliberately SEPARATE from api/security.py:
  - security.py handles the CMS's OWN Google/session tokens and is DELETED in
    Phase 2. This module must SURVIVE that teardown, so it shares no code with it.
  - This verifies a token minted by an EXTERNAL system (SettleOn) that we do NOT
    trust by default: separate secret, explicit aud/iss/typ checks, FAIL CLOSED.

The token is minted server-side by SettleOn and delivered to the browser as an
httpOnly cookie scoped to the shared parent domain (.settle-on.com). We never
receive SettleOn's own login JWT — only this short-lived, single-purpose token.

Expected claims (minted by SettleOn's mint route):
    typ:  "ieqas"                     # distinguishes from CMS access/refresh/state
    iss:  config.IEQAS_TOKEN_ISSUER   # e.g. "settleon-staging" / "settleon-prod"
    aud:  config.IEQAS_TOKEN_AUDIENCE # e.g. "cms"
    sub:  <SettleOn user id>          # stable per-user id, stored on our side
    email:<SettleOn user email>       # for the local users row (unique key)
    name: <display name>              # optional, nice-to-have
    role: <SettleOn role string>      # e.g. "admin_univ" / "admin_gov" — MAPPED, not trusted verbatim
    tkey: <SettleOn tenant slug>      # the shared tenant key -> resolves to our tenants.settleon_key
    iat/exp                           # short TTL

SECURITY NOTE (C-1 dependency): we trust `role` from this token. That is only
safe if SettleOn mints an honest role — i.e. SettleOn's own role-escalation hole
(PUT /auth/users/role) is closed before prod. On staging this is fine (we control
accounts). Do NOT rely on this in prod until that fix lands.
"""

from __future__ import annotations

import jwt

import config


class IeqasTokenError(Exception):
    """Raised on any verification failure. Callers translate to 401."""


def verify_ieqas_token(token: str) -> dict:
    """Verify a SettleOn-minted IEQAS token and return its claims.

    Fails closed: any missing secret, bad signature, wrong aud/iss/typ, or
    expiry raises IeqasTokenError. Never returns partially-trusted claims.
    """
    secret = config.IEQAS_TOKEN_SECRET
    if not secret:
        # No secret configured -> we cannot verify anything -> trust nothing.
        raise IeqasTokenError("IEQAS token secret not configured")

    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],           # hard-coded, matches JWT_ALGORITHM style
            audience=config.IEQAS_TOKEN_AUDIENCE,
            issuer=config.IEQAS_TOKEN_ISSUER,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        # ExpiredSignatureError, InvalidAudienceError, InvalidIssuerError,
        # InvalidSignatureError, MissingRequiredClaimError all land here.
        raise IeqasTokenError(f"invalid IEQAS token: {exc}") from exc

    if claims.get("typ") != "ieqas":
        raise IeqasTokenError("wrong token type")

    # Required identity fields for the JIT upsert. Reject early if absent so we
    # never create a malformed users row.
    if not claims.get("email"):
        raise IeqasTokenError("token missing email")
    if not claims.get("tkey"):
        raise IeqasTokenError("token missing tenant key (tkey)")
    if not claims.get("role"):
        raise IeqasTokenError("token missing role")

    return claims


# --- role mapping: SettleOn role -> CMS role ---------------------------------
# CMS users.role CHECK constraint allows exactly: super_admin | admin |
# international_office_member. The mapping OUTPUT must be one of those, or the
# INSERT fails the constraint.
#
# Deliberate policy:
#   admin_univ -> admin                          (university admin)
#   admin_gov  -> international_office_member     (gov/office staff)
#   everything else (super_admin, employer, recruiter, expert, student) -> DENIED.
#
# We do NOT map SettleOn super_admin -> CMS super_admin: a SettleOn platform
# operator should not get cross-tenant CMS access automatically via a token.
# Grant CMS operator access deliberately, not by token mapping.
SETTLEON_ROLE_TO_CMS_ROLE: dict[str, str] = {
    "admin_univ": "admin",
    "admin_gov": "international_office_member",
}


def map_role(settleon_role: str) -> str:
    """Map a SettleOn role to a CMS role, or raise if not permitted into the
    certification module."""
    cms_role = SETTLEON_ROLE_TO_CMS_ROLE.get(settleon_role)
    if cms_role is None:
        raise IeqasTokenError(
            f"SettleOn role '{settleon_role}' is not permitted in the certification module"
        )
    return cms_role
