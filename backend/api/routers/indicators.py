"""Certification indicators — summary, trends, and past-history import.

GET  /indicators/summary          — the 5개 지표 종합 "are we certified?" view.
GET  /indicators/trends           — per-indicator value series across eval years
                                    (feeds the 추이 charts + History 연도별 결과).
POST /indicators/history/import    — bootstrap PAST years from an Excel (a new SaaS
                                    has no stored history); rows upsert into
                                    indicator_results. Going forward, each year's
                                    recalc appends its own row automatically.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_tenant_id, require_active
from api.services.summary import certification_summary
from api.services.upload_schemas import normalize_header
from database import get_db
from ieqas.domain import Stage
from models.foundation import AuditLog, Tenant, User
from models.ieqas import VerdictResult
from models.rule_engine import IndicatorResult

router = APIRouter(prefix="/indicators", tags=["indicators"])

from api.config import tenant_eval_year
from api.services.years import not_in_history, on_draft, overview

# 지표명(정규화) → indicator_code
NAME_TO_CODE = {
    "불법체류율": "ILLEGAL_STAY", "illegalstay": "ILLEGAL_STAY", "illegal_stay": "ILLEGAL_STAY",
    "중도탈락률": "DROPOUT_RATE", "dropout": "DROPOUT_RATE", "dropoutrate": "DROPOUT_RATE",
    "등록금부담률": "TUITION_BURDEN", "tuition": "TUITION_BURDEN", "tuitionburden": "TUITION_BURDEN",
    "한국법령이수율": "KOREAN_LAW_EDU", "koreanlawedu": "KOREAN_LAW_EDU", "법령이수율": "KOREAN_LAW_EDU",
    "공인언어능력": "LANGUAGE", "language": "LANGUAGE", "topik": "LANGUAGE",
}
APPTYPE = {
    "신입": "NEW", "신규": "NEW", "신입생": "NEW", "new": "NEW",
    "재학": "ENROLLED", "재학생": "ENROLLED", "enrolled": "ENROLLED",
}
BOOL_TRUE = {"통과", "충족", "달성", "o", "y", "yes", "true", "1", "○"}
BOOL_FALSE = {"미달", "미충족", "미달성", "x", "n", "no", "false", "0", "-"}

# header alias sets (normalized) → canonical field
HEADER_FIELDS = {
    "indicator": {"지표", "지표명", "indicator", "code"},
    "year": {"평가연도", "연도", "year", "evalyear"},
    "applicant_type": {"구분", "신입재학", "applicanttype", "type"},
    "value": {"산출값", "값", "value", "rate", "비율"},
    "passed": {"통과여부", "통과", "passed", "달성여부"},
}
_NORM_HEADER_FIELDS = {
    field: {normalize_header(a) for a in aliases}
    for field, aliases in HEADER_FIELDS.items()
}


@router.get("/summary")
async def get_summary(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
):
    eval_year = await tenant_eval_year(session, tenant_id)
    return await certification_summary(session, tenant_id=tenant_id, eval_year=eval_year)


class HistYearRow(BaseModel):
    year: str
    title: str
    sub: str
    badge_label: str
    badge_tone: str  # green | amber | red | slate


@router.get("/history/years", response_model=list[HistYearRow])
async def indicator_history_years(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> list[HistYearRow]:
    """연도별 인증 결과, newest first. A year with a v2.3 track verdict shows that verdict; other years (past
    years imported via /history/import) are judged from their yearly indicator_results rows."""
    tenant = await session.get(Tenant, tenant_id)
    verdicts = {
        v.eval_year: v
        for v in (
            await session.execute(
                select(VerdictResult).where(
                    VerdictResult.tenant_id == tenant_id,
                    VerdictResult.course_type == tenant.course_type,
                )
            )
        ).scalars()
    }
    legacy_years = (
        await session.execute(
            select(IndicatorResult.eval_year)
            .where(IndicatorResult.tenant_id == tenant_id, IndicatorResult.stage.is_(None))
            .distinct()
        )
    ).scalars().all()
    for y in await not_in_history(session, tenant):
        verdicts.pop(y, None)
    years = sorted(set(verdicts) | set(legacy_years), reverse=True)

    def _st(ind) -> str:
        return "충족" if (ind and ind.get("passed")) else "미달"

    out: list[HistYearRow] = []
    for y in years:
        if y in verdicts:
            row = _verdict_row(verdicts[y])
            if y == tenant.eval_year and on_draft(session):
                row.badge_label, row.badge_tone = "초안", "slate"
            out.append(row)
            continue
        s = await certification_summary(session, tenant_id=tenant_id, eval_year=y)
        mandatory = s["mandatory"]["passed"]
        core_passed = s["core"]["passed_count"]
        passed_total = (1 if mandatory else 0) + core_passed

        sub = " · ".join(
            [
                f"불법체류 {_st(s['mandatory']['illegal_stay'])}",
                f"중도탈락 {_st(s['core']['dropout'])}",
                f"등록금 {_st(s['core']['tuition'])}",
                f"법령 {_st(s['core']['law_education'])}",
                f"언어 {'충족' if s['core']['language']['passed'] else '미달'}",
            ]
        )

        if s["certified"]:
            label, tone = "인증 기준 충족", "green"
            title = f"정량지표 {passed_total}/5 충족 · 인증 기준 충족"
        elif mandatory:
            label, tone = "일부 미달", "amber"
            title = f"정량지표 {passed_total}/5 충족 · 핵심지표 근접관리"
        else:
            label, tone = "필수지표 미달", "red"
            title = f"정량지표 {passed_total}/5 충족 · 불법체류 필수기준 미달"

        out.append(
            HistYearRow(
                year=str(y), title=title, sub=sub, badge_label=label, badge_tone=tone
            )
        )
    return out


_TRACK_LABEL = {"new": "신규 인증", "monitoring": "모니터링", "survey": "실태조사"}
_VERDICT_BADGE = {
    "pass": ("충족 (예상)", "green"),
    "fail": ("미충족 (예상)", "red"),
    "designated": ("지정 대상 (예상)", "red"),
    "not_designated": ("미해당 (예상)", "green"),
    "on_hold": ("판정 보류", "slate"),
    "fail_candidate": ("불합격 후보 (예상)", "red"),
    "incomplete": ("확정 불가", "amber"),
}
_ITEM_STATE = {"good": "충족", "bad": "미충족", "missing": "미입력", "excluded": "해당 없음", "pending": "입력 대기"}
_ITEM_SHORT = {
    "illegal_stay": "불법체류", "dropout": "중도탈락", "tuition": "등록금", "law_edu": "법령",
    "lang_new": "언어 신입", "lang_enrolled": "언어 재학", "video30": "단순동영상",
}


def _verdict_row(v: VerdictResult) -> HistYearRow:
    """One 인증이력 row from the stored v2.3 track verdict: its label, and each indicator's 소명 후 value."""
    d = v.detail or {}
    counts = d.get("counts") or {}
    if v.track == "monitoring":
        head = f"핵심 {counts.get('good', 0)}/{counts.get('of', 4)} 충족"
    elif v.track == "survey":
        head = f"부실 {counts.get('poor', 0)}/{counts.get('of', 5)}"
    else:
        head = None
    title = " · ".join(x for x in (_TRACK_LABEL.get(v.track, v.track), head, d.get("label")) if x)
    parts = []
    for item in [d.get("basic"), *(d.get("items") or [])]:
        if not item or item.get("key") not in _ITEM_SHORT:  # skips the combined 언어 rows
            continue
        value = f" {item['after']}%" if item.get("after") is not None else ""
        parts.append(f"{_ITEM_SHORT[item['key']]}{value} {_ITEM_STATE.get(item.get('state'), item.get('state'))}")
    label, tone = _VERDICT_BADGE.get(v.verdict, (v.verdict, "slate"))
    return HistYearRow(year=str(v.eval_year), title=title, sub=" · ".join(parts), badge_label=label, badge_tone=tone)


