"""Đăng chéo video của chính bạn giữa TikTok và YouTube Shorts (qua API chính thức).

1. Video tool đã làm, đạt `nguong_dang_cheo` view ở một nơi -> đăng thêm lên các nơi trong `dang_cheo_len` chưa có.
2. Video cũ của bạn: thả file gốc (.mp4) vào thư mục `dang-cheo`, có thể kèm file .txt cùng tên chứa chú thích.
   Tool đăng file đó lên `dang_cheo_len`, xong chuyển sang `dang-cheo/da-dang`.
   (API của TikTok/YouTube không cho tải video đã đăng về, nên video cũ cần file gốc trên máy.)
"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

import publish
import theo_doi
from dang import post_to

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "dang-cheo"
EXTS = {".mp4", ".mov", ".m4v", ".webm"}


def _list(v: str) -> list[str]:
    return [x.strip() for x in (v or "").split(",") if x.strip()]


def _yes(v) -> bool:
    return str(v or "").strip().lower() in ("yes", "y", "1", "co", "có", "on", "bat", "bật", "true")


def run(db: list[dict], cfg: dict, lines: list[str]) -> bool:
    targets = _list(cfg.get("dang_cheo_len", ""))
    if not _yes(cfg.get("dang_cheo", "no")) or not targets:
        return False
    thr = theo_doi.num(cfg.get("nguong_dang_cheo"), 5000)
    limit = max(1, theo_doi.num(cfg.get("dang_cheo_moi_lan"), 2))
    done, failed = 0, False
    head = ["", "### 🔁 Đăng chéo"]

    # 1) video tool đã làm, đang viral ở một nơi
    for rec in sorted(db, key=theo_doi.best_views, reverse=True):
        if done >= limit or theo_doi.best_views(rec) < thr:
            break
        video = Path(rec.get("video", ""))
        todo = [t for t in targets if publish.target_key(t) not in (rec.get("posts") or {})]
        if not todo or not video.exists():
            continue
        head.append(f"- {rec.get('caption', '')[:60]} ({theo_doi.best_views(rec):,} view)")
        meta = {"caption": rec.get("caption", ""), "yt_title": rec.get("yt_title") or rec.get("caption", ""),
                "tags": rec.get("tags") or []}
        failed |= post_to(todo, video, meta, cfg, rec, head)
        theo_doi.log("crosspost", id=rec["id"], targets=todo)
        done += 1

    # 2) file gốc người dùng thả vào thư mục dang-cheo
    FOLDER.mkdir(exist_ok=True)
    for f in sorted(FOLDER.iterdir()):
        if done >= limit:
            break
        if f.suffix.lower() not in EXTS or not f.is_file():
            continue
        rid = "file:" + f.name
        rec = theo_doi.find(db, rid) or theo_doi.add(db, id=rid, code="", url="", topic="", video=str(f), part=1)
        side = f.with_suffix(".txt")
        cap = side.read_text(encoding="utf-8").strip() if side.exists() else re.sub(r"[_-]+", " ", f.stem)
        rec["caption"] = cap
        tags = [t.lstrip("#") for t in re.findall(r"#\w+", cap)]
        title = re.sub(r"\s+", " ", cap.split("\n")[0])[:95]
        meta = {"caption": cap, "yt_title": title if "#shorts" in title.lower() else (title[:86] + " #shorts"),
                "tags": tags}
        head.append(f"- File `{f.name}`")
        bad = post_to(targets, f, meta, cfg, rec, head)
        failed |= bad
        if not bad:
            dest = FOLDER / "da-dang"
            dest.mkdir(exist_ok=True)
            moved = dest / f.name
            shutil.move(str(f), moved)
            if side.exists():
                shutil.move(str(side), dest / side.name)
            rec["video"] = str(moved)
        theo_doi.log("crosspost", id=rid, targets=targets)
        done += 1
    theo_doi.save(db)
    if len(head) > 2:
        lines += head
    return failed


def old_viral_tiktok(db: list[dict], cfg: dict) -> list[dict]:
    """Video TikTok của bạn (không do tool làm) đạt ngưỡng view: gợi ý thả file gốc vào dang-cheo."""
    thr = theo_doi.num(cfg.get("nguong_dang_cheo"), 5000)
    known = {p.get("id") for r in db for p in (r.get("posts") or {}).values() if p.get("id")}
    accs = {publish.split_target(t)[1] for t in _list(cfg.get("dang_len", "")) + _list(cfg.get("dang_cheo_len", ""))
            if publish.split_target(t)[0] == "tiktok"} or {""}
    out = []
    mod = publish.get("tiktok")
    for acc in accs:
        if publish.missing_secrets(mod, acc):
            continue
        try:
            for v in mod.my_videos(acc):
                if int(v.get("view_count") or 0) >= thr and v.get("id") not in known:
                    out.append({**v, "acc": acc})
        except Exception as e:  # noqa: BLE001
            print(f"[!] TikTok {acc}: {e}")
    out.sort(key=lambda v: -int(v.get("view_count") or 0))
    return out[:5]
