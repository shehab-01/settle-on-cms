"""연도별 종합 판정 이력 (WO-Y11) and 지난 연도 결과 입력 (WO-R8).

A school's past years are of two kinds: years SettleOn calculated (a track verdict in ``verdict_results``), and years
from before SettleOn, for which only the results were typed in an Excel file. The latter are the ``indicator_results``
rows with ``stage`` NULL; the year's 신청트랙 (``track``) and 판정 (``detail.verdict``) are kept on each of its rows.
They are shown as typed ("결과만 입력됨") and never judged again. A year with students is calculated, so its typed
rows are neither taken nor shown.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.services.qualitative import settled_by_year
from api.services.upload_schemas import normalize_header
from api.services.years import overview
from ieqas.qualitative import CODES as QUALITATIVE
from models.domain import Student
from models.foundation import Tenant
from models.ieqas import VerdictResult
from models.rule_engine import IndicatorResult

TRACK_LABEL = {"new": "신규 인증", "monitoring": "모니터링", "survey": "실태조사"}
VERDICT_BADGE = {
    "pass": ("충족 (예상)", "green"),
    "fail": ("미충족 (예상)", "red"),
    "designated": ("지정 대상 (예상)", "red"),
    "not_designated": ("미해당 (예상)", "green"),
    "on_hold": ("판정 보류", "slate"),
    "fail_candidate": ("불합격 후보 (예상)", "red"),
    "incomplete": ("확정 불가", "amber"),
}
TYPED_VERDICTS = {"충족": "green", "미충족": "red", "정상": "green", "비자심사 강화": "red"}
ONLY_RESULTS = "결과만 입력됨"

LANGUAGE = "LANGUAGE"
# (indicator_code, applicant_type) -> its name on the screen, in the order of WO-R8. 5개 지표: 언어능력 is one of two values.
ITEMS = {
    ("TUITION_BURDEN", None): "등록금 부담률",
    ("KOREAN_LAW_EDU", None): "법령 이수율",
    ("DROPOUT_RATE", None): "중도탈락률",
    (LANGUAGE, "NEW"): "언어능력(신입)",
    (LANGUAGE, "ENROLLED"): "언어능력(재학)",
    ("ILLEGAL_STAY", None): "불법체류율",
}

# ───────────── the file ─────────────

_CODES = {
    "ILLEGAL_STAY": ("불법체류율", "illegalstay", "illegal_stay"),
    "DROPOUT_RATE": ("중도탈락률", "dropout", "dropoutrate"),
    "TUITION_BURDEN": ("등록금부담률", "tuition", "tuitionburden"),
    "KOREAN_LAW_EDU": ("한국법령이수율", "법령이수율", "koreanlawedu"),
    LANGUAGE: ("공인언어능력", "언어능력", "language", "topik"),
}
_APPLICANTS = {"NEW": ("신입", "신규", "신입생", "new"), "ENROLLED": ("재학", "재학생", "enrolled")}
_TRACKS = {
    "new": ("신규 인증", "신규"),
    "monitoring": ("모니터링", "인증 유지"),
    "survey": ("실태조사",),
}
_VERDICTS = {"충족": ("충족", "통과"), "미충족": ("미충족", "미달"), "정상": ("정상",), "비자심사 강화": ("비자심사 강화",)}
_PASSED = {True: ("통과", "충족", "달성", "o", "y", "yes", "true", "1", "○"),
           False: ("미달", "미충족", "미달성", "x", "n", "no", "false", "0", "-")}
_COLUMNS = {
    "indicator": ("지표", "지표명", "indicator", "code"),
    "year": ("평가연도", "연도", "year", "evalyear"),
    "applicant_type": ("구분", "신입재학", "applicanttype", "type"),
    "value": ("산출값", "값", "value", "rate", "비율"),
    "passed": ("통과여부", "통과", "passed", "달성여부"),
    "track": ("신청트랙", "트랙", "track"),
    "verdict": ("판정", "판정결과", "verdict"),
}


def _by_name(names: dict) -> dict:
    return {normalize_header(n): key for key, group in names.items() for n in group}


CODES, APPLICANTS, TRACKS, VERDICTS, COLUMNS = map(_by_name, (_CODES, _APPLICANTS, _TRACKS, _VERDICTS, _COLUMNS))
PASSED = {n: key for key, group in _PASSED.items() for n in group}


class FileError(Exception):
    """The file cannot be read as this form; nothing is saved."""


class RowError(Exception):
    pass


@dataclass
class Row:
    code: str
    year: int
    applicant_type: str | None
    value: Decimal
    passed: bool | None
    track: str | None
    verdict: str | None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _choice(cells: dict, field: str, names: dict, said: str):
    """The cell's choice; None when it is blank."""
    raw = _text(cells[field].value) if field in cells else ""
    if not raw:
        return None
    if (key := names.get(normalize_header(raw))) is None:
        raise RowError(f"{said} 오류 '{raw}'")
    return key