@router.get("/trends")
async def indicator_trends(
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
) -> dict[str, list[dict]]:
    """{ "DROPOUT_RATE": [{label,value,passed}, ...], "LANGUAGE_NEW": [...], ... }
    keyed by indicator_code (language split into LANGUAGE_NEW / LANGUAGE_ENROLLED),
    ordered by year. A year's v2.3 소명 후 row wins over its yearly row (stage NULL: imported past
    years, and the v2.2 recalc that the old visa upload still runs)."""
    rows = (
        await session.execute(
            select(
                IndicatorResult.indicator_code,
                IndicatorResult.applicant_type,
                IndicatorResult.eval_year,
                IndicatorResult.calculated_value,
                IndicatorResult.passed,
                IndicatorResult.stage,
            )
            .where(
                IndicatorResult.tenant_id == tenant_id,
                or_(IndicatorResult.stage.is_(None), IndicatorResult.stage == str(Stage.AFTER)),
            )
            .order_by(IndicatorResult.eval_year)
        )
    ).all()

    left_out = await not_in_history(session, await session.get(Tenant, tenant_id))
    picked: dict[tuple[str, int], tuple] = {}
    for code, applicant_type, year, value, passed, stage in rows:
        if stage is not None and year in left_out:
            continue
        key = code if not applicant_type else f"{code}_{applicant_type}"
        if stage is None and (key, year) in picked:
            continue
        picked[(key, year)] = (value, passed)

    series: dict[str, list[dict]] = {}
    for (key, year), (value, passed) in sorted(picked.items(), key=lambda kv: kv[0][1]):
        series.setdefault(key, []).append(
            {
                "label": str(year),
                "value": float(value) if value is not None else None,
                "passed": passed,
            }
        )
    return series


