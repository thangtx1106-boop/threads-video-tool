"""Đăng video lên các nền tảng. Mỗi nền tảng là một file trong thư mục này, có:

    NAME            tên hiển thị
    SECRETS         các biến môi trường (GitHub Secrets) cần có
    publish(video: Path, meta: dict, cfg: dict) -> dict   trả về {"url": ..., "note": ...}

Thêm nền tảng mới (vd Facebook Reels): tạo file mới cùng dạng rồi ghi tên vào PLATFORMS.
"""
from __future__ import annotations

import importlib
import json
import os
import urllib.error
import urllib.request

PLATFORMS = ["tiktok", "youtube"]


def get(name: str):
    name = name.strip().lower()
    if name not in PLATFORMS:
        raise KeyError(name)
    return importlib.import_module(f"publish.{name}")


def missing_secrets(mod) -> list[str]:
    return [s for s in mod.SECRETS if not os.environ.get(s, "").strip()]


def http(method: str, url: str, data: bytes | dict | None = None, headers: dict | None = None,
         form: bool = False, timeout: int = 120):
    """Gọi HTTP đơn giản. Trả về (status, headers, body-json-hoặc-text)."""
    headers = dict(headers or {})
    body = None
    if isinstance(data, dict):
        if form:
            import urllib.parse

            body = urllib.parse.urlencode(data).encode()
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            body = json.dumps(data).encode()
            headers.setdefault("Content-Type", "application/json; charset=UTF-8")
    elif data is not None:
        body = data
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, status, hdrs = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        raw, status, hdrs = e.read(), e.code, dict(e.headers or {})
    text = raw.decode("utf-8", "replace")
    try:
        return status, hdrs, json.loads(text) if text else {}
    except ValueError:
        return status, hdrs, text
