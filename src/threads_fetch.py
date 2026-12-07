"""Lấy bài viết và bình luận từ một link Threads bằng trình duyệt ẩn (Playwright).

    python src/threads_fetch.py https://www.threads.com/@ten/post/ABC123
    python src/threads_fetch.py --login        # mở cửa sổ để đăng nhập Threads (lưu lại cho lần sau)

Threads nhúng dữ liệu bài viết dưới dạng JSON trong trang và trong các phản hồi GraphQL;
hàm này gom hết JSON đó, tìm các "thread_items" và lấy tên, nội dung, số tim.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / ".threads-profile"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")


def fmt_count(n) -> str:
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "M"
    if n >= 1000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "K"
    return str(n)


def fmt_age(ts) -> str:
    try:
        s = max(0, time.time() - int(ts))
    except (TypeError, ValueError):
        return ""
    if s < 3600:
        return f"{max(1, int(s // 60))} phút"
    if s < 86400:
        return f"{int(s // 3600)} giờ"
    if s < 86400 * 7:
        return f"{int(s // 86400)} ngày"
    return time.strftime("%d/%m/%Y", time.localtime(int(ts)))


def walk(obj, found: list):
    """Tìm mọi dict 'post' có caption + user trong cây JSON."""
    if isinstance(obj, dict):
        if "thread_items" in obj and isinstance(obj["thread_items"], list):
            for it in obj["thread_items"]:
                p = it.get("post") if isinstance(it, dict) else None
                if isinstance(p, dict):
                    found.append(p)
        for v in obj.values():
            walk(v, found)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, found)


def to_post(p: dict) -> dict | None:
    user = p.get("user") or {}
    cap = p.get("caption") or {}
    text = cap.get("text") if isinstance(cap, dict) else None
    if not text:
        frags = ((p.get("text_post_app_info") or {}).get("text_fragments") or {}).get("fragments") or []
        text = "".join(f.get("plaintext", "") for f in frags if isinstance(f, dict))
    if not text or not user.get("username"):
        return None
    info = p.get("text_post_app_info") or {}
    return {
        "id": str(p.get("pk") or p.get("id") or ""),
        "code": p.get("code") or "",
        "handle": user.get("username"),
        "verified": bool(user.get("is_verified")),
        "text": text.strip(),
        "likes": fmt_count(p.get("like_count")),
        "likes_n": int(p.get("like_count") or 0),
        "replies": fmt_count(info.get("direct_reply_count")),
        "time": fmt_age(p.get("taken_at")),
        "reply_to": ((info.get("reply_to_author") or {}).get("username") or ""),
    }


def parse_blobs(blobs: list[str], url: str) -> dict:
    found: list = []
    for b in blobs:
        for chunk in (b,) if b.lstrip().startswith(("{", "[")) else ():
            try:
                walk(json.loads(chunk), found)
            except Exception:
                pass
        if not found and "thread_items" in b:
            # JSON lẫn trong text: thử cắt từng đối tượng
            for m in re.finditer(r'\{"thread_items".*?\]\}', b):
                try:
                    walk(json.loads(m.group(0)), found)
                except Exception:
                    pass
    posts, seen = [], set()
    for p in found:
        q = to_post(p)
        if q and q["id"] not in seen:
            seen.add(q["id"])
            posts.append(q)
    m = re.search(r"/post/([\w-]+)", url)
    code = m.group(1) if m else ""
    main = next((p for p in posts if code and p["code"] == code), posts[0] if posts else None)
    if not main:
        return {"main": None, "replies": []}
    replies = [p for p in posts if p is not main and p["handle"] and p["id"] != main["id"]]
    # bỏ các bài trong chuỗi của chính tác giả đứng trước bài chính
    return {"main": main, "replies": replies}


async def _fetch(url: str, headless: bool = True, scrolls: int = 6) -> dict:
    from playwright.async_api import async_playwright

    blobs: list[str] = []
    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(
            str(PROFILE), headless=headless, user_agent=UA, locale="vi-VN", viewport={"width": 1200, "height": 1600}
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        async def on_resp(r):
            if "graphql" in r.url or "/api/" in r.url:
                try:
                    blobs.append(await r.text())
                except Exception:
                    pass

        page.on("response", on_resp)
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        for _ in range(scrolls):
            await page.mouse.wheel(0, 2500)
            await page.wait_for_timeout(1200)
        for t in await page.locator('script[type="application/json"]').all_text_contents():
            if "thread_items" in t:
                blobs.append(t)
        await ctx.close()
    return parse_blobs(blobs, url)


def fetch(url: str, scrolls: int = 6) -> dict:
    return asyncio.run(_fetch(url, scrolls=scrolls))


async def _login():
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        ctx = await pw.chromium.launch_persistent_context(str(PROFILE), headless=False, user_agent=UA, locale="vi-VN")
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto("https://www.threads.com/login")
        print("Đăng nhập Threads trong cửa sổ vừa mở, xong thì đóng cửa sổ đó.")
        try:
            await page.wait_for_event("close", timeout=0)
        except Exception:
            pass
        await ctx.close()


def login():
    asyncio.run(_login())


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--login" in sys.argv:
        login()
    else:
        if "--debug" in sys.argv:
            import builtins
            r = fetch(sys.argv[1])
            for q in [r["main"]] + r["replies"]:
                if q:
                    print(q["code"], q["handle"], "->", q["reply_to"], q["likes_n"], q["text"][:50].replace("\n", " "))
        else:
            print(json.dumps(fetch(sys.argv[1]), ensure_ascii=False, indent=1))
