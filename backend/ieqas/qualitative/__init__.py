"""정성 실적 자료 (WO-33): the six 정성 지표, the state of each, and the names of the 별첨2 증빙.

The indicators and the form's own guide are in ``indicators.yaml``; what a text may hold is in ``doc.py``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

import yaml

from ieqas.reports.appendix import numbered
from ieqas.reports.content import replace_tokens


class State(StrEnum):
    NONE = "none"  # 미작성
    WRITING = "writing"  # 작성 중
    DONE = "done"  # 완료
    NOT_APPLICABLE = "na"  # 해당없음


SETTLED = (State.DONE, State.NOT_APPLICABLE)


@lru_cache(maxsize=None)
def _data() -> list[dict]:
    return yaml.safe_load((Path(__file__).parent / "indicators.yaml").read_text(encoding="utf-8"))["indicators"]


CODES = tuple(i["code"] for i in _data())


def indicators(school_type: str, year: int) -> list[dict]:
    """The six in the order of the 목차, with the name and the 작성방법 for this kind of school."""
    tokens = {"year": str(year), "last_year": str(year - 1), "yy": f"{year % 100:02d}", "ly": f"{(year - 1) % 100:02d}"}
    out = []
    for i in _data():
        sections = [{"title": s["title"], "note": s.get("note"), "tables": s.get("tables", []),
                     "how": [replace_tokens(line, tokens.__getitem__) for line in s.get("how", [])]}
                    for s in i["sections"] if school_type in s.get("schools", (school_type,))]
        out.append({"code": i["code"], "no": i["no"], "sub": i["sub"],
                    "name": i.get("names", {}).get(school_type, i["name"]), "sections": sections})
    return out


def state_of(*, not_applicable: bool, reason: str, done: bool, has_content: bool, files: int, missing: int = 0) -> State:
    """해당없음 needs its reason, and both it and 완료 count only once the 담당자 has said 완료로 표시. ``missing``: empty places
    of 별첨1 표 입력; with one of them it is not 완료, 해당없음 needs none (WO-33, 2-1)."""
    if not_applicable:
        return State.NOT_APPLICABLE if done and reason.strip() else State.WRITING
    if has_content:
        return State.DONE if done and not missing else State.WRITING
    return State.WRITING if files else State.NONE


@dataclass(frozen=True)
class Proof:
    """A file marked 증빙으로 포함(별첨2)."""

    id: str
    code: str
    file_name: str
    page: int | None  # 보고서에 적을 쪽수


@dataclass(frozen=True)
class Folder:
    name: str
    files: list[tuple[str, Proof]]  # (name in the zip, the file)


def bundle(listed: list[dict], proofs: Iterable[Proof], school: str) -> list[Folder]:
    """별첨2 in the order of the 목차: ``Ⅰ-1_국제화사업계획및인프라/001_한국대학교_예산표.pdf``, numbered on over the
    folders (WO-33, 5). ``listed``: :func:`indicators`."""
    by_code: dict[str, list[Proof]] = {}
    for p in proofs:
        by_code.setdefault(p.code, []).append(p)
    seq, out = 0, []
    for i in listed:
        files = []
        for p in by_code.get(i["code"], []):
            seq += 1
            files.append((numbered(seq, f"{school}_{p.file_name}", set()), p))
        out.append(Folder(f"{i['no']}_{re.sub(r'[(][^)]*[)]|[^0-9A-Za-z가-힣]', '', i['name'])}", files))
    return out
