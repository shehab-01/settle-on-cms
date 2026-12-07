"""Set a user's password from the server shell (bootstrap + recovery).

  # a university + its admin account in one go (creates whatever is missing):
  docker compose exec backend python scripts/set_password.py admin@univ.ac.kr \
      --university 한국대학교 --slug hanguk --name "홍길동"

  # the platform operator (super_admin, no university; opens /admin):
  docker compose exec backend python scripts/set_password.py you@example.com --superadmin

  # any existing account (e.g. a locked-out admin):
  docker compose exec backend python scripts/set_password.py kim@univ.ac.kr

Prompts for the password twice (not echoed). The account becomes 'active', any
lockout is cleared, and every existing session for it is signed out.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.security import hash_password, password_problem
from models.foundation import AuthToken, Tenant, User


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _read_password(allow_weak: bool) -> str:
    if not sys.stdin.isatty():
        # Piped: first line is the password (lets you script it without a TTY).
        pw = sys.stdin.readline().rstrip("\n")
    else:
        pw = getpass.getpass("New password: ")
        if getpass.getpass("Repeat password: ") != pw:
            raise SystemExit("Passwords do not match.")
    problem = password_problem(pw)
    if problem:
        if not (allow_weak and pw.strip()):
            raise SystemExit(problem + "  (override: --allow-weak-password)")
        print(f"WARNING: {problem} Accepted because of --allow-weak-password; "
              "change it after signing in (header menu > 비밀번호 변경).")
    return pw


async def _ensure_tenant(session, name: str, slug: str) -> Tenant:
    tenant = await session.scalar(select(Tenant).where(Tenant.slug == slug))
    if tenant is not None:
        if tenant.name != name:
            print(f"University '{slug}' exists; renaming '{tenant.name}' -> '{name}'.")
            tenant.name = name
        return tenant
    # Same defaults as the operator console's 대학 추가 form; refine them later in
    # 설정 > 대학 기준 설정 (school type, region, certification, enrollment...).
    tenant = Tenant(
        slug=slug,
        name=name,
        school_type="4YEAR",
        certification_status="CERTIFIED",
        region="METRO",
        enrollment_count=0,
    )
    session.add(tenant)
    await session.flush()
    print(f"Created university '{name}' (slug '{slug}', URL /{slug}/dashboard).")
    return tenant


async def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("email")
    role = ap.add_mutually_exclusive_group()
    role.add_argument(
        "--superadmin",
        action="store_true",
        help="platform operator (super_admin, no university); creates the user if missing",
    )
    role.add_argument(
        "--university",
        metavar="NAME",
        help="make the user this university's admin (대학 관리자); creates the "
        "university and/or the user if missing. Needs --slug.",
    )
    ap.add_argument("--slug", help="university URL id, e.g. hanguk -> /hanguk/dashboard")
    ap.add_argument("--name", help="person's display name")
    ap.add_argument(
        "--allow-weak-password",
        action="store_true",
        help="accept a password shorter than the 8-character minimum (not recommended)",
    )
    args = ap.parse_args()

    email = args.email.strip().lower()
    if "@" not in email:
        raise SystemExit("Not an email address.")
    if args.university:
        if not args.slug or not re.fullmatch(r"[a-z0-9-]{2,50}", args.slug):
            raise SystemExit("--university needs --slug: 2-50 of a-z, 0-9, '-' (e.g. hanguk).")

    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            user = await session.scalar(select(User).where(func.lower(User.email) == email))
            if user is None and not (args.superadmin or args.university):
                raise SystemExit(
                    f"No user with email {email}. Invite them from the app, or pass "
                    "--university/--slug or --superadmin to create the account."
                )

            password = _read_password(args.allow_weak_password)
            now = datetime.now(timezone.utc)

            tenant = None
            if args.university:
                tenant = await _ensure_tenant(session, args.university.strip(), args.slug)

            if user is None:
                user = User(email=email, name=args.name or email.split("@")[0])
                session.add(user)
                action = "created"
            else:
                action = "updated"

            if args.superadmin:
                user.role, user.tenant_id = "super_admin", None
            elif tenant is not None:
                if user.tenant_id not in (None, tenant.id) and action == "updated":
                    print("Note: user moved from another university to this one.")
                user.role, user.tenant_id = "admin", tenant.id

            if args.name:
                user.name = args.name
            user.password_hash = hash_password(password)
            user.password_changed_at = now
            user.status = "active"
            user.failed_login_count = 0
            user.locked_until = None
            await session.flush()
            await session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
            await session.commit()

            where = f", university={tenant.name} (/{tenant.slug}/dashboard)" if tenant else ""
            print(f"{email}: {action} (role={user.role}, status=active{where}).")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
