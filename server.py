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
WEB = ROOT / "docs"
OUT = ROOT / "out"
JOBS_DIR = OUT / "kich-ban"
PORT = int(os.environ.get("PORT", "8765"))

sys.path.insert(0, str(ROOT / "src"))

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
        if path in ("/", ""):
            path = "/index.html"
        f = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() in f.parents and "api" not in f.relative_to(WEB.resolve()).parts:
            return self.send_file(f)
        self.send_error(404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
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