def _row(cells: dict) -> Row:
    raw = _text(cells["indicator"].value)
    if (code := CODES.get(normalize_header(raw))) is None:
        raise RowError(f"알 수 없는 지표 '{raw}'")
    raw = _text(cells["year"].value)
    try:
        year = int(float(raw))
    except (ValueError, OverflowError):
        raise RowError(f"평가연도 오류 '{raw}'") from None
    raw = _text(cells["value"].value)
    try:
        value = Decimal(raw.replace(",", "").replace("%", "").strip())
        if not isinstance(cells["value"].value, str) and "%" in (cells["value"].number_format or ""):
            value *= 100  # a cell shown as 85% holds 0.85
        if not 0 <= value <= 100:
            raise RowError(f"산출값은 0~100 사이의 %로 적어 주세요 '{raw}'")
    except InvalidOperation:
        raise RowError(f"산출값 오류 '{raw}'") from None
    applicant_type = None
    if code == LANGUAGE:
        applicant_type = _choice(cells, "applicant_type", APPLICANTS, "구분")
        if applicant_type is None:
            raise RowError("공인언어능력은 구분(신입/재학)이 필요합니다")
    passed = PASSED.get(_text(cells["passed"].value).lower()) if "passed" in cells else None
    return Row(code, year, applicant_type, value, passed, _choice(cells, "track", TRACKS, "신청트랙"),
               _choice(cells, "verdict", VERDICTS, f"판정({'·'.join(TYPED_VERDICTS)})"))


def read(content: bytes) -> list[tuple[int, Row | str]]:
    """(row number, the row or what is wrong with it) of each filled row."""
    try:
        ws = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
        rows = list(ws.iter_rows())
    except Exception as exc:
        raise FileError("엑셀 파일을 읽을 수 없습니다.") from exc
    if not rows:
        raise FileError("빈 파일입니다.")
    where: dict[str, int] = {}
    for i, cell in enumerate(rows[0]):
        if (field := COLUMNS.get(normalize_header(_text(cell.value)))) is not None:
            where.setdefault(field, i)
    if missing := [f for f in ("indicator", "year", "value") if f not in where]:
        raise FileError(f"필수 열이 없습니다: {', '.join(_COLUMNS[f][0] for f in missing)}")
    out: list[tuple[int, Row | str]] = []
    for n, row in enumerate(rows[1:], start=2):
        if all(not _text(c.value) for c in row):
            continue
        try:
            if any(where[f] >= len(row) for f in ("indicator", "year", "value")):
                raise RowError("필수 값이 비어 있습니다")
            out.append((n, _row({f: row[i] for f, i in where.items() if i < len(row)})))
        except RowError as exc:
            out.append((n, str(exc)))
    return out


# ───────────── saving ─────────────

