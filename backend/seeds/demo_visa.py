"""Demo visa seed — Gangseo.

Adds ~20 enrolled students and gives EVERY Gangseo student a visa_record, spread
across expiry buckets so the risk roster's amber half and the visa-expiry screens
have realistic rows:

  * the 5 confirmed overstayers -> visa already expired (past date)
  * ~6 students  -> expiry within 30 days   (red)
  * ~6 students  -> expiry 31-60 days        (orange; amber in the risk roster)
  * ~4 students  -> expiry 61-90 days        (amber)
  * remainder    -> expiry ~2027             (far, not near-expiry)

Expiry dates are computed relative to date.today(), so d-day buckets hold
whenever you run it. Idempotent.

Prereq: seeds/demo_gangseo.py (tenant + overstay students) must have run.
Run inside the backend container:
  docker compose -f docker-compose.yml -f docker-compose.local.yml \
      exec backend python seeds/demo_visa.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.config import DEFAULT_EVAL_YEAR  # noqa: E402
from models.domain import Student, VisaChangeRequest, VisaRecord
from models.foundation import Tenant

TENANT_SLUG = "gangseo"
OVERSTAYER_NOS = ["20221045", "20219050", "20223012", "20218077", "20225104"]

_NATIONS = ["베트남", "중국", "우즈베키스탄", "몽골", "네팔", "일본"]
_DEPTS = ["경영학과", "컴퓨터공학과", "전자공학과", "호텔경영학과", "디자인학과", "기계공학과"]
_NAMES = [
    "Tran M.", "Zhang W.", "Li Y.", "Sato K.", "Nguyen V.", "Wang F.", "Chen H.",
    "Batbayar E.", "Gurung R.", "Kim(중국적) M.", "Do T.", "Liu J.", "Oyun B.",
    "Sharma P.", "Yamada T.", "Hoang N.", "Xu L.", "Enkh A.", "Thapa S.", "Zhao Q.",
]


def _extra_students() -> list[dict]:
    students = []
    for i, name in enumerate(_NAMES):
        students.append(
            dict(
                student_no=f"2024{7000 + i:04d}",
                name=name,
                nationality=_NATIONS[i % len(_NATIONS)],
                department=_DEPTS[i % len(_DEPTS)],
                degree_program="UNDERGRAD",
                visa_type="D-2",
            )
        )
    return students


def _expiry_for_index(i: int, today: date) -> date:
    # buckets by position within the extra-student list
    if i < 6:
        return today + timedelta(days=8 + i * 3)        # ~8..23 days  (red)
    if i < 12:
        return today + timedelta(days=34 + (i - 6) * 4)  # ~34..54 days (orange)
    if i < 16:
        return today + timedelta(days=66 + (i - 12) * 5)  # ~66..81 days (amber)
    return date(2027, 6, 1) + timedelta(days=(i - 16) * 20)  # far future


def _async_psycopg_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise SystemExit(
            "DATABASE_URL is not set. Run inside the backend container:\n"
            "  docker compose -f docker-compose.yml -f docker-compose.local.yml "
            "exec backend python seeds/demo_visa.py"
        )
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


async def _upsert_student(session, tenant_id, s: dict) -> None:
    st = pg_insert(Student).values(tenant_id=tenant_id, eval_year=DEFAULT_EVAL_YEAR, academic_status="ENROLLED", **s)
    st = st.on_conflict_do_update(
        constraint="uq_students_tenant_no",
        set_={
            "name": st.excluded.name,
            "nationality": st.excluded.nationality,
            "department": st.excluded.department,
            "degree_program": st.excluded.degree_program,
            "visa_type": st.excluded.visa_type,
        },
    )
    await session.execute(st)


async def _upsert_visa(session, tenant_id, student_no: str, expiry: date) -> None:
    issue = expiry.replace(year=expiry.year - 2)
    vr = pg_insert(VisaRecord).values(
        tenant_id=tenant_id,
        student_no=student_no,
        visa_type="D-2",
        issue_date=issue,
        expiry_date=expiry,
    )
    vr = vr.on_conflict_do_update(
        constraint="uq_visa_tenant_student",
        set_={
            "visa_type": vr.excluded.visa_type,
            "issue_date": vr.excluded.issue_date,
            "expiry_date": vr.excluded.expiry_date,
        },
    )
    await session.execute(vr)


async def seed(session) -> tuple[int, int]:
    tenant_id = await session.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Tenant 'gangseo' not found. Run seeds/demo_gangseo.py first.")

    today = date.today()
    extras = _extra_students()

    # 1) extra enrolled students
    for s in extras:
        await _upsert_student(session, tenant_id, s)

    # 2) visa for overstayers -> already expired (past)
    for n in OVERSTAYER_NOS:
        await _upsert_visa(session, tenant_id, n, today - timedelta(days=18))

    # 3) visa for extras across buckets
    for i, s in enumerate(extras):
        await _upsert_visa(session, tenant_id, s["student_no"], _expiry_for_index(i, today))

    # 4) 연장·예약 workflow on a few near-expiry students
    #    (student index → extension status / appointment offset-days)
    ORG = "서울출입국·외국인청"
    workflow = [
        (0, "REVIEWING", -10, 5),    # red bucket: applied, reviewing, appointment booked
        (1, "APPLIED", -3, 12),
        (2, None, None, None),       # red bucket, 미신청 → 예약 필요 row
        (6, "APPLIED", -7, None),    # orange bucket
        (7, "REVIEWING", -20, 18),
        (12, "APPROVED", -45, None),  # amber bucket: already approved
    ]
    for idx, status, apply_off, appt_off in workflow:
        await session.execute(
            update(VisaRecord)
            .where(
                VisaRecord.tenant_id == tenant_id,
                VisaRecord.student_no == extras[idx]["student_no"],
            )
            .values(
                extension_applied=status is not None,
                extension_status=status,
                extension_apply_date=(
                    today + timedelta(days=apply_off) if apply_off is not None else None
                ),
                appointment_at=(
                    today + timedelta(days=appt_off) if appt_off is not None else None
                ),
                appointment_reason="체류기간 연장" if appt_off is not None else None,
                appointment_org=ORG if appt_off is not None else None,
            )
        )

    # 5) 비자 변경 예정 (replace-all so re-runs stay clean)
    await session.execute(
        delete(VisaChangeRequest).where(VisaChangeRequest.tenant_id == tenant_id)
    )
    changes = [
        (extras[16]["student_no"], "D-2", "D-10", 40, "PREPARING"),
        (extras[17]["student_no"], "D-2", "D-10", 55, "SUBMITTED"),
        (extras[18]["student_no"], "D-2", "D-10", 70, "PREPARING"),
        (extras[19]["student_no"], "D-10", "E-7", 25, "SUBMITTED"),
        (extras[13]["student_no"], "D-10", "F-2", 90, "PREPARING"),
        (extras[14]["student_no"], "E-7", "F-2", 120, "APPROVED"),
    ]
    for sno, frm, to, off, status in changes:
        session.add(
            VisaChangeRequest(
                tenant_id=tenant_id,
                student_no=sno,
                from_visa=frm,
                to_visa=to,
                planned_date=today + timedelta(days=off),
                status=status,
            )
        )

    return len(extras), len(OVERSTAYER_NOS) + len(extras)


async def main() -> None:
    engine = create_async_engine(_async_psycopg_url())
    Session = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with Session() as session:
            n_students, n_visa = await seed(session)
            await session.commit()
        print(
            f"Seeded {n_students} extra students and {n_visa} visa records "
            f"(5 overstayers expired + {n_visa - 5} across expiry buckets)."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
