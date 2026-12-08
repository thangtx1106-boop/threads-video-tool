"""Đăng YouTube Shorts qua YouTube Data API (videos.insert, tải lên kiểu resumable).

Lưu ý: dự án Google Cloud chưa qua kiểm duyệt (audit) của YouTube thì video tải lên bị khóa ở chế độ riêng tư.
"""
from __future__ import annotations

from pathlib import Path

import urllib.parse

from publish import env, http

NAME = "YouTube"
SECRETS = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"]


def access_token(acc: str = "") -> str:
    st, _, j = http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": env("YOUTUBE_CLIENT_ID", acc),
        "client_secret": env("YOUTUBE_CLIENT_SECRET", acc),
        "refresh_token": env("YOUTUBE_REFRESH_TOKEN", acc),
        "grant_type": "refresh_token",
    }, form=True)
    if st != 200 or not isinstance(j, dict) or not j.get("access_token"):
        raise RuntimeError(f"Google từ chối khóa (có thể khóa đã hết hạn, chạy lại ket-noi.bat youtube {acc}): {j}")
    return j["access_token"]


def views(ids: list[str], acc: str = "") -> dict[str, int]:
    """Lượt xem các video (YouTube Data API videos.list, cần quyền youtube.readonly)."""
    out: dict[str, int] = {}
    ids = [i for i in ids if i]
    if not ids:
        return out
    tok = access_token(acc)
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"part": "statistics", "id": ",".join(ids[i:i + 50])})
        st, _, j = http("GET", f"https://www.googleapis.com/youtube/v3/videos?{q}",
                        headers={"Authorization": f"Bearer {tok}"})
        if st == 403:
            raise RuntimeError("YouTube chưa cho quyền xem lượt xem: chạy lại ket-noi.bat youtube để cấp thêm quyền.")
        if st != 200 or not isinstance(j, dict):
            raise RuntimeError(f"YouTube: không đọc được lượt xem ({st}): {j}")
        for it in j.get("items") or []:
            out[it["id"]] = int((it.get("statistics") or {}).get("viewCount") or 0)
    return out


def publish(video: Path, meta: dict, cfg: dict, acc: str = "") -> dict:
    tok = access_token(acc)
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
