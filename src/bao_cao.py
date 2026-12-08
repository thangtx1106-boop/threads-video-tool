"""Báo cáo cuối ngày qua Telegram: video đã làm/đăng, lỗi, view, chủ đề, video chờ duyệt.

    python src/bao_cao.py            # đọc view mới nhất rồi gửi báo cáo (không có Telegram thì in ra màn hình)
    python src/bao_cao.py --nghe 30  # nghe lệnh / nút bấm Telegram trong 30 phút

Lệnh gửi cho bot:  /menu (nút bật/tắt)  /baocao  /tat  /bat
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def build(cfg: dict, refresh: bool = True) -> str:
    import dang_cheo
    import telegram
    import theo_doi

    db = theo_doi.load()
    notes = theo_doi.update_views(db, min_age_h=theo_doi.num(cfg.get("xem_view_sau_gio"), 24), every_h=1) \
        if refresh else []
    since = time.time() - 86400
    ev = theo_doi.events_since(since)
    cnt = lambda k: sum(1 for e in ev if e["kind"] == k)
    errs = [e for e in ev if e["kind"] == "error"]
    out = [f"📊 BÁO CÁO {time.strftime('%d/%m %H:%M')} (24 giờ qua)",
           f"🎬 Tạo video: {cnt('made')} (phần tiếp: {sum(1 for e in ev if e['kind'] == 'made' and e.get('part', 1) > 1)})",
           f"📤 Lượt đăng: {cnt('posted')}   🔁 Đăng chéo: {cnt('crosspost')}",
           f"⏭ Bỏ qua bài nhạy cảm: {cnt('skip_sensitive')}",
           f"❌ Lỗi: {len(errs)}"]
    for e in errs[-5:]:
        out.append(f"   • {e.get('where', '')}: {e.get('msg', '')[:120]}")

    recent = [r for r in db if time.time() - r.get("created", 0) < 7 * 86400 and r.get("posts")]
    recent.sort(key=theo_doi.best_views, reverse=True)
    if recent:
        out.append("\n👀 View cao nhất 7 ngày:")
        for r in recent[:5]:
            plats = ", ".join(f"{k} {p.get('views', 0):,}" for k, p in r["posts"].items())
            tag = f" [P{r['part']}]" if r.get("part", 1) > 1 else ""
            out.append(f"   • {r.get('caption', '')[:45]}{tag}: {plats}")
    viral = theo_doi.need_next_part(db, cfg)
    if viral:
        out.append(f"🔥 {len(viral)} video vượt ngưỡng viral, lần chạy tới sẽ làm phần tiếp.")
    st = theo_doi.topic_stats(db)
    if st:
        blocked, _ = theo_doi.topic_rules(db, cfg)
        best = sorted(st.items(), key=lambda kv: -kv[1]["avg"])[:3]
        out.append("\n🏷 Chủ đề tốt: " + ", ".join(f"{t} (~{s['avg']:,.0f})" for t, s in best))
        if blocked:
            out.append("🚫 Đang loại (ít view): " + ", ".join(sorted(blocked)))
    pend = telegram.load_pending()
    if pend:
        out.append(f"\n⏳ {len(pend)} video đang chờ bạn duyệt (bấm nút ✅/❌ ở tin nhắn trước).")
    try:
        old = dang_cheo.old_viral_tiktok(db, cfg)
    except Exception:
        old = []
    if old:
        out.append("\n💡 Video TikTok cũ đang nhiều view, chưa đăng chéo (thả file gốc vào thư mục dang-cheo):")
        for v in old:
            out.append(f"   • {(v.get('title') or v.get('video_description') or '')[:50]} {int(v.get('view_count') or 0):,} view")
    if notes:
        out.append("")
        out += notes
    if not str(cfg.get("bat", "yes")).strip().lower() in ("yes", "y", "1", "co", "có", "on", "true"):
        out.append("\n⏸ Chạy tự động đang TẠM DỪNG (gửi /tieptuc để bật lại).")
    return "\n".join(out)


def set_config(key: str, value: str):
    """Ghi một dòng 'key: value' vào auto/cau-hinh.txt (thay dòng cũ nếu có)."""
    from auto_run import CONFIG, load_config

    load_config()  # lần đầu: tạo file từ mẫu
    txt = CONFIG.read_text(encoding="utf-8") if CONFIG.exists() else ""
    value = str(value).replace("\n", " ").strip()
    rx = re.compile(rf"(?m)^{re.escape(key)}:.*$")
    if rx.search(txt):
        txt = rx.sub(lambda m: f"{key}: {value}", txt, count=1)
    else:
        txt = txt.rstrip("\n") + f"\n{key}: {value}\n"
    CONFIG.write_text(txt, encoding="utf-8")


def _set_bat(value: str):
    set_config("bat", value)


def is_on(cfg: dict) -> bool:
    return str(cfg.get("bat", "yes")).strip().lower() in ("yes", "y", "1", "co", "có", "on", "bat", "bật", "true")


def menu(cfg: dict):
    import telegram

    pend = telegram.load_pending()
    state = "▶️ Tự động đang BẬT" if is_on(cfg) else "⏸ Tự động đang TẮT"
    toggle = ("⏸ Tắt tự động", "cmd:/tamdung") if is_on(cfg) else ("▶️ Bật tự động", "cmd:/tieptuc")
    telegram.send(f"{state}\nVideo chờ duyệt: {len(pend)}",
                  [[toggle], [("📊 Báo cáo", "cmd:/baocao")]])


def command(cmd: str, cfg: dict):
    import telegram

    if cmd == "/baocao":
        telegram.send(build(cfg))
    elif cmd in ("/tamdung", "/tat"):
        _set_bat("no")
        cfg["bat"] = "no"
        menu(cfg)
    elif cmd in ("/tieptuc", "/bat"):
        _set_bat("yes")
        cfg["bat"] = "yes"
        menu(cfg)
    else:  # /start, /menu, /trangthai, lệnh lạ: hiện menu có nút
        menu(cfg)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass
    from auto_run import load_config, load_keys

    import telegram

    load_keys()
    cfg = load_config()
    if "--nghe" in sys.argv:  # nghe lệnh + nút duyệt trong N phút (đăng ngay video được duyệt)
        mins = int(sys.argv[sys.argv.index("--nghe") + 1]) if len(sys.argv) > sys.argv.index("--nghe") + 1 else 30
        import auto_run

        return auto_run.listen(mins)
    text = build(cfg)
    print(text)
    if telegram.ready() and str(cfg.get("telegram", "yes")).lower() not in ("no", "0", "off", "tat", "tắt"):
        try:
            telegram.send(text)
            print("\n✅ Đã gửi báo cáo qua Telegram.")
        except Exception as e:  # noqa: BLE001
            print(f"\n❌ Không gửi được Telegram: {e}")
            return 1
    else:
        print("\n(Chưa kết nối Telegram: chạy ket-noi.bat, chọn Telegram.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
