"""WO-16 pilot check from the command line: SettleOn's values against the official 02 workbooks, all three tracks.

    docker compose exec backend python scripts/ieqas_template_check.py <school slug> [--track new] [--out DIR]

Fills each track's blank 02 template with the school's data, recalculates it in LibreOffice and compares every
재단 양식 값 with SettleOn's (the same check as the 서식 검증 page's 서식 자동값 대조). The filled workbooks stay in
--out (default template_check_out/). Exit code 0 when nothing differs, 1 when something does, 2 on an error.
Writes nothing to the database.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from api.services import ieqas_template_check as template_check
from database import AsyncSessionLocal
from models import Tenant

MARK = {"match": "OK  ", "diff": "DIFF", "no_input": "--  "}


async def main(slug: str, tracks: list[str] | None, out: Path) -> int:
    async with AsyncSessionLocal() as session:
        tenant = (await session.scalars(select(Tenant).where(Tenant.slug == slug))).first()
        if tenant is None:
            print(f"school '{slug}' not found")
            return 2
        try:
            report = await template_check.run(session, tenant, out, tracks)
        except template_check.TemplateCheckError as exc:
            print(exc)
            return 2
        await session.rollback()  # read only
    for t in report["tracks"]:
        own = " (이 학교의 트랙)" if t["own"] else ""
        print(f"\n== {t['track_label']}{own} · 평가연도 {report['eval_year']}")
        for w in t["warnings"]:
            print(f"! {w}")
        for r in t["rows"]:
            stage = "소명 전" if r["stage"] == "before" else "소명 후"
            print(f"{MARK[r['status']]} {r['indicator_label']:<14} {stage} {r['cell']:<32} "
                  f"SettleOn={r['settleon']}  서식={r['workbook']}  {r['note']}")
        c = t["counts"]
        print(f"   일치 {c['match']} · 불일치 {c['diff']} · 입력 없음 {c['no_input']} · 서식 {t['workbook']}")
    print(f"\n{'통과' if report['passed'] else '불일치'}: {report['diff']}건")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("slug")
    parser.add_argument("--track", action="append", choices=template_check.TRACKS,
                        help="repeat for several; default all three")
    parser.add_argument("--out", type=Path, default=Path("template_check_out"))
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(asyncio.run(main(args.slug, args.track, args.out)))
