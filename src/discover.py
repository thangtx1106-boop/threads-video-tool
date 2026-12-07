"""Tự tìm bài Threads "hot" từ danh sách tài khoản / chủ đề trong auto/cau-hinh.txt.

    python src/discover.py --accounts zuck,mosseri
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from threads_fetch import PROFILE, UA, to_post, walk  # noqa: E402


def _parse(blobs: list[str]) -> list[dict]:
    found: list = []
    for b in blobs:
        b = b.strip()
        if b.startswith("for (;;);"):
            b = b[9:]
        for line in b.splitlines() if "\n{" in b else [b]:
            line = line.strip()
            if line.startswith(("{", "[")):
                try:
                    walk(json.loads(line), found)
                except Exception:
                    pass
    out, seen = [], set()
    for p in found:
        q = to_post(p)
        if q and q["code"] and q["code"] not in seen:
            seen.add(q["code"])
            out.append(q)
    return out


async def _collect(pages: list[tuple[str, str]], scrolls: int = 5) -> list[dict]:
    """pages = [(nguồn, url)]. Trả về các bài (dict của threads_fetch.to_post) kèm 'source'."""
    from playwright.async_api import async_playwright

    results: list[dict] = []
    cookie = os.environ.get("THREADS_SESSIONID", "").strip()
    async with async_playwright() as pw:
        browser = None
        opts = dict(user_agent=UA, locale="vi-VN", viewport={"width": 1200, "height": 1600})
        try:
            # dùng lại phiên đăng nhập Threads đã lưu (python src/threads_fetch.py --login) để tìm theo chủ đề
            ctx = await pw.chromium.launch_persistent_context(str(PROFILE), headless=True, **opts)
        except Exception:  # thư mục đang bị trình duyệt khác dùng
            browser = await pw.chromium.launch()
            ctx = await browser.new_context(**opts)
        if cookie:
            await ctx.add_cookies([{"name": "sessionid", "value": cookie, "domain": ".threads.com", "path": "/",
                                    "secure": True, "httpOnly": True}])
        for source, url in pages:
            blobs: list[str] = []
            page = await ctx.new_page()

            async def on_resp(r, blobs=blobs):
                if "graphql" in r.url or "/api/" in r.url:
                    try:
                        blobs.append(await r.text())
                    except Exception:
                        pass

            page.on("response", on_resp)
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                try:
                    await page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                for _ in range(scrolls):
                    await page.mouse.wheel(0, 3000)
                    await page.wait_for_timeout(1500)
                for t in await page.locator('script[type="application/json"]').all_text_contents():
                    if '"user"' in t:
                        blobs.append(t)
                login_wall = "/login" in page.url
            except Exception as e:  # noqa: BLE001
                print(f"[!] {source}: không mở được trang ({e})")
                await page.close()
                continue
            await page.close()
            posts = _parse(blobs)
            for p in posts:
                p["source"] = source
            results.extend(posts)
            note = " (bị chuyển sang trang đăng nhập)" if login_wall else ""
            print(f"[i] {source}: thấy {len(posts)} bài{note}")
        await ctx.close()
        if browser:
            await browser.close()
    return results


VI_CHARS = set("ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ")


def is_vietnamese(text: str) -> bool:
    t = (text or "").lower()
    return sum(ch in VI_CHARS for ch in t) >= max(2, len(t) // 60)


def trending_keywords(geo: str = "VN", limit: int = 10) -> list[str]:
    """Từ khóa đang được tìm nhiều (Google Trends, nguồn RSS công khai)."""
    import re
    import urllib.request

    for url in (f"https://trends.google.com/trending/rss?geo={geo}",
                f"https://trends.google.com/trends/trendingsearches/daily/rss?geo={geo}"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                xml = r.read().decode("utf-8", "replace")
            items = re.findall(r"<item>\s*<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", xml, flags=re.S)
            kws = [html_unescape(k).strip() for k in items if k.strip()]
            if kws:
                return kws[:limit]
        except Exception as e:  # noqa: BLE001
            print(f"[!] Không đọc được Google Trends ({url}): {e}")
    return []


def html_unescape(s: str) -> str:
    import html

    return html.unescape(s)


def _norm(s: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFC", (s or "").lower())


def find_hot(accounts: list[str], topics: list[str], min_likes: int = 0, min_replies: int = 0,
             max_age_hours: float = 72, skip: set[str] | None = None, auto_hot: bool = False,
             vi_only: bool = False) -> list[dict]:
    """Danh sách bài hot, xếp theo điểm giảm dần. Mỗi bài có thêm 'url', 'score' và 'topic' (nếu khớp từ khóa hot)."""
    skip = skip or set()
    pages = [(f"@{a}", f"https://www.threads.com/@{a}") for a in accounts]
    trends: list[str] = []
    if auto_hot:
        trends = trending_keywords()
        if trends:
            print("[i] Từ khóa đang hot ở Việt Nam:", ", ".join(trends))
        pages.append(("bảng tin Threads", "https://www.threads.com/"))
        topics = list(dict.fromkeys(topics + trends[:10]))
    search = lambda t: "https://www.threads.com/search?" + urllib.parse.urlencode({"q": t, "serp_type": "default"})
    pages += [(f"chủ đề '{t}'", search(t)) for t in topics]
    if not pages:
        return []
    posts = asyncio.run(_collect(pages))
    now = time.time()
    want = {a.lower() for a in accounts}
    out, seen = [], set()
    for p in posts:
        if p["code"] in seen or p["code"] in skip:
            continue
        if p.get("reply_to"):  # bỏ bài là bình luận
            continue
        if p["source"].startswith("@") and p["handle"].lower() not in want:  # bỏ bài đăng lại của người khác
            continue
        age_h = (now - p["taken_at"]) / 3600 if p.get("taken_at") else 0
        if max_age_hours and p.get("taken_at") and age_h > max_age_hours:
            continue
        if p["likes_n"] < min_likes or p.get("replies_n", 0) < min_replies:
            continue
        if vi_only and not is_vietnamese(p["text"]):
            continue
        seen.add(p["code"])
        # điểm: tương tác, ưu tiên bài mới; bài nhắc tới từ khóa đang hot được nhân đôi
        p["score"] = (p["likes_n"] + 3 * p.get("replies_n", 0)) / (max(age_h, 1) ** 0.5)
        txt = _norm(p["text"])
        p["topic"] = next((t for t in trends if _norm(t) in txt), "")
        if p["source"].startswith("chủ đề"):
            p["topic"] = p["topic"] or p["source"][8:-1]
        if p["topic"]:
            p["score"] *= 2
        p["url"] = f"https://www.threads.com/@{p['handle']}/post/{p['code']}"
        out.append(p)
    out.sort(key=lambda p: p["score"], reverse=True)
    return out


if __name__ == "__main__":
    import argparse

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--accounts", default="")
    ap.add_argument("--topics", default="")
    ap.add_argument("--min-likes", type=int, default=0)
    ap.add_argument("--min-replies", type=int, default=0)
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--auto", action="store_true", help="tự lọc chủ đề hot")
    ap.add_argument("--vi", action="store_true", help="chỉ bài tiếng Việt")
    a = ap.parse_args()
    split = lambda s: [x.strip().lstrip("@") for x in s.split(",") if x.strip()]
    for p in find_hot(split(a.accounts), split(a.topics), a.min_likes, a.min_replies, a.hours,
                      auto_hot=a.auto, vi_only=a.vi)[:20]:
        print(f"{p['score']:8.0f}  ♥{p['likes_n']:<7} 💬{p.get('replies_n', 0):<5} [{p.get('topic', '')}] {p['url']}  {p['text'][:50]!r}")
