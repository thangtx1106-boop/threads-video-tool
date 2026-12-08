#!/usr/bin/env python3
"""Chạy Studio video thread trên máy của bạn: http://localhost:8765

    python server.py            (hoặc bấm đúp start.bat trên Windows)

Video lưu ở thư mục out/ cạnh file này.
"""
from __future__ import annotations

import json
import mimetypes
import os
import random
import re
import string
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".venv" / "ms-playwright"))  # trình duyệt nằm trong thư mục tool
WEB = ROOT / "docs"
OUT = ROOT / "out"
JOBS_DIR = OUT / "kich-ban"
PORT = int(os.environ.get("PORT", "8765"))

sys.path.insert(0, str(ROOT / "src"))

# ---------------------------------------------------------------- kết nối + đăng bài
OAUTH: dict[str, dict] = {}  # state -> {"kind", "redirect", ...}
TIKTOK_REDIRECT = "https://threads-video-tool.vercel.app/tiktok-callback.html"


def keys_mod():
    import auto_run

    auto_run.load_keys()
    return auto_run


def account_status() -> dict:
    keys_mod()
    import publish

    out = {}
    for name in ("youtube", "tiktok"):
        mod = publish.get(name)
        cid = "YOUTUBE_CLIENT_ID" if name == "youtube" else "TIKTOK_CLIENT_KEY"
        out[name] = {"connected": not publish.missing_secrets(mod), "has_client": bool(publish.env(cid))}
    return out


def start_connect(kind: str, data: dict) -> dict:
    ar = keys_mod()
    import secrets as _s

    import publish

    if kind == "youtube":
        cid = (data.get("client_id") or "").strip() or publish.env("YOUTUBE_CLIENT_ID")
        csec = (data.get("client_secret") or "").strip() or publish.env("YOUTUBE_CLIENT_SECRET")
        if not cid or not csec:
            return {"need": ["client_id", "client_secret"]}
        ar.save_key("YOUTUBE_CLIENT_ID", cid)
        ar.save_key("YOUTUBE_CLIENT_SECRET", csec)
        state = "yt" + _s.token_urlsafe(12)
        redirect = f"http://127.0.0.1:{PORT}"
        OAUTH[state] = {"kind": "youtube", "redirect": redirect}
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": cid, "redirect_uri": redirect, "response_type": "code", "state": state,
            "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
            "access_type": "offline", "prompt": "select_account consent"})
        return {"url": url, "state": state}
    if kind == "tiktok":
        ck = (data.get("client_key") or "").strip() or publish.env("TIKTOK_CLIENT_KEY")
        cs = (data.get("client_secret") or "").strip() or publish.env("TIKTOK_CLIENT_SECRET")
        if not ck or not cs:
            return {"need": ["client_key", "client_secret"]}
        ar.save_key("TIKTOK_CLIENT_KEY", ck)
        ar.save_key("TIKTOK_CLIENT_SECRET", cs)
        state = f"local{PORT}-" + _s.token_urlsafe(10)
        OAUTH[state] = {"kind": "tiktok"}
        url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
            "client_key": ck, "scope": "user.info.basic,video.upload,video.publish,video.list",
            "response_type": "code", "redirect_uri": TIKTOK_REDIRECT, "state": state})
        return {"url": url, "state": state}
    return {"error": "Không biết nền tảng"}


