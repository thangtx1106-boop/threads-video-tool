"""Lọc bài có từ khóa nhạy cảm: gặp là BỎ QUA bài (không làm video, không đăng).

Danh sách từ ở auto/tu-nhay-cam.txt (lần đầu chép từ auto/tu-nhay-cam-mau.txt), mỗi dòng một từ/cụm từ,
dòng bắt đầu bằng # là ghi chú. Khớp không phân biệt hoa thường, theo nguyên từ.
"""
from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "auto" / "tu-nhay-cam.txt"
SAMPLE = ROOT / "auto" / "tu-nhay-cam-mau.txt"

_cache: tuple[float, list[tuple[str, re.Pattern]]] | None = None


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").lower()


def words() -> list[tuple[str, re.Pattern]]:
    global _cache
    if not LIST.exists() and SAMPLE.exists():
        shutil.copy(SAMPLE, LIST)
    if not LIST.exists():
        return []
    mt = LIST.stat().st_mtime
    if _cache and _cache[0] == mt:
        return _cache[1]
    out = []
    for line in LIST.read_text(encoding="utf-8").splitlines():
        w = _norm(line.split("  #")[0]).strip()
        if w and not w.startswith("#"):
            out.append((w, re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, w.split())) + r"(?!\w)")))
    _cache = (mt, out)
    return out


def hits(text: str) -> list[str]:
    t = _norm(text)
    return [w for w, rx in words() if rx.search(t)]


def check_post(data: dict) -> tuple[list[str], dict]:
    """(từ nhạy cảm trong bài chính, dữ liệu đã bỏ các bình luận nhạy cảm).

    Bài chính dính từ nhạy cảm -> nên bỏ qua cả bài. Bình luận dính -> chỉ bỏ bình luận đó (giữ nguyên chữ các bình luận khác).
    """
    main = data.get("main") or {}
    bad = hits(main.get("text", ""))
    replies = [r for r in data.get("replies") or [] if not hits(r.get("text", ""))]
    return bad, {**data, "replies": replies, "dropped_replies": len(data.get("replies") or []) - len(replies)}
