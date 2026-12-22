"""Headless LibreOffice: recalculate filled 02 workbooks, convert 대학알리미 files.

A private user profile forces "recalculate on load" for xlsx (OOXMLRecalcMode=0) and keeps these runs apart from
any LibreOffice the user has open.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path

from ieqas.settings import SOFFICE_PATH

PROFILE_DIR = Path(__file__).resolve().parents[2] / ".lo_profile"
# Every run shares PROFILE_DIR, and two soffice processes on one profile collide (the second hands its files to the
# first or fails), so runs in this process take turns.
_RUN_LOCK = threading.Lock()
WINDOWS_DEFAULTS = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
)
RECALC_XCU = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="ODFRecalcMode" oor:op="fuse"><value>0</value></prop></item>
</oor:items>
"""


def find_soffice() -> str | None:
    for candidate in (SOFFICE_PATH, os.environ.get("SOFFICE_PATH")):
        if candidate and Path(candidate).exists():
            return candidate
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    for candidate in WINDOWS_DEFAULTS:
        if Path(candidate).exists():
            return candidate
    return None


def _profile_uri() -> str:
    user_dir = PROFILE_DIR / "user"
    user_dir.mkdir(parents=True, exist_ok=True)
    xcu = user_dir / "registrymodifications.xcu"
    if not xcu.exists() or "OOXMLRecalcMode" not in xcu.read_text(encoding="utf-8"):
        xcu.write_text(RECALC_XCU, encoding="utf-8")
    return PROFILE_DIR.resolve().as_uri()


def convert(files: list[Path], out_dir: Path, target: str, timeout: int = 180) -> list[Path]:
    """Convert files with soffice (e.g. target 'xlsx' or 'csv:Text - txt - csv (StarCalc):44,34,76')."""
    soffice = find_soffice()
    if soffice is None:
        raise FileNotFoundError("LibreOffice soffice not found; set SOFFICE_PATH")
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        soffice,
        f"-env:UserInstallation={_profile_uri()}",
        "--headless",
        "--norestore",
        "--nolockcheck",
        "--convert-to",
        target,
        "--outdir",
        str(out_dir),
        *[str(f) for f in files],
    ]
    with _RUN_LOCK:
        subprocess.run(cmd, check=True, capture_output=True, timeout=timeout)
    extension = target.split(":", 1)[0]
    outputs = [out_dir / f"{Path(f).stem}.{extension}" for f in files]
    missing = [p for p in outputs if not p.exists()]
    if missing:
        raise RuntimeError(f"LibreOffice did not produce {missing}")
    return outputs


def recalculate(files: list[Path], out_dir: Path) -> list[Path]:
    """Open each xlsx, recalculate every formula and save a copy in out_dir (same file names)."""
    return convert(files, out_dir, "xlsx:Calc MS Excel 2007 XML")