def finish_connect(kind: str, code: str, redirect: str = "") -> tuple[bool, str]:
    ar = keys_mod()
    import publish

    code = urllib.parse.unquote(code.strip())
    if "code=" in code:
        code = urllib.parse.parse_qs(urllib.parse.urlparse(code).query).get("code", [code])[0]
    if kind == "youtube":
        st, _, j = publish.http("POST", "https://oauth2.googleapis.com/token", {
            "code": code, "client_id": publish.env("YOUTUBE_CLIENT_ID"),
            "client_secret": publish.env("YOUTUBE_CLIENT_SECRET"), "redirect_uri": redirect,
            "grant_type": "authorization_code"}, form=True)
        if isinstance(j, dict) and j.get("refresh_token"):
            ar.save_key("YOUTUBE_REFRESH_TOKEN", j["refresh_token"])
            return True, "Đã kết nối YouTube."
        return False, f"Google từ chối: {j}"
    st, _, j = publish.http("POST", "https://open.tiktokapis.com/v2/oauth/token/", {
        "client_key": publish.env("TIKTOK_CLIENT_KEY"), "client_secret": publish.env("TIKTOK_CLIENT_SECRET"),
        "code": code, "grant_type": "authorization_code", "redirect_uri": TIKTOK_REDIRECT}, form=True)
    if isinstance(j, dict) and j.get("refresh_token"):
        ar.save_key("TIKTOK_REFRESH_TOKEN", j["refresh_token"])
        return True, "Đã kết nối TikTok."
    return False, f"TikTok từ chối: {j}"


def run_publish(job: dict, targets: list[str], meta: dict):
    keys_mod()
    import publish

    job["publish"] = [{"target": t, "state": "queued", "note": "", "url": ""} for t in targets]
    for item in job["publish"]:
        item["state"] = "running"
        try:
            mod = publish.get(item["target"])
            miss = publish.missing_secrets(mod)
            if miss:
                item.update(state="error", note="Chưa kết nối")
                continue
            r = mod.publish(job["out"], meta, {"tiktok_cach_dang": "dang", "youtube_che_do": meta.get("yt_privacy") or "public"})
            item.update(state="done", note=r.get("note", ""), url=r.get("url", ""))
        except Exception as e:  # noqa: BLE001
            item.update(state="error", note=str(e)[:300])

# ---------------------------------------------------------------- chế độ tự động (bật/tắt, chạy ngay)
AUTO_PROC: dict = {}


TOPIC_PRESETS = {
    "ma": ("Chuyện Ma & Kinh Dị", "chuyện ma, tâm linh, kinh dị"),
    "hocduong": ("Học Đường & Tình Cảm", "học đường, crush, người yêu cũ"),
    "drama": ("Drama & Xu Hướng", "drama, hóng biến"),
    "tamsu": ("Tâm Sự & Trải Nghiệm", "tâm sự, trải nghiệm, kể chuyện"),
    "congso": ("Công Sở & Sự Nghiệp", "công sở, đồng nghiệp, sếp"),
    "taichinh": ("Tài Chính & Khởi Nghiệp", "tài chính cá nhân, khởi nghiệp, tiết kiệm"),
}


def auto_settings() -> dict:
    from auto_run import as_int, load_config, yes

    cfg = load_config()
    chosen = [k.strip() for k in (cfg.get("chu_de_nhom") or "").split(",") if k.strip() in TOPIC_PRESETS]
    return {"hot": yes(cfg.get("tu_loc_hot", "yes")), "topics": chosen,
            "presets": [{"id": k, "name": v[0]} for k, v in TOPIC_PRESETS.items()],
            "hours": as_int(cfg.get("bai_moi_trong_gio"), 72), "per_run": as_int(cfg.get("so_video_moi_lan"), 1),
            "top": as_int(cfg.get("top"), 8),
            "caption": cfg.get("chu_thich") or "{noi_dung} #threads #xuhuong #fyp",
            "yt_title": cfg.get("tieu_de_youtube") or "{noi_dung} #shorts",
            "topic_tag": yes(cfg.get("hashtag_chu_de", "yes"))}


