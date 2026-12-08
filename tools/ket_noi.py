"""Kết nối tài khoản để tool tự đăng video. Khóa lưu trong auto/khoa.env trên máy bạn (không gửi đi đâu).

    python tools/ket_noi.py youtube [ten-kenh]   # ten-kenh: để trống = kênh chính; vd kenh2 cho kênh thứ hai
    python tools/ket_noi.py tiktok [ten-kenh]
    python tools/ket_noi.py telegram             # bot Telegram báo cáo + duyệt video
    python tools/ket_noi.py claude               # khóa Claude API để AI viết tiếp Phần 2/3
    python tools/ket_noi.py threads              # đăng nhập Threads (để tìm bài theo chủ đề)
"""
from __future__ import annotations

import getpass
import re
import http.server
import json
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from auto_run import KEYS, load_keys, save_key  # noqa: E402
from publish import env, http, key_name  # noqa: E402

TIKTOK_REDIRECT = "https://threads-video-tool.vercel.app/tiktok-callback.html"


def ask(label: str, name: str, hidden: bool = False, acc: str = "") -> str:
    cur = env(name, acc)
    if cur:
        v = re.sub(r"[\x00-\x1f\x7f\s]", "", input(f"{label} [Enter = giữ cái đã lưu]: "))
        return v or cur
    while True:
        # Trên Windows, ô gõ ẩn không nhận Ctrl+V (ra ký tự lạ), nên dùng ô gõ thường
        ask_fn = getpass.getpass if hidden and sys.platform != "win32" else input
        v = re.sub(r"[\x00-\x1f\x7f\s]", "", ask_fn(f"{label}: "))
        if v:
            return v


def youtube(acc: str = ""):
    print(f"== Kết nối YouTube {('(kênh ' + acc + ')') if acc else '(kênh chính)'} ==")
    print("Cần Client ID và Client secret loại 'Desktop app' (xem HUONG-DAN-TU-DONG.md, phần YouTube).")
    if acc:
        print("Kênh phụ có thể dùng chung Client ID/secret với kênh chính: cứ Enter. Khi Google hỏi, chọn đúng kênh này.")
    cid = ask("Client ID", "YOUTUBE_CLIENT_ID", acc=acc)
    csec = ask("Client secret ", "YOUTUBE_CLIENT_SECRET", hidden=True, acc=acc)
    got: dict = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Xong! Quay lại cửa sổ đen để xem kết quả.</h2>".encode())

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    state = secrets.token_urlsafe(12)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "state": state,
        "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
        "access_type": "offline", "prompt": "select_account consent"})
    print("Đang mở trình duyệt để bạn đăng nhập Google và bấm Cho phép...")
    print("(Nếu không tự mở, copy link này vào trình duyệt:)\n" + url)
    webbrowser.open(url)
    t = threading.Thread(target=srv.handle_request)
    t.start()
    t.join(600)
    if got.get("state") != state or not got.get("code"):
        sys.exit(f"Không nhận được mã từ Google: {got.get('error') or 'hết thời gian'}")
    st, _, j = http("POST", "https://oauth2.googleapis.com/token", {
        "code": got["code"], "client_id": cid, "client_secret": csec, "redirect_uri": redirect,
        "grant_type": "authorization_code"}, form=True)
    if not isinstance(j, dict) or not j.get("refresh_token"):
        sys.exit(f"Google từ chối: {j}")
    if not acc or cid != env("YOUTUBE_CLIENT_ID"):
        save_key(key_name("YOUTUBE_CLIENT_ID", acc), cid)
        save_key(key_name("YOUTUBE_CLIENT_SECRET", acc), csec)
    save_key(key_name("YOUTUBE_REFRESH_TOKEN", acc), j["refresh_token"])
    print(f"✅ Đã kết nối YouTube{(' kênh ' + acc) if acc else ''}. Khóa lưu ở {KEYS}")
    if acc:
        print(f"Thêm  youtube:{acc}  vào dòng dang_len (hoặc dang_cheo_len) trong auto/cau-hinh.txt.")


