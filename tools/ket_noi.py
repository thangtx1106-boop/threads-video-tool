"""Kết nối tài khoản để tool tự đăng video. Khóa lưu trong auto/khoa.env trên máy bạn (không gửi đi đâu).

    python tools/ket_noi.py youtube
    python tools/ket_noi.py tiktok
    python tools/ket_noi.py threads      # đăng nhập Threads (để tìm bài theo chủ đề)
"""
from __future__ import annotations

import getpass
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
from publish import http  # noqa: E402

TIKTOK_REDIRECT = "https://threads-video-tool.vercel.app/tiktok-callback.html"


def ask(label: str, env: str, hidden: bool = False) -> str:
    import os

    cur = os.environ.get(env, "")
    if cur:
        v = input(f"{label} [Enter = giữ cái đã lưu]: ").strip()
        return v or cur
    while True:
        v = (getpass.getpass if hidden else input)(f"{label}: ").strip()
        if v:
            return v


def youtube():
    print("== Kết nối YouTube ==")
    print("Cần Client ID và Client secret loại 'Desktop app' (xem HUONG-DAN-TU-DONG.md, phần YouTube).")
    cid = ask("Client ID", "YOUTUBE_CLIENT_ID")
    csec = ask("Client secret (gõ không hiện chữ)", "YOUTUBE_CLIENT_SECRET", hidden=True)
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
        "scope": "https://www.googleapis.com/auth/youtube.upload", "access_type": "offline", "prompt": "consent"})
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
    save_key("YOUTUBE_CLIENT_ID", cid)
    save_key("YOUTUBE_CLIENT_SECRET", csec)
    save_key("YOUTUBE_REFRESH_TOKEN", j["refresh_token"])
    print(f"✅ Đã kết nối YouTube. Khóa lưu ở {KEYS}")


def tiktok():
    print("== Kết nối TikTok ==")
    print("Cần Client key và Client secret của app trên developers.tiktok.com (xem HUONG-DAN-TU-DONG.md, phần TikTok).")
    ck = ask("Client key", "TIKTOK_CLIENT_KEY")
    cs = ask("Client secret (gõ không hiện chữ)", "TIKTOK_CLIENT_SECRET", hidden=True)
    state = secrets.token_urlsafe(12)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": ck, "scope": "user.info.basic,video.upload,video.publish", "response_type": "code",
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
    save_key("TIKTOK_CLIENT_KEY", ck)
    save_key("TIKTOK_CLIENT_SECRET", cs)
    save_key("TIKTOK_REFRESH_TOKEN", j["refresh_token"])
    print(f"✅ Đã kết nối TikTok (quyền: {j.get('scope')}). Khóa lưu ở {KEYS}")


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
    if which not in ("youtube", "tiktok", "threads"):
        print("Chọn: 1) YouTube   2) TikTok   3) Đăng nhập Threads")
        which = {"1": "youtube", "2": "tiktok", "3": "threads"}.get(input("> ").strip(), "")
    {"youtube": youtube, "tiktok": tiktok, "threads": threads}.get(which, lambda: print("Không hiểu lựa chọn."))()
