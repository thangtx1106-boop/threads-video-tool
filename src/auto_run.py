"""Chạy tự động: tìm bài Threads hot -> tạo video -> (duyệt qua Telegram) -> đăng TikTok / YouTube.

Mỗi lần chạy còn: đọc view các video đã đăng hơn 24 giờ, làm Phần 2/3 cho video vượt ngưỡng viral,
giảm ưu tiên / loại chủ đề ít view, bỏ qua bài có từ nhạy cảm, đăng chéo video viral.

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
import time
import traceback
from pathlib import Path

try:  # dùng chứng chỉ của Windows (máy có phần mềm diệt virus/proxy kiểm tra HTTPS vẫn kết nối được)
    import truststore

    truststore.inject_into_ssl()
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".venv" / "ms-playwright"))  # trình duyệt nằm trong thư mục tool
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


def hashtag(text: str) -> str:
    """'Chuyện ma' -> '#chuyenma'."""
    import unicodedata

    t = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^0-9A-Za-z]+", "", t).lower()
    return "#" + t if t else ""


def make_meta(data: dict, cfg: dict, topic: str = "") -> dict:
    m = data["main"]
    first = re.sub(r"\s+", " ", m["text"]).strip()
    short = first if len(first) <= 90 else first[:87].rsplit(" ", 1)[0] + "..."
    tag = hashtag(topic)
    fill = lambda t: re.sub(r"\s{2,}", " ", t.replace("{noi_dung}", short).replace("{tac_gia}", "@" + m["handle"])
                            .replace("{chu_de}", tag)).strip()
    caption = fill(cfg.get("chu_thich") or "{noi_dung} #threads")
    yt = fill(cfg.get("tieu_de_youtube") or "{noi_dung} #shorts")
    if tag and yes(cfg.get("hashtag_chu_de", "yes")) and tag.lower() not in caption.lower():
        caption = f"{caption} {tag}"  # thêm hashtag theo chủ đề của bài (vd #chuyenma)
    tags = list(dict.fromkeys(t.lstrip("#") for t in re.findall(r"#[\w]+", caption + " " + yt)))
    return {"caption": caption, "yt_title": yt, "tags": tags}


def progress(a: float, b: float, text: str):
    """Dòng tiến độ cho thanh tiến độ trên Studio: '@@ <từ %> <đến %> <việc đang làm>'."""
    print(f"@@ {a:.0f} {b:.0f} {text}", flush=True)


def summary(lines: list[str]):
    text = "\n".join(lines) + "\n"
    print(text)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)


def script_preview(data: dict, meta: dict, extra: list[str] | None = None) -> str:
    m = data["main"]
    out = [f"@{m['handle']}: {m['text'][:350]}"]
    for r in (data.get("replies") or [])[:8]:
        out.append(f"  • @{r['handle']}: {r['text'][:110]}")
    out += extra or []
    out.append(f"\nChú thích: {meta['caption']}")
    return "\n".join(out)


def make_part(parent: dict, db: list[dict], cfg: dict, lines: list[str]):
    """Chuẩn bị Phần tiếp theo cho video viral. Trả về (data, script, phần) hoặc None."""
    import ai_viet
    import nhay_cam
    import theo_doi
    import threads_fetch
    from make_video import Post

    part = parent.get("part", 1) + 1
    lines.append(f"\n### 🔥 Phần {part} cho video viral ({theo_doi.best_views(parent):,} view) {parent.get('url', '')}")
    try:
        data = threads_fetch.fetch(parent["url"])
    except Exception as e:  # noqa: BLE001
        lines.append(f"- ❌ Không lấy lại được bài gốc: {e}")
        return None
    if not data.get("main"):
        lines.append("- ❌ Không đọc được bài gốc.")
        return None
    bad, data = nhay_cam.check_post(data)
    if bad:
        parent["no_more"] = True
        lines.append(f"- ⏭ Bài gốc giờ có từ nhạy cảm ({', '.join(bad)}), không làm phần tiếp.")
        return None
    used = set()
    for r in db:
        if r.get("code") == parent.get("code"):
            used |= set(r.get("used") or [])
    fresh = [r for r in data.get("replies") or [] if theo_doi.reply_key(r["handle"], r["text"]) not in used]
    fresh.sort(key=lambda r: theo_doi.num(r.get("likes")), reverse=True)
    top = max(3, as_int(cfg.get("top"), 8))
    mode = ""
    if len(fresh) >= 3:
        data = {**data, "replies": fresh[:top]}
        sc = build_script(data, cfg)
        mode = f"{len(data['replies'])} bình luận mới của bài gốc"
    elif yes(cfg.get("ai_viet_tiep", "yes")) and ai_viet.ready():
        try:
            paras = ai_viet.write_next(data["main"], data.get("replies") or [], part, model=cfg.get("ai_model", ""))
        except Exception as e:  # noqa: BLE001
            lines.append(f"- ❌ AI viết tiếp lỗi: {e}")
            theo_doi.log("error", id=parent["id"], where="ai", msg=str(e)[:300])
            return None
        paras = [p for p in paras if not nhay_cam.hits(p)]
        if len(paras) < 2:
            lines.append("- ⏭ AI không viết được nội dung phù hợp.")
            return None
        data = {**data, "replies": []}
        sc = build_script(data, cfg)
        sc.top, sc.order = "0", "original"
        who = (cfg.get("ten_kenh") or "kenh.cua.toi").lstrip("@")
        for ptxt in paras:
            sc.posts.append(Post(handle=who, text=ptxt))
        mode = f"AI viết tiếp {len(paras)} đoạn (lời của kênh @{who})"
    else:
        parent["no_more"] = True
        lines.append("- ⏭ Hết bình luận mới, và chưa bật AI viết tiếp (cần khóa Claude: ket-noi.bat claude).")
        return None
    sc.posts[0].speak = f"Phần {part}. " + sc.posts[0].text
    lines.append(f"- Nội dung: {mode}")
    data["mode"] = mode
    return data, sc, part


def handle_answers(answers: dict[str, str], db: list[dict], cfg: dict, lines: list[str], tg: bool) -> bool:
    """Đăng các video bạn đã bấm ✅ trên Telegram; bỏ các video bấm ❌. Trả về True nếu có lỗi."""
    import telegram
    import theo_doi
    from dang import post_to

    failed = False
    pend = telegram.load_pending()
    for key, act in answers.items():
        it = pend.pop(key, None)
        if not it:
            continue
        rec = theo_doi.find(db, it["rec"])
        if act == "ok" and rec:
            lines.append(f"\n### ✅ Đã duyệt: {it['meta']['caption'][:60]}")
            out_lines: list[str] = []
            failed |= post_to(it["targets"], Path(it["video"]), it["meta"], cfg, rec, out_lines)
            lines.extend(out_lines)
            if tg and out_lines:
                try:
                    telegram.send("\n".join(out_lines))
                except Exception:
                    pass
            theo_doi.log("approved", id=it["rec"])
        else:
            theo_doi.log("rejected", id=it["rec"])
            lines.append(f"\n### ❌ Đã bỏ (không đăng): {it['meta']['caption'][:60]}")
    telegram.save_pending(pend)
    theo_doi.save(db)
    return failed


def listen(minutes: int) -> int:
    """Nghe nút duyệt / lệnh Telegram trong N phút, đăng ngay video được duyệt."""
    import bao_cao
    import telegram
    import theo_doi

    load_keys()
    cfg = load_config()
    if not telegram.ready():
        print("Chưa kết nối Telegram: chạy ket-noi.bat, chọn Telegram.")
        return 1
    db = theo_doi.load()
    end = time.time() + minutes * 60
    print(f"Đang nghe Telegram trong {minutes} phút (Ctrl+C để dừng)...")
    failed = False
    while time.time() < end:
        lines: list[str] = []
        ans = telegram.poll(int(end - time.time()), on_command=lambda c: bao_cao.command(c, cfg))
        failed |= handle_answers(ans, db, cfg, lines, True)
        if lines:
            print("\n".join(lines))
    return 1 if failed else 0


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
    if a.scheduled:  # đọc nút bật/tắt bấm trên Telegram từ lúc tool nghỉ, trước khi xét bat
        try:
            import bao_cao
            import telegram

            if telegram.ready() and yes(cfg.get("telegram", "yes")):
                ans = telegram.poll(0, on_command=lambda c: bao_cao.command(c, cfg))
                if ans:
                    handle_answers(ans, __import__("theo_doi").load(), cfg, [], True)
        except Exception as e:  # noqa: BLE001
            print(f"[!] Telegram: {e}")
    if a.scheduled and not yes(cfg.get("bat", "yes")):
        summary(["## ⏸ Đang tắt chạy tự động (bat: no trong auto/cau-hinh.txt)"])
        return 0

    import bao_cao
    import dang_cheo
    import nhay_cam
    import publish
    import telegram
    import theo_doi
    import threads_fetch
    from dang import post_to
    from make_video import build_video

    accounts = as_list(a.accounts if a.accounts is not None else cfg.get("tai_khoan", ""))
    topics = as_list(a.topics if a.topics is not None else cfg.get("chu_de", ""))
    per_run = max(1, as_int(cfg.get("so_video_moi_lan"), 1))
    min_c = as_int(cfg.get("binh_luan_toi_thieu"), 5)
    platforms = [] if a.dry_run else [t for t in (x.strip() for x in cfg.get("dang_len", "").split(",")) if t]
    tg = telegram.ready() and yes(cfg.get("telegram", "yes"))
    approve = tg and yes(cfg.get("duyet_qua_telegram", "no")) and bool(platforms)
    done = load_done()
    db = theo_doi.load()
    lines = ["## 🤖 Chạy tự động"]
    failed = False

    def publish_pending(answers: dict[str, str]):
        nonlocal failed
        failed |= handle_answers(answers, db, cfg, lines, tg)

    # 0) nút duyệt đã bấm từ lần trước, lệnh Telegram, view sau 24h, đăng chéo
    if tg:
        try:
            publish_pending(telegram.poll(0, on_command=lambda c: bao_cao.command(c, cfg)))
        except Exception as e:  # noqa: BLE001
            lines.append(f"⚠️ Telegram: {e}")
    if not a.url:
        notes = theo_doi.update_views(db, min_age_h=as_int(cfg.get("xem_view_sau_gio"), 24))
        lines += notes
        if not a.dry_run:
            failed |= dang_cheo.run(db, cfg, lines)

    # 1) việc cần làm: phần tiếp cho video viral trước, rồi bài hot mới
    progress(2, 15, "Đang tìm bài hot trên Threads..." if not a.url else "Chuẩn bị bài từ link...")
    jobs: list[dict] = []
    if not a.url and yes(cfg.get("lam_phan_tiep", "yes")):
        for parent in theo_doi.need_next_part(db, cfg)[:per_run]:
            jobs.append({"kind": "part", "parent": parent})
    if a.url:
        cands = [{"url": a.url, "code": code_of(a.url), "text": "", "likes_n": 0, "replies_n": 0}]
    elif len(jobs) < per_run:
        auto_hot = yes(cfg.get("tu_loc_hot", "yes"))
        if not accounts and not topics and not auto_hot:
            summary(lines + ["⚠️ Chưa có nguồn bài: bật `tu_loc_hot: yes` hoặc điền `tai_khoan:` / `chu_de:` trong `auto/cau-hinh.txt`."])
            return 1
        from discover import find_hot

        min_l = as_int(cfg.get("tim_toi_thieu"), 0)
        cands = find_hot(accounts, topics, 0, 0, float(as_int(cfg.get("bai_moi_trong_gio"), 72)), skip=done,
                         auto_hot=auto_hot, vi_only=yes(cfg.get("chi_tieng_viet", "yes")))
        cands = [c for c in cands if not nhay_cam.hits(c.get("text", ""))]  # lọc sớm theo đoạn bài đã thấy
        strict = [c for c in cands if c["likes_n"] >= min_l and c.get("replies_n", 0) >= min_c]
        if not strict:  # không bài nào đạt chuẩn: nới một nửa để vẫn có video
            strict = [c for c in cands if c["likes_n"] >= min_l // 2 and c.get("replies_n", 0) >= max(3, min_c // 2)]
            if strict:
                lines.append("(Không bài nào đạt đủ chuẩn, đã hạ một nửa điều kiện tim/bình luận.)")
        cands, dropped = theo_doi.apply_topic_rules(strict, db, cfg)
        if dropped:
            lines.append(f"(Bỏ các chủ đề ít view: {', '.join(dropped)})")
        lines.append(f"Tìm thấy **{len(cands)}** bài đạt điều kiện (chưa làm).")
        for c in cands[:5]:
            tp = f" 🔥{c['topic']}" if c.get("topic") else ""
            lines.append(f"- ♥{c['likes_n']} 💬{c.get('replies_n', 0)}{tp} [{c['text'][:60]}]({c['url']})")
    else:
        cands = []
    jobs += [{"kind": "new", "cand": c} for c in cands]
    if not jobs:
        summary(lines + ["", "Không có bài mới đủ hot. Có thể hạ `tim_toi_thieu` hoặc thêm tài khoản."])
        return 0

    # 2) tạo video + duyệt / đăng
    slot = 80 / max(1, min(per_run, len(jobs)))
    made = 0
    OUT.mkdir(exist_ok=True)
    results = []
    asked = []
    for job in jobs:
        if made >= per_run:
            break
        base = 15 + made * slot
        progress(base, base + slot * 0.15, f"Video {made + 1}/{min(per_run, len(jobs))}: đang lấy bài và bình luận...")
        if job["kind"] == "part":
            parent = job["parent"]
            got = make_part(parent, db, cfg, lines)
            theo_doi.save(db)
            if not got:
                continue
            data, sc, part = got
            code, url, topic = parent["code"], parent["url"], parent.get("topic", "")
            rid = f"{code}-p{part}"
        else:
            c = job["cand"]
            code, url, topic, part = c["code"], c["url"], c.get("topic", ""), 1
            rid = code
            lines.append(f"\n### Bài {url}")
            try:
                data = threads_fetch.fetch(url)
            except Exception as e:  # noqa: BLE001
                lines.append(f"- ❌ Không lấy được bài: {e}")
                continue
            if not data.get("main"):
                lines.append("- ❌ Không đọc được nội dung bài, bỏ qua.")
                continue
            bad, data = nhay_cam.check_post(data)
            if bad:
                lines.append(f"- ⏭ Bài có từ nhạy cảm ({', '.join(bad)}), bỏ qua không làm.")
                theo_doi.log("skip_sensitive", url=url, words=bad)
                mark_done(code, "bo-qua-nhay-cam")
                continue
            if data.get("dropped_replies"):
                lines.append(f"- Bỏ {data['dropped_replies']} bình luận có từ nhạy cảm.")
            if not a.url and len(data.get("replies") or []) < min(min_c, 3):
                lines.append(f"- ⏭ Chỉ lấy được {len(data.get('replies') or [])} bình luận, bỏ qua.")
                continue
            sc = build_script(data, cfg)
        out = OUT / f"{rid}.mp4"
        progress(base + slot * 0.15, base + slot * 0.85, f"Video {made + 1}: đang đọc giọng và ghép video...")
        try:
            build_video(sc, out)
        except BaseException as e:  # noqa: BLE001  (make_video dùng SystemExit khi lỗi)
            traceback.print_exc()
            lines.append(f"- ❌ Tạo video lỗi: {e}")
            theo_doi.log("error", id=rid, where="render", msg=str(e)[:300])
            failed = True
            continue
        made += 1
        meta = make_meta(data, cfg, topic)
        if part > 1:
            meta["caption"] = f"[Phần {part}] {meta['caption']}"
            meta["yt_title"] = f"Phần {part}: {meta['yt_title']}"
        rec = theo_doi.find(db, rid) or theo_doi.add(db, id=rid, code=code, url=url, topic=topic, part=part,
                                                     parent=job["parent"]["id"] if part > 1 else "")
        rec.update(video=str(out), caption=meta["caption"], yt_title=meta["yt_title"], tags=meta["tags"],
                   author=data["main"]["handle"],
                   used=[theo_doi.reply_key(r["handle"], r["text"]) for r in data.get("replies") or []])
        theo_doi.log("made", id=rid, part=part, topic=topic)
        lines.append(f"- ✅ Đã tạo video `{out.name}` ({len(data.get('replies') or [])} bình luận)")
        lines.append(f"- Chú thích: {meta['caption']}")
        notes = []
        progress(base + slot * 0.85, base + slot, f"Video {made + 1}: đang đăng / gửi duyệt...")
        if approve:
            extra = [f"(Phần {part}: {data.get('mode', '')})"] if part > 1 else []
            try:
                key = telegram.ask_approval({"rec": rid, "video": str(out), "meta": meta, "targets": platforms},
                                            script_preview(data, meta, extra))
                asked.append(key)
                lines.append("- ⏳ Đã gửi Telegram, chờ bạn bấm duyệt.")
                notes.append("cho-duyet")
            except Exception as e:  # noqa: BLE001
                lines.append(f"- ❌ Không gửi được Telegram để duyệt ({e}), không đăng.")
                failed = True
        elif platforms:
            failed |= post_to(platforms, out, meta, cfg, rec, lines)
            notes += [k for k in rec.get("posts", {})]
        if tg and not approve and yes(cfg.get("gui_video_tele", "yes")):
            posts = rec.get("posts", {})
            status = ("Đã đăng: " + ", ".join(f"{k} {v.get('url', '') if isinstance(v, dict) else v}"
                                               for k, v in posts.items())) if posts else "Chưa đăng lên mạng xã hội."
            try:
                telegram.share_video(out, f"{meta['caption']}\n\n{status}")
                lines.append("- 📨 Đã gửi video về Telegram.")
            except Exception as e:  # noqa: BLE001
                lines.append(f"- ⚠️ Không gửi được video về Telegram: {e}")
        if a.dry_run:
            notes.append("thu-khong-dang")
        if part == 1:
            mark_done(code, " ".join(notes) or "chi-tao-video")
        theo_doi.save(db)
        results.append({"id": rid, "url": url, "video": str(out), "notes": notes})
    if made == 0:
        lines.append("\nKhông tạo được video nào lần này.")

    # 3) chờ bạn bấm duyệt (tối đa cho_duyet_phut); chưa bấm thì lần chạy sau xử lý tiếp
    if asked:
        progress(96, 99, "Đang chờ bạn bấm duyệt trên Telegram...")
        wait = as_int(cfg.get("cho_duyet_phut"), 20) * 60
        print(f"[i] Đang chờ duyệt trên Telegram (tối đa {wait // 60} phút)...")
        end = time.time() + wait
        while asked and time.time() < end:
            try:
                ans = telegram.poll(int(end - time.time()), on_command=lambda c: bao_cao.command(c, cfg))
            except Exception as e:  # noqa: BLE001
                lines.append(f"⚠️ Telegram: {e}")
                break
            publish_pending(ans)
            asked = [k for k in asked if k not in ans]
        if asked:
            lines.append(f"\n⏳ Còn {len(asked)} video chưa duyệt: bấm nút trên Telegram, lần chạy sau tool sẽ đăng.")

    progress(100, 100, f"Xong: {made} video")
    (OUT / "ket-qua.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    summary(lines)
    if failed and tg and yes(cfg.get("bao_loi_ngay", "yes")):
        try:
            errs = [l for l in lines if "❌" in l or "⚠️" in l]
            telegram.send("⚠️ Lần chạy tự động có lỗi:\n" + "\n".join(errs[-10:]))
        except Exception:
            pass
    return 1 if failed else 0


def _use_venv():
    """Chạy bằng Python của máy (thiếu thư viện) thì tự chuyển sang Python riêng của tool trong .venv."""
    venv = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if venv.exists() and Path(sys.prefix).resolve() != (ROOT / ".venv").resolve() and not os.environ.get("TVT_IN_VENV"):
        import subprocess

        env = {**os.environ, "TVT_IN_VENV": "1", "PYTHONIOENCODING": "utf-8"}
        sys.exit(subprocess.call([str(venv), str(Path(__file__).resolve()), *sys.argv[1:]], env=env))


if __name__ == "__main__":
    _use_venv()
    sys.exit(main())
