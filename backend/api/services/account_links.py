"""Invite and password-reset links: issue, look up, email.

A link carries a random token; auth_tokens stores only its SHA-256. Issuing a new
token for a user + purpose replaces any older one, and consuming a token deletes
every token the user has (see routers/auth.py set_password).
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
from api.mailer import send_email
from api.security import hash_link_token, new_link_token
from models.foundation import AuthToken, Tenant, User

INVITE = "invite"
RESET = "reset"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ttl(purpose: str) -> timedelta:
    if purpose == INVITE:
        return timedelta(hours=config.INVITE_TTL_HOURS)
    return timedelta(minutes=config.RESET_TTL_MINUTES)


def link_url(purpose: str, raw_token: str) -> str:
    path = "/invite" if purpose == INVITE else "/reset-password"
    return f"{config.FRONTEND_URL}{path}?token={quote(raw_token)}"


async def issue_link_token(session: AsyncSession, user: User, purpose: str) -> str:
    """Create a fresh token (replacing older ones of the same purpose); return it raw."""
    await session.execute(
        delete(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose)
    )
    raw, token_hash = new_link_token()
    session.add(
        AuthToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=_utcnow() + _ttl(purpose),
        )
    )
    await session.flush()
    return raw


async def find_valid_link(
    session: AsyncSession, raw_token: str
) -> tuple[AuthToken, User] | None:
    """The token row + its user, if the token exists, is unexpired, and the user
    may still use it (invited or active — never inactive)."""
    if not raw_token:
        return None
    token = await session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_link_token(raw_token))
    )
    if token is None or token.expires_at <= _utcnow():
        return None
    user = await session.get(User, token.user_id)
    if user is None or user.status not in ("invited", "active"):
        return None
    return token, user


async def recent_reset_exists(session: AsyncSession, user: User) -> bool:
    cutoff = _utcnow() - timedelta(seconds=config.RESET_THROTTLE_SECONDS)
    found = await session.scalar(
        select(AuthToken.id).where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == RESET,
            AuthToken.created_at > cutoff,
        )
    )
    return found is not None


async def tenant_name_for(session: AsyncSession, user: User) -> str | None:
    if user.tenant_id is None:
        return None
    return await session.scalar(select(Tenant.name).where(Tenant.id == user.tenant_id))


# --- sending -----------------------------------------------------------------
class InviteOutcome(BaseModel):
    """What the admin UI needs after an invite: did the email go out, and if not,
    the link to hand over manually (only returned when the email failed)."""

    emailSent: bool
    inviteUrl: str | None = None


async def send_invite(
    session: AsyncSession,
    user: User,
    *,
    inviter_name: str | None,
) -> InviteOutcome:
    """Issue an invite token, COMMIT (the link must work before it is emailed),
    then email it. Call from a request handler that has finished its other writes.
    """
    raw = await issue_link_token(session, user, INVITE)
    tenant_name = await tenant_name_for(session, user)
    await session.commit()

    url = link_url(INVITE, raw)
    subject, text, body_html = render_invite(
        name=user.name, tenant_name=tenant_name, inviter_name=inviter_name, url=url
    )
    sent = await send_email(user.email, subject, text, body_html)
    return InviteOutcome(emailSent=sent, inviteUrl=None if sent else url)


async def send_reset_email(email: str, name: str | None, raw_token: str) -> None:
    """Background task for forgot-password (token already committed)."""
    subject, text, body_html = render_reset(name=name, url=link_url(RESET, raw_token))
    await send_email(email, subject, text, body_html)


# --- templates -----------------------------------------------------------------
@dataclass(frozen=True)
class _Mail:
    title: str
    greeting: str
    lines: list[str]
    button: str
    url: str
    footer: list[str]


def _duration_ko(td: timedelta) -> str:
    minutes = int(td.total_seconds() // 60)
    if minutes % (60 * 24) == 0:
        return f"{minutes // (60 * 24)}일"
    if minutes % 60 == 0:
        return f"{minutes // 60}시간"
    return f"{minutes}분"


def _render(m: _Mail) -> tuple[str, str]:
    text = "\n".join(
        [m.greeting, "", *m.lines, "", f"{m.button}: {m.url}", "", *m.footer]
    )
    esc = html.escape
    paragraphs = "".join(
        f'<p style="margin:0 0 10px;font-size:14px;line-height:1.6;color:#334155">{esc(l)}</p>'
        for l in m.lines
    )
    footer = "".join(
        f'<p style="margin:0 0 6px;font-size:12px;line-height:1.6;color:#94a3b8">{esc(l)}</p>'
        for l in m.footer
    )
    body_html = f"""<!DOCTYPE html>