def auto_save_settings(d: dict):
    keys_mod()
    import bao_cao

    topics = [t for t in d.get("topics", []) if t in TOPIC_PRESETS]
    kws = ", ".join(TOPIC_PRESETS[t][1] for t in topics)
    bao_cao.set_config("chu_de_nhom", ", ".join(topics))
    bao_cao.set_config("chu_de", kws)
    bao_cao.set_config("tu_loc_hot", "yes" if d.get("hot", True) or not topics else "no")
    bao_cao.set_config("bai_moi_trong_gio", str(max(0, int(d.get("hours", 72)))))
    bao_cao.set_config("so_video_moi_lan", str(min(10, max(1, int(d.get("per_run", 1))))))
    bao_cao.set_config("top", str(min(30, max(1, int(d.get("top", 8))))))
    if "caption" in d:
        bao_cao.set_config("chu_thich", (d.get("caption") or "").strip()[:2000] or "{noi_dung} #threads")
    if "yt_title" in d:
        bao_cao.set_config("tieu_de_youtube", (d.get("yt_title") or "").strip()[:100] or "{noi_dung} #shorts")
    if "topic_tag" in d:
        bao_cao.set_config("hashtag_chu_de", "yes" if d.get("topic_tag") else "no")


def auto_progress(log: Path) -> dict | None:
    """Đọc các dòng '@@ từ đến việc' do auto_run in ra; trong lúc ghép video thì nhích theo số thẻ đã đọc."""
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    idx = max((i for i, l in enumerate(lines) if l.startswith("@@ ")), default=-1)
    if idx < 0:
        return None
    parts = lines[idx].split(" ", 3)
    try:
        a, b = float(parts[1]), float(parts[2])
    except (IndexError, ValueError):
        return None
    text = parts[3] if len(parts) > 3 else ""
    frac, tail = 0.0, lines[idx + 1:]
    total = next((int(m.group(1)) for l in tail for m in [re.search(r"\[i\] (\d+) thẻ", l)] if m), 0)
    done = sum(1 for l in tail if re.match(r"\s+thẻ \d+:", l))
    if total:
        frac = 0.85 * min(1, done / total)
        text += f" (thẻ {done}/{total})"
    if any("Đang ghép video" in l for l in tail):
        frac, text = 0.9, text.split(" (")[0] + " (đang ghép)"
    return {"pct": round(a + (b - a) * frac), "text": text}


def auto_status() -> dict:
    keys_mod()
    import bao_cao
    from auto_run import load_config

    logs = sorted((ROOT / "auto" / "log").glob("2*.txt"), key=lambda f: f.stat().st_mtime) \
        if (ROOT / "auto" / "log").exists() else []
    last = ""
    if logs:
        lines = logs[-1].read_text(encoding="utf-8", errors="replace").splitlines()
        last = "\n".join(l for l in lines if l.strip() and not l.startswith("@@ "))[-2500:]
    p = AUTO_PROC.get("p")
    running = bool(p and p.poll() is None)
    prog = auto_progress(logs[-1]) if logs else None
    if prog and prog["pct"] < 100 and time.time() - logs[-1].stat().st_mtime < 180:
        running = True  # đang chạy theo lịch (không do nút Chạy ngay)
    return {"on": bao_cao.is_on(load_config()), "running": running, "last": last, "progress": prog,
            "settings": auto_settings(),
            "last_time": time.strftime("%H:%M %d/%m", time.localtime(logs[-1].stat().st_mtime)) if logs else ""}


def auto_set(on: bool):
    keys_mod()
    import bao_cao

    bao_cao._set_bat("yes" if on else "no")


def auto_run_now(urls: list[str] | None = None) -> bool:
    """Chạy tự động 1 lần (theo chủ đề), hoặc làm đúng các link đã dán (mỗi link một video)."""
    p = AUTO_PROC.get("p")
    if p and p.poll() is None:
        return False
    (ROOT / "auto" / "log").mkdir(parents=True, exist_ok=True)
    log = ROOT / "auto" / "log" / time.strftime("%Y%m%d-%H%M%S.txt")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    venv = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    py = str(venv) if venv.exists() else sys.executable
    script = str(ROOT / "src" / "auto_run.py")
    if urls:
        # một tiến trình con chạy lần lượt từng link
        code = ("import subprocess,sys;rc=0\n"
                "for u in sys.argv[2:]:\n"
                "    print('\\n===== ' + u, flush=True)\n"
                "    rc |= subprocess.call([sys.executable, sys.argv[1], '--url', u])\n"
                "sys.exit(rc)")
        cmd = [py, "-c", code, script, *urls]
    else:
        cmd = [py, script]
    f = open(log, "w", encoding="utf-8")
    AUTO_PROC["p"] = subprocess.Popen(cmd, cwd=str(ROOT), stdout=f, stderr=subprocess.STDOUT, env=env)
    return True