def _col_index(header_row) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, cell in enumerate(header_row):
        norm = normalize_header(cell)
        for field, aliases in _NORM_HEADER_FIELDS.items():
            if norm in aliases and field not in idx:
                idx[field] = i
    return idx


def _parse_passed(raw) -> bool | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if not s:
        return None
    if s in BOOL_TRUE:
        return True
    if s in BOOL_FALSE:
        return False
    return None


@router.post("/history/import")
async def import_history(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db),
    tenant_id=Depends(get_current_tenant_id),
    user: User = Depends(require_active),
):
    """Upsert past-year indicator values into indicator_results. Only PAST years
    (< current eval year) — the current year is computed by recalc, not imported."""
    try:
        wb = load_workbook(io.BytesIO(await file.read()), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="엑셀 파일을 읽을 수 없습니다.")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="빈 파일입니다.")

    idx = _col_index(rows[0])
    for req in ("indicator", "year", "value"):
        if req not in idx:
            raise HTTPException(
                status_code=400,
                detail=f"필수 열이 없습니다: 지표 / 평가연도 / 산출값 (missing '{req}')",
            )

    school = await overview(session, tenant_id)
    active_year = min(await tenant_eval_year(session, tenant_id), school["current"])  # also while a 초안 is open
    closed = {y["year"] for y in school["years"] if y["closed"]}
    imported = 0
    errors: list[dict] = []
    for n, row in enumerate(rows[1:], start=2):
        if row is None or all(c is None or str(c).strip() == "" for c in row):
            continue

        def _get(field):
            j = idx.get(field)
            return row[j] if j is not None and j < len(row) else None

        raw_ind = _get("indicator")
        code = NAME_TO_CODE.get(normalize_header(raw_ind)) if raw_ind is not None else None
        if code is None:
            errors.append({"row": n, "message": f"알 수 없는 지표 '{raw_ind}'"})
            continue

        try:
            year = int(float(str(_get("year")).strip()))
        except (TypeError, ValueError):
            errors.append({"row": n, "message": f"평가연도 오류 '{_get('year')}'"})
            continue
        if year >= active_year:
            errors.append(
                {"row": n, "message": f"과거 연도만 가능합니다 (현재 평가연도 {active_year})"}
            )
            continue

        if year in closed:
            errors.append({"row": n, "message": f"{year} 평가연도는 마감되어 바꿀 수 없습니다"})
            continue

        try:
            value = Decimal(str(_get("value")).replace(",", "").replace("%", "").strip())
        except (InvalidOperation, TypeError, AttributeError):
            errors.append({"row": n, "message": f"산출값 오류 '{_get('value')}'"})
            continue

        applicant_type = None
        if code == "LANGUAGE":
            at_raw = _get("applicant_type")
            applicant_type = APPTYPE.get(normalize_header(at_raw)) if at_raw is not None else None
            if applicant_type is None:
                errors.append(
                    {"row": n, "message": "공인언어능력은 구분(신입/재학)이 필요합니다"}
                )
                continue

        passed = _parse_passed(_get("passed"))

        await session.execute(
            pg_insert(IndicatorResult)
            .values(
                tenant_id=tenant_id,
                indicator_code=code,
                eval_year=year,
                applicant_type=applicant_type,
                calculated_value=value,
                passed=passed,
            )
            .on_conflict_do_update(
                constraint="uq_indicator_results",
                set_={
                    "calculated_value": value,
                    "passed": passed,
                    "calculated_at": func.now(),
                },
            )
        )
        imported += 1

    if imported:
        session.add(
            AuditLog(
                tenant_id=tenant_id,
                actor_user_id=user.id,
                action="HISTORY_IMPORT",
                target_type="indicator_results",
                meta={"imported": imported, "errors": len(errors)},
            )
        )

    return {"imported": imported, "errors": errors}