def _typed(tenant_id, *years: int) -> list:
    r = IndicatorResult
    return [r.tenant_id == tenant_id, r.stage.is_(None), *([r.eval_year.in_(years)] if years else [])]


async def _filled_years(session: AsyncSession, tenant_id) -> set[int]:
    s = Student.__table__.c
    return set(await session.scalars(select(s.eval_year).where(s.tenant_id == tenant_id).distinct()))


async def save(session: AsyncSession, tenant_id, files: list[tuple[str, bytes]]) -> dict:
    """Keep the results of the files' good rows; a later file or upload replaces the same 지표 of the same 평가연도.
    Returns how many were kept, the rows left out, and per year what is still missing."""
    read_files = []
    for name, content in files:
        try:
            read_files.append((name, read(content)))
        except FileError as exc:
            raise FileError(f"{name}: {exc}" if len(files) > 1 else str(exc)) from exc

    school = await overview(session, tenant_id)
    current = school["current"]
    closed = {y["year"] for y in school["years"] if y["closed"]}
    calculated = await _filled_years(session, tenant_id)
    kept: dict[tuple, Row] = {}
    of_year: dict[int, dict[str, str]] = {}  # year -> its track and verdict, as typed
    errors: list[dict] = []
    for name, rows in read_files:
        for n, row in rows:
            wrong = row if isinstance(row, str) else None
            if wrong is None:
                key, said = (row.code, row.applicant_type, row.year), of_year.get(row.year, {})
                if row.year >= current:
                    wrong = f"과거 연도만 가능합니다 (현재 평가연도 {current})"
                elif row.year in closed:
                    wrong = f"{row.year} 평가연도는 마감되어 바꿀 수 없습니다"
                elif row.year in calculated:
                    wrong = f"{row.year} 평가연도는 세틀온에 올린 자료로 계산하므로 넣을 필요가 없습니다"
                elif key in kept and kept[key].value != row.value:
                    wrong = f"{row.year} {ITEMS[key[:2]]} 값이 앞의 행과 다릅니다"
                elif row.track and said.get("track", row.track) != row.track:
                    wrong = f"{row.year} 신청트랙이 앞의 행과 다릅니다"
                elif row.verdict and said.get("verdict", row.verdict) != row.verdict:
                    wrong = f"{row.year} 판정이 앞의 행과 다릅니다"
            if wrong is not None:
                errors.append({"file": name, "row": n, "message": wrong})
                continue
            kept[key] = row
            year = of_year.setdefault(row.year, {})
            year.update({f: v for f, v in (("track", row.track), ("verdict", row.verdict)) if v})

    for row in kept.values():
        values = {"calculated_value": row.value, "passed": row.passed}
        await session.execute(
            pg_insert(IndicatorResult)
            .values(tenant_id=tenant_id, indicator_code=row.code, eval_year=row.year,
                    applicant_type=row.applicant_type, **values)
            .on_conflict_do_update(constraint="uq_indicator_results", set_={**values, "calculated_at": func.now()}))
    before = await results(session, tenant_id, *of_year) if of_year else {}
    for year, said in of_year.items():
        track, verdict = said.get("track") or before[year]["track"], said.get("verdict") or before[year]["verdict"]
        await session.execute(update(IndicatorResult).where(*_typed(tenant_id, year)).values(
            track=track, detail={"verdict": verdict} if verdict else None).execution_options(synchronize_session=False))
    return {"imported": len(kept), "errors": errors,
            "years": [{"year": y, **completeness(before[y]["values"])} for y in sorted(before, reverse=True)]}


def completeness(values: list[dict]) -> dict:
    """"5개 지표 중 4개 입력됨 (불법체류율 없음)": 언어능력 is entered when both its values are."""
    have = {v["label"] for v in values}
    missing = [k for k, label in ITEMS.items() if label not in have]
    codes = {code for code, _ in ITEMS}
    return {"entered": len(codes - {code for code, _ in missing}), "of": len(codes),
            "missing": [ITEMS[k] for k in missing]}