JOBS: dict[str, dict] = {}
LOCK = threading.Lock()


def new_job_id() -> str:
    return time.strftime("%y%m%d-%H%M%S") + "-" + "".join(random.choices(string.ascii_lowercase, k=3))


def run_job(job: dict):
    cmd = [sys.executable, "-u", str(ROOT / "src" / "make_video.py"), str(job["script"]), "-o", str(job["out"])]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             text=True, encoding="utf-8", errors="replace", bufsize=1)
    except Exception as e:  # noqa: BLE001
        job.update(state="completed", conclusion="failure")
        job["log"].append(f"Không chạy được: {e}")
        return
    job["proc"] = p
    for line in p.stdout:
        line = line.rstrip()
        if not line:
            continue
        job["log"].append(line)
        m = re.search(r"\[i\] (\d+) thẻ", line)
        if m:
            job["total"] = int(m.group(1))
        if re.match(r"\s*thẻ \d+:", line):
            job["voiced"] += 1
        if "Đang ghép video" in line:
            job["muxing"] = True
    code = p.wait()
    if job.get("cancelled"):
        job.update(state="completed", conclusion="cancelled")
    else:
        job.update(state="completed", conclusion="success" if code == 0 and job["out"].exists() else "failure")
        if job["conclusion"] == "success":
            threading.Thread(target=send_to_telegram, args=(job,), daemon=True).start()


def send_to_telegram(job: dict):
    """Video làm trong Studio cũng gửi về Telegram (nếu đã kết nối bot và gui_video_tele: yes)."""
    try:
        import auto_run
        import telegram

        auto_run.load_keys()
        cfg = auto_run.load_config()
        if not telegram.ready() or not auto_run.yes(cfg.get("telegram", "yes")) \
                or not auto_run.yes(cfg.get("gui_video_tele", "yes")):
            return
        telegram.share_video(job["out"], "🎬 Video vừa làm trong Studio")
        job["log"].append("Đã gửi video về Telegram.")
    except Exception as e:  # noqa: BLE001
        job["log"].append(f"Không gửi được video về Telegram: {e}")


def job_status(job: dict) -> dict:
    total = job.get("total") or 0
    steps = [{"name": "Chuẩn bị", "status": "completed"}]
    for i in range(max(total, 1)):
        st = "completed" if job["voiced"] > i else ("in_progress" if job["voiced"] == i and total else "queued")
        steps.append({"name": f"Tạo giọng đọc {i + 1}/{total or '?'}", "status": st})
    done = job["state"] == "completed"
    steps.append({"name": "Ghép video và âm thanh",
                  "status": "completed" if done else ("in_progress" if job.get("muxing") else "queued")})
    out = {"state": "in_progress" if not done else "completed", "conclusion": job.get("conclusion"),
           "steps": steps, "files": [], "url": "", "log": job["log"][-6:]}
    if done and job.get("conclusion") == "success":
        f = job["out"]
        out["files"] = [{"name": f.name, "size": f.stat().st_size, "url": "/out/" + urllib.parse.quote(f.name)}]
        out["folder"] = str(OUT)
    if done and job.get("conclusion") == "failure":
        out["url"] = " | ".join(job["log"][-3:])
    return out