def tiktok(acc: str = ""):
    print(f"== Kết nối TikTok {('(tài khoản ' + acc + ')') if acc else '(tài khoản chính)'} ==")
    print("Cần Client key và Client secret của app trên developers.tiktok.com (xem HUONG-DAN-TU-DONG.md, phần TikTok).")
    if acc:
        print("Tài khoản phụ dùng chung app với tài khoản chính: cứ Enter. Nhớ đăng xuất TikTok trên trình duyệt "
              "rồi đăng nhập đúng tài khoản này khi trang TikTok mở ra.")
    ck = ask("Client key", "TIKTOK_CLIENT_KEY", acc=acc)
    cs = ask("Client secret ", "TIKTOK_CLIENT_SECRET", hidden=True, acc=acc)
    state = secrets.token_urlsafe(12)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": ck, "scope": "user.info.basic,video.upload,video.publish,video.list", "response_type": "code",
        "redirect_uri": TIKTOK_REDIRECT, "state": state})
    print("Đang mở trình duyệt để bạn đăng nhập TikTok và bấm Cho phép...")
    print("(Nếu không tự mở, copy link này vào trình duyệt:)\n" + url)
    webbrowser.open(url)
    raw = input("\nTrang sau khi cho phép sẽ hiện một MÃ. Bấm 'Sao chép' rồi dán vào đây và Enter:\n> ").strip()
    code = urllib.parse.parse_qs(urllib.parse.urlparse(raw).query).get("code", [raw])[0] if "code=" in raw else raw
    st, _, j = http("POST", "https://open.tiktokapis.com/v2/oauth/token/", {
        "client_key": ck, "client_secret": cs, "code": urllib.parse.unquote(code),
        "grant_type": "authorization_code", "redirect_uri": TIKTOK_REDIRECT}, form=True)
    if not isinstance(j, dict) or not j.get("refresh_token"):
        sys.exit(f"TikTok từ chối: {j}")
    if not acc or ck != env("TIKTOK_CLIENT_KEY"):
        save_key(key_name("TIKTOK_CLIENT_KEY", acc), ck)
        save_key(key_name("TIKTOK_CLIENT_SECRET", acc), cs)
    save_key(key_name("TIKTOK_REFRESH_TOKEN", acc), j["refresh_token"])
    print(f"✅ Đã kết nối TikTok{(' ' + acc) if acc else ''} (quyền: {j.get('scope')}). Khóa lưu ở {KEYS}")
    if "video.list" not in str(j.get("scope")):
        print("(Chưa có quyền video.list nên tool chưa đọc được view TikTok. Bật scope video.list trong app rồi kết nối lại.)")
    if acc:
        print(f"Thêm  tiktok:{acc}  vào dòng dang_len (hoặc dang_cheo_len) trong auto/cau-hinh.txt.")


def telegram():
    import os
    import time

    import telegram as tg

    print("== Kết nối bot Telegram ==")
    print("1. Mở Telegram, tìm @BotFather, gửi /newbot, đặt tên. BotFather trả về một TOKEN.")
    print("2. Dán token vào đây . Token chỉ lưu trên máy này, đừng gửi cho ai.")
    tok = ask("Token bot", "TELEGRAM_BOT_TOKEN", hidden=True)
    os.environ["TELEGRAM_BOT_TOKEN"] = tok
    try:
        me = tg.api("getMe")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Token không đúng: {e}")
    print(f"\n3. Mở bot https://t.me/{me['username']} trên điện thoại, bấm Start (hoặc gửi /start). Đang chờ 3 phút...")
    chat_id = ""
    end = time.time() + 180
    while time.time() < end and not chat_id:
        for u in tg._updates(30):
            m = u.get("message") or {}
            if m.get("chat", {}).get("type") == "private":
                chat_id = str(m["chat"]["id"])
                tg.OFFSET.parent.mkdir(parents=True, exist_ok=True)
                tg.OFFSET.write_text(str(u["update_id"] + 1))
    if not chat_id:
        sys.exit("Không thấy tin nhắn nào gửi tới bot. Chạy lại và bấm Start trong bot.")
    save_key("TELEGRAM_BOT_TOKEN", tok)
    save_key("TELEGRAM_CHAT_ID", chat_id)
    tg.send("✅ Đã kết nối! Bot sẽ gửi báo cáo cuối ngày và video chờ duyệt về đây.\nLệnh: /baocao /tamdung /tieptuc /trangthai")
    print("✅ Đã kết nối Telegram. Kiểm tra tin nhắn trong bot.")


def claude():
    print("== Khóa Claude API (để AI viết tiếp Phần 2/3) ==")
    print("Tạo khóa tại https://platform.claude.com/ (mục API keys). Khóa tính phí theo lượng dùng, chỉ lưu trên máy này.")
    k = ask("Khóa (sk-ant-...)", "ANTHROPIC_API_KEY", hidden=True)
    save_key("ANTHROPIC_API_KEY", k)
    print("✅ Đã lưu khóa. Nếu chưa cài thư viện: .venv\\Scripts\\pip install anthropic")


def threads():
    import threads_fetch

    threads_fetch.login()
    print("✅ Đã lưu phiên đăng nhập Threads.")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    load_keys()
    which = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    acc = re.sub(r"[^a-z0-9_]", "", (sys.argv[2] if len(sys.argv) > 2 else "").lower())
    if which not in ("youtube", "tiktok", "threads", "telegram", "claude"):
        print("Chọn: 1) YouTube   2) TikTok   3) Đăng nhập Threads   4) Bot Telegram   5) Khóa Claude (AI viết tiếp)")
        print("      6) Thêm kênh YouTube khác   7) Thêm tài khoản TikTok khác")
        c = input("> ").strip()
        which = {"1": "youtube", "2": "tiktok", "3": "threads", "4": "telegram", "5": "claude",
                 "6": "youtube", "7": "tiktok"}.get(c, "")
        if c in ("6", "7"):
            acc = re.sub(r"[^a-z0-9_]", "", input("Đặt tên ngắn cho kênh này (chữ không dấu, vd kenh2): ").strip().lower())
    fn = {"youtube": youtube, "tiktok": tiktok, "threads": threads, "telegram": telegram, "claude": claude}.get(which)
    if not fn:
        print("Không hiểu lựa chọn.")
    elif which in ("youtube", "tiktok"):
        fn(acc)
    else:
        fn()
