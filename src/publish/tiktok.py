"""Đăng lên TikTok qua Content Posting API.

Cách "nhap" (mặc định): video vào hộp thư TikTok của bạn, mở app bấm Đăng. Dùng được khi app chưa được duyệt.
Cách "thang": đăng thẳng lên trang cá nhân. Khi app chưa qua kiểm duyệt (audit) của TikTok, video chỉ ở chế độ
riêng tư (SELF_ONLY) và tài khoản cũng phải đang để riêng tư.
"""
from __future__ import annotations

import math
import os
import time
from pathlib import Path

from publish import http

NAME = "TikTok"
SECRETS = ["TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"]
API = "https://open.tiktokapis.com/v2"


def access_token() -> str:
    st, _, j = http("POST", f"{API}/oauth/token/", {
        "client_key": os.environ["TIKTOK_CLIENT_KEY"].strip(),
        "client_secret": os.environ["TIKTOK_CLIENT_SECRET"].strip(),
        "grant_type": "refresh_token",
        "refresh_token": os.environ["TIKTOK_REFRESH_TOKEN"].strip(),
    }, form=True)
    if st != 200 or not isinstance(j, dict) or not j.get("access_token"):
        raise RuntimeError(f"TikTok từ chối khóa (có thể khóa đã hết hạn, chạy lại tools/ket_noi.py tiktok): {j}")
    new = j.get("refresh_token")
    if new and new != os.environ["TIKTOK_REFRESH_TOKEN"].strip():
        try:  # TikTok có thể cấp khóa làm mới mới: lưu lại để lần sau dùng
            from auto_run import save_key

            save_key("TIKTOK_REFRESH_TOKEN", new)
        except Exception:
            pass
    return j["access_token"]


def _ok(j) -> bool:
    return isinstance(j, dict) and (j.get("error") or {}).get("code", "ok") == "ok"


def _chunks(size: int) -> tuple[int, int]:
    # TikTok: mỗi phần 5–64 MB (phần cuối tới 128 MB); file nhỏ hơn 64 MB gửi một lần
    if size <= 64 * 1024 * 1024:
        return size, 1
    chunk = 32 * 1024 * 1024
    return chunk, size // chunk


def publish(video: Path, meta: dict, cfg: dict) -> dict:
    tok = access_token()
    auth = {"Authorization": f"Bearer {tok}"}
    size = video.stat().st_size
    chunk, n = _chunks(size)
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": n}
    mode = (cfg.get("tiktok_cach_dang") or "nhap").strip().lower()
    if mode in ("thang", "thẳng", "direct"):
        st, _, info = http("POST", f"{API}/post/publish/creator_info/query/", {}, headers=auth)
        if not _ok(info):
            raise RuntimeError(f"TikTok: không đọc được thông tin tài khoản: {info}")
        opts = (info.get("data") or {}).get("privacy_level_options") or ["SELF_ONLY"]
        want = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in opts else ("SELF_ONLY" if "SELF_ONLY" in opts else opts[0])
        body = {"post_info": {"title": meta["caption"][:2200], "privacy_level": want, "disable_comment": False,
                              "disable_duet": False, "disable_stitch": False},
                "source_info": source}
        st, _, j = http("POST", f"{API}/post/publish/video/init/", body, headers=auth)
        if not _ok(j) and want != "SELF_ONLY" and "SELF_ONLY" in opts:
            # app chưa duyệt: chỉ được đăng riêng tư
            body["post_info"]["privacy_level"] = want = "SELF_ONLY"
            st, _, j = http("POST", f"{API}/post/publish/video/init/", body, headers=auth)
    else:
        want = "nhap"
        st, _, j = http("POST", f"{API}/post/publish/inbox/video/init/", {"source_info": source}, headers=auth)
    if not _ok(j):
        raise RuntimeError(f"TikTok từ chối: {j}")
    data = j["data"]
    upload_url, pid = data["upload_url"], data["publish_id"]

    with open(video, "rb") as f:
        for i in range(n):
            start = i * chunk
            end = size - 1 if i == n - 1 else start + chunk - 1
            f.seek(start)
            part = f.read(end - start + 1)
            st, _, r = http("PUT", upload_url, part, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(part)),
                "Content-Range": f"bytes {start}-{end}/{size}"}, timeout=600)
            if st not in (200, 201, 206):
                raise RuntimeError(f"TikTok: tải video lên lỗi ({st}): {r}")

    status = ""
    for _ in range(40):
        time.sleep(6)
        st, _, r = http("POST", f"{API}/post/publish/status/fetch/", {"publish_id": pid}, headers=auth)
        status = ((r or {}).get("data") or {}).get("status", "") if isinstance(r, dict) else ""
        if status in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"):
            break
        if status == "FAILED":
            raise RuntimeError(f"TikTok báo lỗi xử lý video: {r}")
    note = {"nhap": "đã gửi vào hộp thư TikTok, mở app TikTok để bấm Đăng",
            "SELF_ONLY": "đã đăng ở chế độ riêng tư (app chưa được TikTok duyệt)",
            }.get(want, "đã đăng")
    if status not in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"):
        note += f" (TikTok vẫn đang xử lý: {status or 'chưa rõ'})"
    return {"url": "", "note": note, "id": pid}
