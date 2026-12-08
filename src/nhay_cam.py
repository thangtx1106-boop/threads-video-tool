"""Lọc bài có từ khóa nhạy cảm: gặp là BỎ QUA bài (không làm video, không đăng).

Dùng danh sách mặc định auto/tu-nhay-cam-mau.txt CỘNG các từ bạn thêm ở auto/tu-nhay-cam.txt.
Mỗi dòng một từ/cụm từ, dòng bắt đầu bằng # là ghi chú; dòng bắt đầu bằng dấu trừ (vd "-đảng") là bỏ từ đó
khỏi danh sách mặc định. Khớp không phân biệt hoa thường, theo nguyên từ.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "auto" / "tu-nhay-cam.txt"
SAMPLE = ROOT / "auto" / "tu-nhay-cam-mau.txt"

_cache: tuple[tuple, list[tuple[str, re.Pattern]]] | None = None


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").lower()


def _read(f: Path) -> list[str]:
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        w = _norm(line.split("  #")[0]).strip()
        if w and not w.startswith("#"):
            out.append(w)
    return out


def words() -> list[tuple[str, re.Pattern]]:
    global _cache
    if not LIST.exists():
        LIST.parent.mkdir(parents=True, exist_ok=True)
        LIST.write_text("# Thêm từ nhạy cảm của bạn ở đây, mỗi dòng một từ (cộng thêm vào danh sách mặc định\n"
                        "# trong tu-nhay-cam-mau.txt). Muốn bỏ một từ mặc định, ghi dấu trừ phía trước, vd:  -đảng\n",
                        encoding="utf-8")
    mt = (LIST.stat().st_mtime, SAMPLE.stat().st_mtime if SAMPLE.exists() else 0)
    if _cache and _cache[0] == mt:
        return _cache[1]
    mine = _read(LIST)
    drop = {w[1:].strip() for w in mine if w.startswith("-")}
    ws = [w for w in dict.fromkeys(_read(SAMPLE) + [w for w in mine if not w.startswith("-")]) if w not in drop]
    out = [(w, re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, w.split())) + r"(?!\w)")) for w in ws]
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
