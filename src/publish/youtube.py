"""Đăng YouTube Shorts qua YouTube Data API (videos.insert, tải lên kiểu resumable).

Lưu ý: dự án Google Cloud chưa qua kiểm duyệt (audit) của YouTube thì video tải lên bị khóa ở chế độ riêng tư.
"""
from __future__ import annotations

import os
from pathlib import Path

from publish import http

NAME = "YouTube"
SECRETS = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"]


def access_token() -> str:
    st, _, j = http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": os.environ["YOUTUBE_CLIENT_ID"].strip(),
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"].strip(),
        "grant_type": "refresh_token",
    }, form=True)
    if st != 200 or not isinstance(j, dict) or not j.get("access_token"):
        raise RuntimeError(f"Google từ chối khóa (có thể khóa đã hết hạn, chạy lại tools/ket_noi.py youtube): {j}")
    return j["access_token"]


def publish(video: Path, meta: dict, cfg: dict) -> dict:
    tok = access_token()
    privacy = (cfg.get("youtube_che_do") or "public").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        privacy = "public"
    title = meta["yt_title"]
    if len(title) > 100:
        title = title[:97].rstrip() + "..."
    body = {
        "snippet": {"title": title, "description": meta["caption"][:4900], "categoryId": "24",
                    "tags": meta.get("tags") or []},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    size = video.stat().st_size
    st, hdrs, j = http(
        "POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        body, headers={"Authorization": f"Bearer {tok}", "X-Upload-Content-Type": "video/mp4",
                       "X-Upload-Content-Length": str(size)})
    loc = hdrs.get("Location") or hdrs.get("location")
    if st != 200 or not loc:
        raise RuntimeError(f"YouTube từ chối: {j}")
    st, _, j = http("PUT", loc, video.read_bytes(), headers={
        "Authorization": f"Bearer {tok}", "Content-Type": "video/mp4", "Content-Length": str(size)}, timeout=900)
    if st not in (200, 201) or not isinstance(j, dict) or not j.get("id"):
        raise RuntimeError(f"YouTube: tải video lên lỗi ({st}): {j}")
    vid = j["id"]
    real = (j.get("status") or {}).get("privacyStatus", privacy)
    note = "đã đăng" if real == "public" else f"đã đăng ở chế độ {real}"
    return {"url": f"https://youtube.com/shorts/{vid}", "note": note, "id": vid}
