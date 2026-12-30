"""What kind of picture a file really is, from its first bytes, and its size in pixels."""

from __future__ import annotations

import struct

PNG, JPEG = "image/png", "image/jpeg"
MAX_SIDE = 10_000


def read(content: bytes) -> tuple[str, int, int] | None:
    """(content type, width, height) of a PNG or JPEG; None for anything else."""
    found = _png(content) or _jpeg(content)
    return found if found and all(1 <= side <= MAX_SIDE for side in found[1:]) else None


def _png(b: bytes) -> tuple[str, int, int] | None:
    if len(b) < 24 or not b.startswith(b"\x89PNG\r\n\x1a\n") or b[12:16] != b"IHDR":
        return None
    return (PNG, *struct.unpack(">II", b[16:24]))


def _jpeg(b: bytes) -> tuple[str, int, int] | None:
    if not b.startswith(b"\xff\xd8\xff"):
        return None
    at = 2
    while at + 9 <= len(b):
        if b[at] != 0xFF:
            return None
        marker = b[at + 1]
        if marker == 0xFF:  # a fill byte
            at += 1
            continue
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):  # a start of frame
            height, width = struct.unpack(">HH", b[at + 5:at + 9])
            return JPEG, width, height
        at += 2 + struct.unpack(">H", b[at + 2:at + 4])[0]
    return None
