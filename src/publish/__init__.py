"""Đăng video lên các nền tảng. Mỗi nền tảng là một file trong thư mục này, có:

    NAME            tên hiển thị
    SECRETS         các khóa cần có (lưu trong auto/khoa.env)
    publish(video: Path, meta: dict, cfg: dict, acc: str = "") -> dict   trả về {"url": ..., "note": ..., "id": ...}
    views(ids: list[str], acc: str = "") -> dict[id, số view]     (đọc lượt xem qua API chính thức)

Nhiều kênh: mỗi kênh có tên riêng, ghi "youtube:kenh2" trong cấu hình. Khóa của kênh đó lưu với đuôi __KENH2
(vd YOUTUBE_REFRESH_TOKEN__KENH2). Client ID / secret dùng chung với kênh chính nếu không khai riêng.

Thêm nền tảng mới (vd Facebook Reels): tạo file mới cùng dạng rồi ghi tên vào PLATFORMS.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import urllib.error
import urllib.request

try:  # dùng chứng chỉ của Windows (máy có phần mềm diệt virus/proxy kiểm tra HTTPS vẫn kết nối được)
    import truststore

    truststore.inject_into_ssl()
except Exception:
    pass

PLATFORMS = ["tiktok", "youtube"]


def split_target(target: str) -> tuple[str, str]:
    """'youtube:kenh2' -> ('youtube', 'kenh2'); 'tiktok' -> ('tiktok', '')."""
    name, _, acc = target.strip().lower().partition(":")
    return name.strip(), re.sub(r"[^a-z0-9_]", "", acc.strip())


def target_key(target: str) -> str:
    name, acc = split_target(target)
    return f"{name}:{acc}" if acc else name


def get(name: str):
    name = split_target(name)[0]
    if name not in PLATFORMS:
        raise KeyError(name)
    return importlib.import_module(f"publish.{name}")


def key_name(base: str, acc: str = "") -> str:
    return f"{base}__{acc.upper()}" if acc else base


def env(base: str, acc: str = "") -> str:
    """Đọc khóa của một kênh; client id/secret/key được dùng chung với kênh chính nếu kênh phụ không khai riêng."""
    v = os.environ.get(key_name(base, acc), "").strip()
    if not v and acc and not base.endswith("REFRESH_TOKEN"):
        v = os.environ.get(base, "").strip()
    return v


def missing_secrets(mod, acc: str = "") -> list[str]:
    return [key_name(s, acc) for s in mod.SECRETS if not env(s, acc)]


def label(target: str) -> str:
    name, acc = split_target(target)
    try:
        n = get(name).NAME
    except KeyError:
        n = name
    return f"{n} ({acc})" if acc else n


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
