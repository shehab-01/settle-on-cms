"""WO-16 서식 자동값 대조: SettleOn's values against the official 02 workbook, track by track.

For each track the school's data is calculated as that track (its own, and the others as X-04 previews), the
track's blank 02 template is filled with SettleOn's input cells, LibreOffice recalculates it, and every 재단 양식 값
(the template's own formula result) is compared with SettleOn's value to 2 decimal places. A TRUE 여부 cell must
read TRUE when SettleOn has a value. WO-16 passes when nothing differs on all three tracks with a pilot school's
real data.

This differs from 서식 검증 (WO-10, ``ieqas_form_check``), which reads the school's own filled workbook: here the
workbook is filled by SettleOn, so the check is of SettleOn's calculation against the 재단's formulas.
"""

from __future__ import annotations

import asyncio
import io
import zipfile
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from api.config import eval_year_for
from api.services.ieqas_recalc import context_for, load_data, load_ruleset
from ieqas.calc.verdict import LABELS
from ieqas.domain import Track
from ieqas.forms import template_path
from ieqas.pipeline import calculate
from ieqas.tools.form_fill import as_number, auto_cells, outcome_cells
from ieqas.tools.libreoffice import find_soffice, recalculate
from ieqas.tools.workbook import fill, read_values
from models import Tenant

TRACKS = tuple(t.value for t in Track)
TRACK_LABELS = {"new": "신규 인증", "monitoring": "모니터링", "survey": "실태조사"}
CENT = Decimal("0.01")


class TemplateCheckError(RuntimeError):
    """Shown to the user as is."""


@dataclass
class AutoCheck:
    indicator: str
    indicator_label: str
    stage: str  # before | after
    cell: str
    settleon: str | None
    workbook: str | None
    status: str  # match | diff | no_input
    note: str = ""


def _fmt(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value.quantize(CENT), "f")
    return str(value)


def _filled_name(track: str, year: int) -> str:
    return f"SettleOn_02_{track}_{year}.xlsx"


async def _fill_tracks(session: AsyncSession, tenant: Tenant, tracks: list[str], out_dir: Path) -> list[dict]:
    year = eval_year_for(tenant)
    plans = []
    for track in tracks:
        rules = await load_ruleset(session, tenant, track)
        data = await load_data(session, tenant, rules)
        calc = calculate(data, context_for(tenant, rules, track))
        cells, warnings = outcome_cells(track, calc.outcomes, year=year, video30_text=data.video30_text)
        filled = await asyncio.to_thread(fill, template_path(track, year), out_dir / _filled_name(track, year), cells)
        plans.append({"track": track, "calc": calc, "warnings": warnings, "filled": filled})
    return plans


def _compare(track: str, year: int, calc, recalculated: Path) -> list[AutoCheck]:
    targets = auto_cells(track, year)
    got = read_values(recalculated, [t[3] for t in targets] + [t[4] for t in targets if t[4]])
    rows: list[AutoCheck] = []
    for indicator, stage, label, auto, check in targets:
        outcome = calc.outcomes.get(indicator)
        if outcome is None:
            continue
        value = outcome.before if stage == "before" else outcome.after
        template_value = as_number(got[auto])
        label_kr = LABELS.get(indicator, indicator)
        if value.status == "missing_input":
            rows.append(AutoCheck(indicator, label_kr, stage, label, None, _fmt(template_value), "no_input",
                                  "SettleOn에 입력이 없어 비교하지 않음"))
            continue
        ours = value.ratio
        if ours is None or template_value is None:
            ok = ours is None and template_value is None
        else:
            ok = template_value.quantize(CENT) == ours.quantize(CENT)
        note = ""
        if ok and check and ours is not None and got[check] is not True:
            ok, note = False, f"TRUE 여부 셀({check[1]}) = {got[check]!r}"
        rows.append(AutoCheck(indicator, label_kr, stage, label, _fmt(ours), _fmt(template_value),
                              "match" if ok else "diff", note))
    return rows


async def run(session: AsyncSession, tenant: Tenant, out_dir: Path, tracks: list[str] | None = None) -> dict:
    """Fill, recalculate and compare; the filled and recalculated workbooks stay in ``out_dir``."""
    year = eval_year_for(tenant)
    tracks = list(tracks or TRACKS)
    unknown = [t for t in tracks if t not in TRACKS]
    if unknown:
        raise TemplateCheckError(f"알 수 없는 트랙: {', '.join(unknown)}")
    missing = [TRACK_LABELS[t] for t in tracks if not template_path(t, year).exists()]
    if missing:
        raise TemplateCheckError(f"평가연도 {year} 02 서식이 아직 없습니다: {', '.join(missing)}")
    if find_soffice() is None:
        raise TemplateCheckError("서버에 LibreOffice가 없어 서식을 재계산할 수 없습니다")

    out_dir.mkdir(parents=True, exist_ok=True)
    plans = await _fill_tracks(session, tenant, tracks, out_dir)
    # One LibreOffice start for every track: it is the slow part (seconds), so keep it off the event loop.
    recalculated = await asyncio.to_thread(recalculate, [p["filled"] for p in plans], out_dir / "recalculated")

    report_tracks = []
    for plan, path in zip(plans, recalculated, strict=True):
        rows = await asyncio.to_thread(_compare, plan["track"], year, plan["calc"], path)
        counts = {s: sum(r.status == s for r in rows) for s in ("match", "diff", "no_input")}
        report_tracks.append({
            "track": plan["track"], "track_label": TRACK_LABELS[plan["track"]],
            "own": plan["track"] == tenant.track, "counts": counts, "passed": counts["diff"] == 0,
            "warnings": plan["warnings"], "rows": [asdict(r) for r in rows], "workbook": str(path),
        })
    diff = sum(t["counts"]["diff"] for t in report_tracks)
    return {"eval_year": year, "own_track": tenant.track, "tracks": report_tracks, "diff": diff,
            "passed": diff == 0}


def zip_workbooks(report: dict) -> bytes:
    """The recalculated 02 workbooks (formulas kept, values cached), one per track."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for t in report["tracks"]:
            zf.write(t["workbook"], Path(t["workbook"]).name)
    return buf.getvalue()
