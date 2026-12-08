"""Bot Telegram của riêng bạn: báo cáo, báo lỗi, và nút duyệt video 1 chạm trước khi đăng.

Khóa bot (TELEGRAM_BOT_TOKEN) và chat của bạn (TELEGRAM_CHAT_ID) lưu trong auto/khoa.env, do ket-noi.bat ghi.
Tool chỉ nghe lệnh từ đúng chat của bạn.
"""
from __future__ import annotations

import json
import mimetypes
import os
import secrets
import time
import urllib.error
import urllib.request

try:  # dùng chứng chỉ của Windows (máy có phần mềm diệt virus/proxy kiểm tra HTTPS vẫn kết nối được)
    import truststore

    truststore.inject_into_ssl()
except Exception:
    pass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PENDING = ROOT / "auto" / "cho-duyet.json"
OFFSET = ROOT / "auto" / "telegram-offset.txt"


def ready() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip())


def _url(method: str) -> str:
    return f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN'].strip()}/{method}"


def api(method: str, timeout: int = 60, **params):
    body = json.dumps(params).encode()
    req = urllib.request.Request(_url(method), data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        j = json.loads(e.read().decode() or "{}")
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method}: {j.get('description') or j}")
    return j["result"]


def chat() -> str:
    return os.environ["TELEGRAM_CHAT_ID"].strip()


def send(text: str, buttons: list[list[tuple[str, str]]] | None = None) -> dict:
    p = {"chat_id": chat(), "text": text[:4000], "disable_web_page_preview": True}
    if buttons:
        p["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
    return api("sendMessage", **p)


def send_video(path: Path, caption: str = "") -> dict | None:
    """Gửi video (bot Telegram chỉ gửi được file dưới 50 MB)."""
    if path.stat().st_size > 49 * 1024 * 1024:
        return None
    boundary = "----tv" + secrets.token_hex(8)
    parts = []
    for k, v in (("chat_id", chat()), ("caption", caption[:1000]), ("supports_streaming", "true")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    ctype = mimetypes.guess_type(path.name)[0] or "video/mp4"
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="video"; filename="{path.name}"\r\n'
                 f"Content-Type: {ctype}\r\n\r\n".encode() + path.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(_url("sendVideo"), data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode()).get("result")


def share_video(path: Path, caption: str = "") -> bool:
    """Gửi video về Telegram để xem/tải; file quá 50 MB thì chỉ báo tên file và đường dẫn trên máy."""
    path = Path(path)
    if not path.exists():
        return False
    if send_video(path, caption) is None:
        send(f"🎬 Video mới: {path.name} ({path.stat().st_size // (1024 * 1024)} MB, quá 50 MB nên bot không gửi được).\n"
             f"File ở trên máy: {path}\n\n{caption}"[:4000])
    return True


# ---------- duyệt 1 chạm ----------

def load_pending() -> dict:
    if PENDING.exists():
        try:
            return json.loads(PENDING.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {}


def save_pending(p: dict):
    PENDING.parent.mkdir(parents=True, exist_ok=True)
    PENDING.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")


def ask_approval(item: dict, script_text: str) -> str:
    """Gửi video + kịch bản kèm nút ✅ Đăng / ❌ Bỏ. item phải có 'video'. Trả về mã chờ duyệt."""
    key = secrets.token_hex(4)
    video = Path(item["video"])
    try:
        send_video(video, item.get("meta", {}).get("caption", ""))
    except Exception as e:  # noqa: BLE001
        print(f"[!] Không gửi được video qua Telegram: {e}")
    targets = ", ".join(item.get("targets") or []) or "(chưa chọn nơi đăng)"
    msg = send(f"📝 DUYỆT VIDEO\n{script_text}\n\nSẽ đăng lên: {targets}",
               [[("✅ Đăng", f"ok:{key}"), ("❌ Bỏ", f"no:{key}")]])
    pend = load_pending()
    pend[key] = {**item, "msg_id": msg["message_id"], "asked": time.time()}
    save_pending(pend)
    return key


def _offset() -> int:
    try:
        return int(OFFSET.read_text().strip())
    except (OSError, ValueError):
        return 0


def poll(wait_s: int = 0, on_command=None) -> dict[str, str]:
    """Đọc các nút bấm / lệnh mới. Trả về {mã: 'ok' | 'no'}. wait_s > 0: chờ tối đa bấy nhiêu giây."""
    got: dict[str, str] = {}
    end = time.time() + wait_s
    while True:
        left = max(0, int(end - time.time()))
        ups = _updates(min(left, 50))
        for u in ups:
            OFFSET.write_text(str(u["update_id"] + 1))
            cq = u.get("callback_query")
            if cq and str((cq.get("message") or {}).get("chat", {}).get("id")) == chat():
                act, _, key = (cq.get("data") or "").partition(":")
                if act == "cmd" and on_command:  # nút trong menu: chạy như gõ lệnh
                    try:
                        api("answerCallbackQuery", callback_query_id=cq["id"])
                        on_command(key)
                    except Exception as e:  # noqa: BLE001
                        send(f"⚠️ Lệnh lỗi: {e}")
                    continue
                pend = load_pending()
                if key in pend and act in ("ok", "no"):
                    got[key] = act
                    note = "✅ Đã duyệt, đang đăng..." if act == "ok" else "❌ Đã bỏ, không đăng."
                    try:
                        api("answerCallbackQuery", callback_query_id=cq["id"], text=note)
                        api("editMessageReplyMarkup", chat_id=chat(), message_id=pend[key]["msg_id"],
                            reply_markup={"inline_keyboard": []})
                        send(note)
                    except Exception:
                        pass
                else:
                    try:
                        api("answerCallbackQuery", callback_query_id=cq["id"], text="Mục này đã xử lý rồi.")
                    except Exception:
                        pass
            m = u.get("message")
            if m and str(m.get("chat", {}).get("id")) == chat() and (m.get("text") or "").startswith("/") and on_command:
                try:
                    on_command(m["text"].split()[0].split("@")[0].lower())
                except Exception as e:  # noqa: BLE001
                    send(f"⚠️ Lệnh lỗi: {e}")
        if got or time.time() >= end:
            return got


def _updates(long_poll: int) -> list[dict]:
    body = json.dumps({"offset": _offset(), "timeout": long_poll,
                       "allowed_updates": ["message", "callback_query"]}).encode()
    req = urllib.request.Request(_url("getUpdates"), data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=long_poll + 20) as r:
        j = json.loads(r.read().decode())
    return j.get("result") or []
