"""End-to-end calc verification — the docs/calc-check.md anchor, automated.

Runs the SAME code path as the API (upload analyze->commit, recalc, summary)
against the demo tenant, then asserts every expected number:

    불법체류율  1명 COUNT(≤1)  → PASS · risk NORMAL (banded rules, no blanket 5%)
    중도탈락률  2/10 = 20%     → FAIL
    법령이수율  6/10 = 60%     → PASS (비필수 차수 완료 1건 제외 검증)
    등록금부담률 82%           → PASS (미납 제외 + 생활비지원 200,000 carve-out 검증)
    언어 NEW    2/3 = 66.67%   → PASS (분모 = 신입 유학생 수 3)
    언어 ENROLLED 1/10 = 10%   → FAIL (분모 = 재적 10)
    ⇒ mandatory PASS · core 2/4 → NOT CERTIFIED

Prereqs: migrations upgraded, seeds loaded, sample files regenerated
(scripts/make_sample_uploads.py). DESTRUCTIVE for the tenant's uploaded data
(runs reset_tenant_data first). Run inside the backend container:
  python scripts/make_sample_uploads.py && python scripts/verify_calc_check.py
Exit 0 = all assertions hold.
"""

from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.services.summary import certification_summary, recalc_all, reset_tenant_data
from api.services.upload import analyze, commit_records
from api.services.upload_schemas import resolve_spec
from models.foundation import Tenant

SLUG = os.environ.get("VERIFY_TENANT_SLUG", "gangseo")

# baseline the sample dataset is designed for
BASELINE = dict(
    school_type="4YEAR",
    certification_status="CERTIFIED",
    region="METRO",
    enrollment_count=10,
    new_student_count=3,
    eval_year=2026,
    domestic_avg_net_tuition=Decimal("4000000"),
)

# upload order matters: roster first, law-session before law-education
UPLOADS = [
    ("student-info", "sample_student_info.xlsx"),
    ("topik", "sample_topik.xlsx"),
    ("visa", "sample_visa.xlsx"),
    ("attendance", "sample_attendance.xlsx"),
    ("illegal-stay", "sample_illegal_stay.xlsx"),
    ("tuition", "sample_tuition.xlsx"),
    ("law-session", "sample_law_session.xlsx"),
    ("law-education", "sample_law_education.xlsx"),
    ("dropout", "sample_dropout.xlsx"),
]


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit("DATABASE_URL not set (run inside the backend container).")
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def _check(fails: list, name: str, actual, expected) -> None:
    ok = actual == expected
    print(f"  {'OK ' if ok else 'FAIL'} {name}: {actual!r}" + ("" if ok else f" (expected {expected!r})"))
    if not ok:
        fails.append(name)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    fails: list[str] = []
    try:
        async with Session() as session:
            tenant = (
                await session.execute(select(Tenant).where(Tenant.slug == SLUG))
            ).scalars().first()
            if tenant is None:
                raise SystemExit(f"tenant '{SLUG}' not found — seed the demo tenant first")

            print(f"[1/4] reset tenant data ({SLUG})")
            await reset_tenant_data(session, tenant_id=tenant.id)

            print("[2/4] set baseline")
            for k, v in BASELINE.items():
                setattr(tenant, k, v)
            await session.flush()

            print("[3/4] upload samples (analyze -> commit, same path as the API)")
            for slug, fname in UPLOADS:
                spec = resolve_spec(slug)
                path = fname if os.path.isabs(fname) else os.path.join("/app", fname)
                data = open(path, "rb").read()
                analysis = await analyze(spec, data, session, tenant.id)
                res = await commit_records(
                    spec, analysis, session, tenant.id, uploader="verify_calc_check"
                )
                print(f"    {slug}: {res['success']} ok / {res['error']} err")

            await recalc_all(session, tenant_id=tenant.id, eval_year=BASELINE["eval_year"])
            s = await certification_summary(
                session, tenant_id=tenant.id, eval_year=BASELINE["eval_year"]
            )
            await session.commit()

        print("[4/4] assert anchor expectations")
        ill = s["mandatory"]["illegal_stay"]
        _check(fails, "illegal.value", ill["value"], "1.00")
        _check(fails, "illegal.passed", ill["passed"], True)
        _check(fails, "illegal.risk_status", ill["risk_status"], "NORMAL")
        _check(fails, "mandatory.passed", s["mandatory"]["passed"], True)

        _check(fails, "dropout.value", s["core"]["dropout"]["value"], "20.00")
        _check(fails, "dropout.passed", s["core"]["dropout"]["passed"], False)

        _check(fails, "lawedu.value", s["core"]["law_education"]["value"], "60.00")
        _check(fails, "lawedu.passed", s["core"]["law_education"]["passed"], True)

        _check(fails, "tuition.value", s["core"]["tuition"]["value"], "82.00")
        _check(fails, "tuition.passed", s["core"]["tuition"]["passed"], True)

        lang = s["core"]["language"]
        _check(fails, "lang.new.value", lang["new"]["value"], "66.67")
        _check(fails, "lang.new.denominator", lang["new"]["denominator"], 3)
        _check(fails, "lang.new.passed", lang["new"]["passed"], True)
        _check(fails, "lang.enrolled.value", lang["enrolled"]["value"], "10.00")
        _check(fails, "lang.enrolled.denominator", lang["enrolled"]["denominator"], 10)
        _check(fails, "lang.enrolled.passed", lang["enrolled"]["passed"], False)
        _check(fails, "lang.passed", lang["passed"], False)

        _check(fails, "core.passed_count", s["core"]["passed_count"], 2)
        _check(fails, "certified", s["certified"], False)

        if fails:
            raise SystemExit(f"\n{len(fails)} assertion(s) FAILED: {', '.join(fails)}")
        print("\nAll anchor assertions hold. ✅")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
