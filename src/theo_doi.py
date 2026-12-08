"""Theo dõi video đã đăng: đọc lượt xem qua API chính thức, chấm điểm chủ đề, ghi nhật ký.

Dữ liệu lưu trên máy:
    auto/video.json      mỗi video tool đã tạo: bài gốc, chủ đề, phần mấy, đăng ở đâu, bao nhiêu view
    auto/nhat-ky.jsonl   nhật ký sự kiện (tạo video, đăng, lỗi, bỏ qua...) để làm báo cáo cuối ngày
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "auto" / "video.json"
LOG = ROOT / "auto" / "nhat-ky.jsonl"


def num(v, d: int = 0) -> int:
    try:
        return int(float(str(v).replace(",", "").replace(".", "").strip()))
    except (TypeError, ValueError):
        return d


# ---------- nhật ký ----------

def log(kind: str, **data):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    rec = {"t": time.time(), "kind": kind, **data}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def events_since(ts: float) -> list[dict]:
    if not LOG.exists():
        return []
    out = []
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("t", 0) >= ts:
            out.append(e)
    return out


# ---------- danh sách video ----------

def load() -> list[dict]:
    if not DB.exists():
        return []
    try:
        return json.loads(DB.read_text(encoding="utf-8"))
    except ValueError:
        return []


def save(db: list[dict]):
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(DB)


def find(db: list[dict], vid: str) -> dict | None:
    return next((r for r in db if r["id"] == vid), None)


def add(db: list[dict], **rec) -> dict:
    rec.setdefault("created", time.time())
    rec.setdefault("posts", {})
    rec.setdefault("part", 1)
    db.append(rec)
    return rec


def best_views(rec: dict) -> int:
    return max([p.get("views", 0) for p in (rec.get("posts") or {}).values()] or [0])


def reply_key(handle: str, text: str) -> str:
    return (handle or "").lower() + "|" + re.sub(r"\s+", " ", text or "").strip().lower()[:80]


# ---------- đọc lượt xem ----------

def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", (s or "").lower()).strip()


def update_views(db: list[dict], min_age_h: float = 24, every_h: float = 12) -> list[str]:
    """Cập nhật view cho video đã đăng ít nhất min_age_h giờ. Trả về các dòng ghi chú (lỗi nếu có)."""
    import publish

    now = time.time()
    notes: list[str] = []
    todo: dict[str, list[tuple[dict, dict]]] = {}
    for rec in db:
        for target, p in (rec.get("posts") or {}).items():
            if now - p.get("at", now) < min_age_h * 3600:
                continue
            if now - p.get("checked", 0) < every_h * 3600:
                continue
            todo.setdefault(target, []).append((rec, p))
    for target, items in todo.items():
        name, acc = publish.split_target(target)
        try:
            mod = publish.get(name)
        except KeyError:
            continue
        if publish.missing_secrets(mod, acc):
            continue
        try:
            if name == "tiktok":
                vids = mod.my_videos(acc)
                by_id = {v["id"]: v for v in vids}
                for rec, p in items:
                    v = by_id.get(p.get("id") or "")
                    if not v:  # đăng qua hộp thư: tìm video có chú thích giống, đăng sau thời điểm gửi
                        cap = _norm(rec.get("caption", ""))[:25]
                        v = next((x for x in vids if len(cap) >= 8
                                  and _norm(x.get("video_description") or x.get("title"))[:25] == cap
                                  and x.get("create_time", 0) >= p.get("at", 0) - 3600), None)
                        if v:
                            p["id"] = v["id"]
                            p["url"] = v.get("share_url", "")
                    if v:
                        p["views"] = int(v.get("view_count") or 0)
                    p["checked"] = now
            else:
                got = mod.views([p.get("id", "") for _, p in items], acc)
                for _, p in items:
                    if p.get("id") in got:
                        p["views"] = got[p["id"]]
                    p["checked"] = now
        except Exception as e:  # noqa: BLE001
            notes.append(f"⚠️ {publish.label(target)}: {e}")
    save(db)
    return notes


# ---------- chấm điểm chủ đề ----------

def topic_stats(db: list[dict], days: float = 30) -> dict[str, dict]:
    now = time.time()
    st: dict[str, dict] = {}
    for rec in db:
        t = (rec.get("topic") or "").strip().lower()
        if not t or rec.get("part", 1) > 1 or now - rec.get("created", now) > days * 86400:
            continue
        if not any(p.get("checked") for p in (rec.get("posts") or {}).values()):
            continue
        s = st.setdefault(t, {"n": 0, "views": 0})
        s["n"] += 1
        s["views"] += best_views(rec)
    for s in st.values():
        s["avg"] = s["views"] / s["n"]
    return st


def topic_rules(db: list[dict], cfg: dict) -> tuple[set[str], dict[str, float]]:
    """(chủ đề bị loại, hệ số ưu tiên từng chủ đề) theo view thực tế."""
    st = topic_stats(db)
    min_n = max(1, num(cfg.get("chu_de_xet_sau"), 2))
    low = num(cfg.get("nguong_it_view"), 500)
    blocked, weight = set(), {}
    all_avg = [s["avg"] for s in st.values()]
    mean = sum(all_avg) / len(all_avg) if all_avg else 0
    for t, s in st.items():
        if s["n"] >= min_n and s["avg"] < low:
            blocked.add(t)
        elif mean > 0:
            weight[t] = max(0.5, min(2.0, s["avg"] / mean))
    return blocked, weight


def apply_topic_rules(cands: list[dict], db: list[dict], cfg: dict) -> tuple[list[dict], list[str]]:
    blocked, weight = topic_rules(db, cfg)
    out, dropped = [], set()
    for c in cands:
        t = (c.get("topic") or "").strip().lower()
        if t and t in blocked:
            dropped.add(t)
            continue
        if t in weight:
            c["score"] = c.get("score", 0) * weight[t]
        out.append(c)
    out.sort(key=lambda c: c.get("score", 0), reverse=True)
    return out, sorted(dropped)


# ---------- phần tiếp theo cho video viral ----------

def need_next_part(db: list[dict], cfg: dict) -> list[dict]:
    """Video đủ ngưỡng viral mà chưa có phần sau (tối đa so_phan_toi_da phần)."""
    viral = num(cfg.get("nguong_viral"), 10000)
    max_part = max(1, num(cfg.get("so_phan_toi_da"), 3))
    have_child = {r.get("parent") for r in db if r.get("parent")}
    out = [r for r in db if r.get("part", 1) < max_part and r["id"] not in have_child
           and not r.get("no_more") and best_views(r) >= viral]
    out.sort(key=best_views, reverse=True)
    return out