def list_assets() -> dict:
    res = {}
    for folder in ("backgrounds", "music", "memes"):
        d = ROOT / "assets" / folder
        res[folder] = sorted(f.name for f in d.glob("*") if f.is_file() and not f.name.startswith(".")) if d.exists() else []
    return res


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # yên lặng
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path, download=False):
        if not path.is_file():
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        size = path.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))
        self.send_header("Content-Length", str(size))
        if download:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(path.name)}")
        self.end_headers()
        with open(path, "rb") as f:
            while chunk := f.read(1 << 16):
                self.wfile.write(chunk)

    def read_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        path = urllib.parse.unquote(u.path)
        if path == "/api/config":
            return self.send_json({"ready": True, "local": True, "folder": str(OUT)})
        if path == "/api/assets":
            return self.send_json(list_assets())
        if path == "/api/status":
            job = JOBS.get((q.get("job") or [""])[0])
            if not job:
                return self.send_json({"message": "Không thấy công việc"}, 404)
            return self.send_json(job_status(job))
        if path == "/api/threads":
            url = (q.get("url") or [""])[0]
            try:
                import importlib

                import threads_fetch

                importlib.reload(threads_fetch)  # dùng bản mới nhất mà không cần khởi động lại
                r = threads_fetch.fetch(url)
                if r.get("main"):
                    return self.send_json(r)
            except ImportError:
                pass
            except Exception as e:  # noqa: BLE001
                print("Lỗi lấy bài bằng trình duyệt:", e)
            try:
                import make_video

                p = make_video.fetch_threads_post(url).posts[0]
                return self.send_json({"main": {"handle": p.handle, "text": p.text, "likes": "", "time": "",
                                                "replies": "", "verified": False}, "replies": [], "source": "meta"})
            except BaseException as e:  # SystemExit từ make_video
                return self.send_json({"message": str(e) or "Không lấy được nội dung"}, 422)
        if path == "/api/open-folder":
            OUT.mkdir(exist_ok=True)
            try:
                if sys.platform == "win32":
                    os.startfile(OUT)  # type: ignore[attr-defined]
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", OUT])
                else:
                    subprocess.Popen(["xdg-open", OUT])
            except Exception:
                pass
            return self.send_json({"ok": True})
        if path.startswith("/assets/"):
            f = (ROOT / path.lstrip("/")).resolve()
            if (ROOT / "assets").resolve() in f.parents:
                return self.send_file(f)
            return self.send_error(403)
        if path.startswith("/out/"):
            f = (OUT / path[5:]).resolve()
            if OUT.resolve() in f.parents:
                return self.send_file(f, download="dl" in q)
            return self.send_error(403)
        if path in ("/", "") and q.get("state", [""])[0] in OAUTH:
            st = q["state"][0]
            info = OAUTH.pop(st)
            if q.get("code"):
                ok, msg = finish_connect(info["kind"], q["code"][0], info.get("redirect", ""))
            else:
                ok, msg = False, (q.get("error") or ["Không nhận được mã"])[0]
            html = (f"<!doctype html><meta charset=utf-8><body style='font-family:system-ui;background:#0b1230;color:#eee;"
                    f"padding:40px'><h2>{'✅' if ok else '❌'} {msg}</h2><p>Đóng tab này và quay lại Studio.</p>"
                    f"<script>setTimeout(()=>window.close(),1500)</script>")
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/oauth/tiktok":
            st = (q.get("state") or [""])[0]
            info = OAUTH.pop(st, None)
            ok, msg = finish_connect("tiktok", (q.get("code") or [""])[0]) if info and q.get("code") else (False, "Mã không hợp lệ")
            body = (f"<!doctype html><meta charset=utf-8><body style='font-family:system-ui;background:#0b1230;color:#eee;"
                    f"padding:40px'><h2>{'✅' if ok else '❌'} {msg}</h2><p>Đóng tab này và quay lại Studio.</p>").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/auto":
            try:
                return self.send_json(auto_status())
            except Exception as e:  # noqa: BLE001
                return self.send_json({"message": str(e)}, 500)
        if path == "/api/accounts":
            try:
                return self.send_json(account_status())
            except Exception as e:  # noqa: BLE001
                return self.send_json({"message": f"Thiếu phần đăng bài: {e}"}, 500)
        if path == "/api/publish-status":
            job = JOBS.get((q.get("job") or [""])[0])
            return self.send_json({"items": (job or {}).get("publish", [])})
        if path in ("/", ""):
            path = "/index.html"
        f = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() in f.parents and "api" not in f.relative_to(WEB.resolve()).parts:
            return self.send_file(f)
        self.send_error(404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/api/connect/"):
            kind = path.rsplit("/", 1)[-1]
            data = self.read_json()
            if kind == "tiktok-code":
                ok, msg = finish_connect("tiktok", data.get("code", ""))
                return self.send_json({"ok": ok, "message": msg}, 200 if ok else 400)
            try:
                return self.send_json(start_connect(kind, data))
            except Exception as e:  # noqa: BLE001
                return self.send_json({"message": str(e)}, 500)
        if path == "/api/auto":
            auto_set(bool(self.read_json().get("on")))
            return self.send_json(auto_status())
        if path == "/api/auto/settings":
            auto_save_settings(self.read_json())
            return self.send_json(auto_status())
        if path == "/api/auto/run":
            urls = [u.strip() for u in (self.read_json().get("urls") or [])
                    if re.match(r"https://(www\.)?threads\.(com|net)/", u.strip())][:20]
            started = auto_run_now(urls)
            return self.send_json({"ok": started, "message": "" if started else "Đang chạy rồi"})
        if path == "/api/publish":
            data = self.read_json()
            job = JOBS.get(data.get("job", ""))
            if not job or job.get("conclusion") != "success":
                return self.send_json({"message": "Chưa có video để đăng"}, 400)
            targets = [t for t in data.get("targets", []) if t in ("youtube", "tiktok")]
            caption = (data.get("caption") or "").strip()[:2200]
            title = (data.get("title") or caption or "Video").strip()[:100]
            tags = [t.lstrip("#") for t in re.findall(r"#\w+", caption + " " + title)]
            meta = {"caption": caption or title, "yt_title": title, "tags": tags}
            threading.Thread(target=run_publish, args=(job, targets, meta), daemon=True).start()
            return self.send_json({"ok": True})
        if path == "/api/render":
            data = self.read_json()
            script = data.get("script") or ""
            if not script.strip():
                return self.send_json({"message": "Kịch bản trống"}, 400)
            jid = new_job_id()
            JOBS_DIR.mkdir(parents=True, exist_ok=True)
            sp = JOBS_DIR / f"{jid}.txt"
            sp.write_text(script, encoding="utf-8")
            job = {"id": jid, "script": sp, "out": OUT / f"video-{jid}.mp4", "log": [], "state": "in_progress",
                   "voiced": 0, "total": 0}
            JOBS[jid] = job
            threading.Thread(target=run_job, args=(job,), daemon=True).start()
            return self.send_json({"job": jid})
        if path == "/api/upload":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            kind = (q.get("kind") or [""])[0]
            name = Path((q.get("name") or [""])[0]).name
            name = re.sub(r'[<>:"/\\|?*]', "_", name).strip() or "file"
            if kind not in ("backgrounds", "music", "memes"):
                return self.send_json({"message": "Sai loại file"}, 400)
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 500 * 1024 * 1024:
                return self.send_json({"message": "File trống hoặc quá lớn (tối đa 500 MB)"}, 400)
            d = ROOT / "assets" / kind
            d.mkdir(parents=True, exist_ok=True)
            dest = d / name
            with open(dest, "wb") as f:
                left = n
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            return self.send_json({"ok": True, "name": name})
        if path == "/api/cancel":
            job = JOBS.get(self.read_json().get("job", ""))
            if job and job.get("proc") and job["proc"].poll() is None:
                job["cancelled"] = True
                job["proc"].kill()
            return self.send_json({"ok": True})
        self.send_error(404)


def main():
    OUT.mkdir(exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Studio video thread đang chạy: {url}")
    print(f"Video lưu ở: {OUT}")
    print("Đóng cửa sổ này để tắt.")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