# ───────────── reading ─────────────

async def results(session: AsyncSession, tenant_id, *years: int) -> dict[int, dict]:
    """The typed results: year -> track, verdict, values. Only of years before the current one, not calculated ones."""
    r = IndicatorResult
    current = await session.scalar(select(Tenant.__table__.c.eval_year).where(Tenant.__table__.c.id == tenant_id))
    calculated = await _filled_years(session, tenant_id)
    found: dict[int, dict] = {}
    for code, kind, year, value, passed, track, detail in await session.execute(
            select(r.indicator_code, r.applicant_type, r.eval_year, r.calculated_value, r.passed, r.track, r.detail)
            .where(*_typed(tenant_id, *years), r.eval_year < current)):
        if year in calculated or (code, kind) not in ITEMS:
            continue
        entry = found.setdefault(year, {"track": None, "verdict": None, "values": {}})
        entry["track"] = entry["track"] or track
        entry["verdict"] = entry["verdict"] or (detail or {}).get("verdict")
        if value is not None:
            entry["values"][ITEMS[(code, kind)]] = {"value": float(value), "passed": passed}
    for entry in found.values():
        entry["values"] = [{"label": label, **entry["values"][label]} for label in ITEMS.values()
                           if label in entry["values"]]
    return found


def _core(verdict: VerdictResult | None, written: int) -> str | None:
    """``written``: how many 정성 지표 of the year are 완료 or 해당없음."""
    counts = (verdict.detail or {}).get("counts") if verdict else None
    if counts and verdict.track == "monitoring":
        return f"{counts.get('good', 0)} / {counts.get('of', 4)}"
    if counts and verdict.track == "survey":
        return f"부실 {counts.get('poor', 0)} / {counts.get('of', 5)}"
    if verdict and verdict.track == "new":  # judged by 평가영역, not by a number of 핵심 지표 (WO-34, 3)
        return "정성 실적 완료" if written == len(QUALITATIVE) else "정성 실적 대기"
    return None


async def verdict_history(session: AsyncSession, tenant_id) -> list[dict]:
    """연도별 종합 판정 이력, newest first (WO-Y11). ``state``: current | draft | input | results (only typed)."""
    school = await overview(session, tenant_id)
    course = await session.scalar(select(Tenant.__table__.c.course_type).where(Tenant.__table__.c.id == tenant_id))
    filled = await _filled_years(session, tenant_id)
    verdicts = {v.eval_year: v for v in await session.scalars(select(VerdictResult).where(
        VerdictResult.tenant_id == tenant_id, VerdictResult.course_type == course)) if v.eval_year in filled}
    typed = await results(session, tenant_id)
    written = await settled_by_year(session, tenant_id)
    rows = {}
    for y in school["years"]:
        if y["state"] == "not_started":
            continue
        verdict = verdicts.get(y["year"])
        label, tone = VERDICT_BADGE.get(verdict.verdict, (verdict.verdict, "slate")) if verdict else (None, "slate")
        if y["closed"] and label:
            label = label.removesuffix(" (예상)")
        if y["state"] == "draft":
            label, tone = "확인용", "slate"
        rows[y["year"]] = {"year": y["year"], "track": y["track"], "verdict": label, "tone": tone,
                           "core": None if y["state"] == "draft" else _core(verdict, written.get(y["year"], 0)),
                           "state": y["state"], "closed": y["closed"], "values": []}
    for year, entry in typed.items():
        said = {"verdict": entry["verdict"], "tone": TYPED_VERDICTS.get(entry["verdict"], "slate"),
                "values": entry["values"]}
        if year in rows:  # opened to enter its data, but nothing uploaded yet
            rows[year].update(said, track=rows[year]["track"] or entry["track"])
        else:
            rows[year] = {"year": year, "track": entry["track"], "core": None, "state": "results", "closed": False, **said}
    return [rows[y] for y in sorted(rows, reverse=True)]
