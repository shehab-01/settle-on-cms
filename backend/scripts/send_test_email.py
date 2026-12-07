"""Send a test email with the current SMTP settings (run on the server).

  docker compose exec backend python scripts/send_test_email.py you@example.com

Prints the settings in use (never the password) and whether the send worked; on
failure the SMTP error is printed (e.g. 535 = wrong user / not an App Password).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from api.mailer import send_email, smtp_configured


async def main() -> None:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        raise SystemExit("usage: python scripts/send_test_email.py <recipient email>")
    to = sys.argv[1].strip()

    print(f"SMTP_HOST={config.SMTP_HOST} SMTP_PORT={config.SMTP_PORT} security={config.SMTP_SECURITY}")
    print(f"user={config.SMTP_USERNAME or '(none)'} password={'set' if config.SMTP_PASSWORD else '(none)'}")
    print(f"From: {config.SMTP_FROM_NAME} <{config.SMTP_FROM or '(none)'}>")
    print(f"Links in emails will start with FRONTEND_URL={config.FRONTEND_URL}", flush=True)
    if not smtp_configured():
        raise SystemExit("SMTP is not configured: set SMTP_USER and SMTP_PASSWORD in .env, then `docker compose up -d backend`.")

    ok = await send_email(
        to,
        f"[{config.MAIL_BRAND}] 테스트 메일",
        "인증관리 시스템의 메일 발송 설정이 정상입니다.",
        "<p>인증관리 시스템의 메일 발송 설정이 정상입니다.</p>",
    )
    sys.stderr.flush()
    print("SENT — check the inbox (and spam)." if ok else "FAILED — see the error above.", flush=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    asyncio.run(main())
