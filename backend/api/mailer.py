"""Outgoing email over SMTP (stdlib smtplib, run in a worker thread).

`send_email` never raises: it returns True when the message was handed to the
SMTP server, False otherwise (not configured, auth failure, network error...).
Callers decide what to do on False — e.g. show the admin a copyable invite link.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from starlette.concurrency import run_in_threadpool

import config

log = logging.getLogger("cms.mailer")


def smtp_configured() -> bool:
    """Host + sender + a login. (A login-free relay must say SMTP_SECURITY=none.)"""
    has_login = bool(config.SMTP_USERNAME) or config.SMTP_SECURITY == "none"
    return bool(config.SMTP_HOST and config.SMTP_FROM and has_login)


def _send_sync(msg: EmailMessage) -> None:
    ctx = ssl.create_default_context()
    timeout = config.SMTP_TIMEOUT_SECONDS
    if config.SMTP_SECURITY == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(
            config.SMTP_HOST, config.SMTP_PORT, timeout=timeout, context=ctx
        )
    else:
        server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=timeout)
    with server:
        if config.SMTP_SECURITY == "starttls":
            server.starttls(context=ctx)
        if config.SMTP_USERNAME:
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
        server.send_message(msg)


async def send_email(to: str, subject: str, text: str, html: str) -> bool:
    if not smtp_configured():
        # Dev / misconfigured prod: nothing is sent. Log the message (it contains
        # the link) so a developer can still complete the flow from the logs.
        log.warning(
            "SMTP not configured; email NOT sent.\nTo: %s\nSubject: %s\n\n%s",
            to,
            subject,
            text,
        )
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((config.SMTP_FROM_NAME, config.SMTP_FROM))
    msg["To"] = to
    msg["Message-ID"] = make_msgid(domain=config.SMTP_FROM.rsplit("@", 1)[-1])
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    try:
        await run_in_threadpool(_send_sync, msg)
    except Exception:
        log.exception("SMTP send to %s failed (host=%s port=%s)", to, config.SMTP_HOST, config.SMTP_PORT)
        return False
    return True