<html lang="ko"><body style="margin:0;padding:24px;background:#f8fafc;font-family:'Apple SD Gothic Neo','Malgun Gothic',sans-serif">
<div style="max-width:520px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:32px">
  <div style="font-size:13px;font-weight:800;color:#3b5bdb;margin-bottom:18px">{esc(config.MAIL_BRAND)}</div>
  <h1 style="margin:0 0 16px;font-size:19px;color:#0f172a">{esc(m.title)}</h1>
  <p style="margin:0 0 10px;font-size:14px;line-height:1.6;color:#334155">{esc(m.greeting)}</p>
  {paragraphs}
  <p style="margin:24px 0">
    <a href="{esc(m.url, quote=True)}" style="display:inline-block;background:#3b5bdb;color:#fff;text-decoration:none;font-weight:700;font-size:14px;padding:12px 22px;border-radius:10px">{esc(m.button)}</a>
  </p>
  <p style="margin:0 0 18px;font-size:12px;line-height:1.6;color:#64748b;word-break:break-all">버튼이 동작하지 않으면 다음 주소를 브라우저에 붙여넣으세요:<br>{esc(m.url)}</p>
  <hr style="border:none;border-top:1px solid #e2e8f0;margin:18px 0">
  {footer}
</div></body></html>"""
    return text, body_html


def render_invite(
    *, name: str | None, tenant_name: str | None, inviter_name: str | None, url: str
) -> tuple[str, str, str]:
    org = f"{tenant_name} " if tenant_name else ""
    who = f"{inviter_name}님이 " if inviter_name else ""
    subject = f"[{config.MAIL_BRAND}] {org}교육국제화역량 인증관리 시스템 초대"
    text, body_html = _render(
        _Mail(
            title="인증관리 시스템에 초대되었습니다",
            greeting=f"안녕하세요{', ' + name + '님' if name else ''}.",
            lines=[
                f"{who}{org}교육국제화역량 인증관리 시스템에 회원님을 초대했습니다.",
                "아래 버튼을 눌러 비밀번호를 설정하면 바로 이용하실 수 있습니다.",
            ],
            button="비밀번호 설정하고 시작하기",
            url=url,
            footer=[
                f"이 링크는 {_duration_ko(_ttl(INVITE))} 동안 유효하며 한 번만 사용할 수 있습니다.",
                "초대받을 이유가 없다면 이 메일을 무시하셔도 됩니다.",
            ],
        )
    )
    return subject, text, body_html


def render_reset(*, name: str | None, url: str) -> tuple[str, str, str]:
    subject = f"[{config.MAIL_BRAND}] 비밀번호 재설정 안내"
    text, body_html = _render(
        _Mail(
            title="비밀번호 재설정",
            greeting=f"안녕하세요{', ' + name + '님' if name else ''}.",
            lines=[
                "비밀번호 재설정 요청을 받았습니다.",
                "아래 버튼을 눌러 새 비밀번호를 설정하세요.",
            ],
            button="새 비밀번호 설정",
            url=url,
            footer=[
                f"이 링크는 {_duration_ko(_ttl(RESET))} 동안 유효하며 한 번만 사용할 수 있습니다.",
                "요청하지 않으셨다면 이 메일을 무시하세요. 비밀번호는 변경되지 않습니다.",
            ],
        )
    )
    return subject, text, body_html
