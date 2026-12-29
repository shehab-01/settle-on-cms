"""별첨1 (the 재단's 02 workbook) and 별첨3 (소명 증빙): who is on each sheet's 세부현황 명단, and under which 연번 (WO-31).

The numbers on the 증빙 files are the 연번 of the workbook, so both come from :func:`lists_of`. A list holds what the form
asks for: the rows the value counts and the 소명자 (등록금, 법령), every student (언어능력), the 소명자 only (중도탈락). Rows the
calculation leaves out are on the indicator screens, not here. The order is the outcome's own (WO-V4).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ieqas.calc.language import CLAIM_COUNTED, CLAIM_EXCLUDED_NEW, CLAIM_NO_EVIDENCE
from ieqas.domain import CLAIM_CODES, Indicator
from ieqas.reports.content import language_label, short_label

FOLDERS = {  # of the 소명 증빙 zip, in the order of the workbook's sheets
    Indicator.DROPOUT: "중도탈락",
    Indicator.TUITION: "등록금",
    Indicator.LAW_EDU: "법령",
    Indicator.LANG_NEW: "언어능력/신입",  # the two sheets number their students separately
    Indicator.LANG_ENROLLED: "언어능력/재학",
}


@dataclass(frozen=True)
class Entry:
    seq: int  # 연번
    student_no: str
    row: Any  # the outcome's row
    claim: bool  # a 소명자: the 소명 counts, or would with 증빙
    needs_evidence: bool = False
    reason: str = ""  # 소명 사유, with what was typed


def _reason(label: str | None, memo: str | None) -> str:
    label, memo = short_label(label or ""), " ".join((memo or "").split())
    return f"{label} ({memo})" if label and memo else label or memo


def _tuition(outcome) -> Iterator[tuple]:
    for r in outcome.rows:
        claim = r.is_claim and (r.included_after or r.needs_evidence)
        if claim or r.included_before or r.included_after:
            yield r, claim, _reason(r.claim_label, r.claim_memo)


def _law(outcome) -> Iterator[tuple]:
    """A student once (form note 2): the row that counts, else the 소명 that waits for its 증빙."""
    def rank(r) -> int | None:
        if r.counted_before:
            return 0
        if r.is_claim and (r.counted_after or r.needs_evidence):
            return 1 if r.counted_after else 2
        return None

    best: dict[str, tuple[int, int]] = {}
    for i, r in enumerate(outcome.attendance):
        if (n := rank(r)) is not None:
            best[r.student_no] = min(best.get(r.student_no, (n, i)), (n, i))
    chosen = {i for _, i in best.values()}
    for i, r in enumerate(outcome.attendance):
        if i in chosen:
            yield r, rank(r) > 0, _reason(r.claim_label, r.claim_memo)


def _language(indicator: str, outcome) -> Iterator[tuple]:
    for r in outcome.rows:
        claim = r.claim_status in (CLAIM_COUNTED, CLAIM_EXCLUDED_NEW, CLAIM_NO_EVIDENCE)
        yield r, claim, _reason(language_label(indicator, r.claim_code), r.claim_reason) if claim else ""


def _dropout(outcome) -> Iterator[tuple]:
    for r in outcome.rows:
        if r.counted or r.needs_evidence:
            yield r, True, _reason(CLAIM_CODES["dropout"].get(r.code), r.other_reason)


def lists_of(outcomes: dict) -> dict[Indicator, list[Entry]]:
    """The 명단 of every sheet the track has."""
    out = {}
    for key in FOLDERS:
        outcome = outcomes.get(key)
        if outcome is None:
            continue
        found = {Indicator.TUITION: _tuition, Indicator.LAW_EDU: _law, Indicator.DROPOUT: _dropout}.get(key)
        rows = found(outcome) if found else _language(key, outcome)
        out[key] = [Entry(i, r.student_no, r, claim, claim and r.needs_evidence, reason if claim else "")
                    for i, (r, claim, reason) in enumerate(rows, 1)]
    return out


def claimants(entries: list[Entry]) -> list[Entry]:
    """One entry per 소명자: 증빙 is attached to a student, who may have a 소명 in two 학기. The first 연번 is the number."""
    first: dict[str, Entry] = {}
    for e in entries:
        if e.claim:
            first.setdefault(e.student_no, e)
    return list(first.values())


def missing_evidence(entries: list[Entry]) -> set[str]:
    """The 소명자 whose 증빙 is still missing, as the 마감 점검 counts them."""
    return {e.student_no for e in entries if e.needs_evidence}


def numbered(seq: int, name: str, taken: set[str]) -> str:
    """"003_납부확인서.pdf"; a second file of the same name gets " (2)"."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .") or "증빙"
    stem, dot, ext = name.rpartition(".")
    stem, ext = (stem, dot + ext) if stem else (name, "")
    out, n = f"{seq:03d}_{stem}{ext}", 2
    while out.lower() in taken:
        out, n = f"{seq:03d}_{stem} ({n}){ext}", n + 1
    taken.add(out.lower())
    return out
