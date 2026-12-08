"""Chạy tự động: tìm bài Threads hot -> tạo video -> đăng TikTok / YouTube.

    python src/auto_run.py                   # theo auto/cau-hinh.txt
    python src/auto_run.py --dry-run         # chỉ tạo video, không đăng
    python src/auto_run.py --url <link>      # làm đúng một bài
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
CONFIG = ROOT / "auto" / "cau-hinh.txt"
CONFIG_SAMPLE = ROOT / "auto" / "cau-hinh-mau.txt"
DONE = ROOT / "auto" / "da-lam.txt"
KEYS = ROOT / "auto" / "khoa.env"  # khóa TikTok/YouTube lưu trên máy (tools/ket_noi.py ghi vào)


def load_keys(path: Path = KEYS):
    """Nạp khóa từ auto/khoa.env vào biến môi trường (không ghi đè biến đã có)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def save_key(name: str, value: str, path: Path = KEYS):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [l for l in lines if not l.startswith(name + "=")] + [f"{name}={value}"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[name] = value
OUT = ROOT / "out"

VIDEO_KEYS = ("voice", "rate", "theme", "background", "music", "top", "order", "card_y", "card_size",
              "hide_names", "alt_voice", "music_volume", "transition", "meme", "meme_every")


def load_config(path: Path = CONFIG) -> dict:
    if path == CONFIG and not path.exists() and CONFIG_SAMPLE.exists():
        import shutil

        shutil.copy(CONFIG_SAMPLE, path)  # lần đầu: tạo cấu hình từ file mẫu
    cfg = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("#") or ":" not in line:
                continue
            k, v = line.split(":", 1)
            v = re.sub(r"\s{2,}#.*$", "", v).strip()  # ghi chú cuối dòng: cách ít nhất 2 dấu cách trước #
            cfg[k.strip().lower()] = v
    return cfg


def as_list(v: str) -> list[str]:
    return [x.strip().lstrip("@") for x in (v or "").split(",") if x.strip()]


def yes(v) -> bool:
    return str(v or "").strip().lower() in ("yes", "y", "1", "co", "có", "on", "bat", "bật", "true")


def as_int(v, d: int) -> int:
    try:
        return int(float(str(v).replace(",", "").strip()))
    except (TypeError, ValueError):
        return d


def load_done() -> set[str]:
    if not DONE.exists():
        return set()
    return {l.split()[0] for l in DONE.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}


def mark_done(code: str, note: str):
    import time

    with DONE.open("a", encoding="utf-8") as f:
        f.write(f"{code}  {time.strftime('%Y-%m-%d %H:%M')}  {note}\n")


def code_of(url: str) -> str:
    m = re.search(r"/post/([\w-]+)", url)
    return m.group(1) if m else re.sub(r"\W+", "-", url)[-40:]


def build_script(data: dict, cfg: dict):
    from make_video import Post, Script

    sc = Script()
    for k in VIDEO_KEYS:
        if cfg.get(k):
            setattr(sc, k, cfg[k])
    m = data["main"]
    sc.posts.append(Post(handle=m["handle"], text=m["text"], likes=m.get("likes", ""), replies=m.get("replies", ""),
                         time=m.get("time", ""), verified=bool(m.get("verified"))))
    for r in data.get("replies") or []:
        if r.get("text"):
            sc.posts.append(Post(handle=r["handle"], text=r["text"], likes=r.get("likes", ""), time=r.get("time", ""),
                                 verified=bool(r.get("verified"))))
    return sc


def make_meta(data: dict, cfg: dict) -> dict:
    m = data["main"]
    first = re.sub(r"\s+", " ", m["text"]).strip()
    short = first if len(first) <= 90 else first[:87].rsplit(" ", 1)[0] + "..."
    fill = lambda t: t.replace("{noi_dung}", short).replace("{tac_gia}", "@" + m["handle"]).strip()
    caption = fill(cfg.get("chu_thich") or "{noi_dung} #threads")
    yt = fill(cfg.get("tieu_de_youtube") or "{noi_dung} #shorts")
    tags = [t.lstrip("#") for t in re.findall(r"#[\w]+", caption + " " + yt)]
    return {"caption": caption, "yt_title": yt, "tags": tags}


def summary(lines: list[str]):
    text = "\n".join(lines) + "\n"
    print(text)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="chỉ tạo video, không đăng")
    ap.add_argument("--url", help="làm đúng bài này (bỏ qua bước tìm bài)")
    ap.add_argument("--accounts", help="ghi đè tai_khoan trong cấu hình")
    ap.add_argument("--topics", help="ghi đè chu_de trong cấu hình")
    ap.add_argument("--scheduled", action="store_true", help="đang chạy theo lịch (tôn trọng bat: no)")
    a = ap.parse_args()

    load_keys()
    cfg = load_config()
    if a.scheduled and not yes(cfg.get("bat", "yes")):
        summary(["## ⏸ Đang tắt chạy tự động (bat: no trong auto/cau-hinh.txt)"])
        return 0
    accounts = as_list(a.accounts if a.accounts is not None else cfg.get("tai_khoan", ""))
    topics = as_list(a.topics if a.topics is not None else cfg.get("chu_de", ""))
    per_run = max(1, as_int(cfg.get("so_video_moi_lan"), 1))
    min_c = as_int(cfg.get("binh_luan_toi_thieu"), 5)
    done = load_done()
    lines = ["## 🤖 Chạy tự động"]

    # 1) tìm bài
    if a.url:
        cands = [{"url": a.url, "code": code_of(a.url), "text": "", "likes_n": 0, "replies_n": 0}]
    else:
        auto_hot = yes(cfg.get("tu_loc_hot", "yes"))
        if not accounts and not topics and not auto_hot:
            summary(lines + ["⚠️ Chưa có nguồn bài: bật `tu_loc_hot: yes` hoặc điền `tai_khoan:` / `chu_de:` trong `auto/cau-hinh.txt`."])
            return 1
        from discover import find_hot

        min_l = as_int(cfg.get("tim_toi_thieu"), 0)
        cands = find_hot(accounts, topics, 0, 0, float(as_int(cfg.get("bai_moi_trong_gio"), 72)), skip=done,
                         auto_hot=auto_hot, vi_only=yes(cfg.get("chi_tieng_viet", "yes")))
        strict = [c for c in cands if c["likes_n"] >= min_l and c.get("replies_n", 0) >= min_c]
        if not strict:  # không bài nào đạt chuẩn: nới một nửa để vẫn có video
            strict = [c for c in cands if c["likes_n"] >= min_l // 2 and c.get("replies_n", 0) >= max(3, min_c // 2)]
            if strict:
                lines.append("(Không bài nào đạt đủ chuẩn, đã hạ một nửa điều kiện tim/bình luận.)")
        cands = strict
        lines.append(f"Tìm thấy **{len(cands)}** bài đạt điều kiện (chưa làm).")
        for c in cands[:5]:
            tp = f" 🔥{c['topic']}" if c.get("topic") else ""
            lines.append(f"- ♥{c['likes_n']} 💬{c.get('replies_n', 0)}{tp} [{c['text'][:60]}]({c['url']})")
        if not cands:
            summary(lines + ["", "Không có bài mới đủ hot. Có thể hạ `tim_toi_thieu` hoặc thêm tài khoản."])
            return 0

    # 2) tạo video + đăng
    import publish
    import threads_fetch
    from make_video import build_video

    platforms = [] if a.dry_run else as_list(cfg.get("dang_len", ""))
    made, failed = 0, False
    OUT.mkdir(exist_ok=True)
    results = []
    for c in cands:
        if made >= per_run:
            break
        code = c["code"]
        lines.append(f"\n### Bài {c['url']}")
        try:
            data = threads_fetch.fetch(c["url"])
        except Exception as e:  # noqa: BLE001
            lines.append(f"- ❌ Không lấy được bài: {e}")
            continue
        if not data.get("main"):
            lines.append("- ❌ Không đọc được nội dung bài, bỏ qua.")
            continue
        if not a.url and len(data.get("replies") or []) < min(min_c, 3):
            lines.append(f"- ⏭ Chỉ lấy được {len(data.get('replies') or [])} bình luận, bỏ qua.")
            continue
        out = OUT / f"{code}.mp4"
        try:
            build_video(build_script(data, cfg), out)
        except BaseException as e:  # noqa: BLE001  (make_video dùng SystemExit khi lỗi)
            traceback.print_exc()
            lines.append(f"- ❌ Tạo video lỗi: {e}")
            failed = True
            continue
        made += 1
        meta = make_meta(data, cfg)
        lines.append(f"- ✅ Đã tạo video `{out.name}` ({len(data.get('replies') or [])} bình luận lấy được)")
        lines.append(f"- Chú thích: {meta['caption']}")
        notes = []
        for name in platforms:
            try:
                mod = publish.get(name)
            except KeyError:
                lines.append(f"- ⚠️ Không biết nền tảng `{name}`")
                continue
            miss = publish.missing_secrets(mod)
            if miss:
                lines.append(f"- ⏭ {mod.NAME}: chưa cài khóa ({', '.join(miss)}), không đăng.")
                notes.append(f"{name}:chua-cai-khoa")
                continue
            try:
                r = mod.publish(out, meta, cfg)
                link = f" {r['url']}" if r.get("url") else ""
                lines.append(f"- 📤 {mod.NAME}: {r['note']}{link}")
                notes.append(f"{name}:ok{link}")
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                lines.append(f"- ❌ {mod.NAME}: {e}")
                notes.append(f"{name}:loi")
                failed = True
        if a.dry_run:
            notes.append("thu-khong-dang")
        mark_done(code, " ".join(notes) or "chi-tao-video")
        results.append({"code": code, "url": c["url"], "video": str(out), "notes": notes})
    if made == 0:
        lines.append("\nKhông tạo được video nào lần này.")
    (OUT / "ket-qua.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    summary(lines)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
