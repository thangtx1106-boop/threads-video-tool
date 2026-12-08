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
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".venv" / "ms-playwright"))  # trình duyệt nằm trong thư mục tool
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
    """Tìm mọi dict giống một bài viết (có user + caption/pk) trong cây JSON."""
    if isinstance(obj, dict):
        if isinstance(obj.get("user"), dict) and ("caption" in obj or "text_post_app_info" in obj) and (
            obj.get("pk") or obj.get("code") or obj.get("id")
        ):
            found.append(obj)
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
        "replies_n": int(info.get("direct_reply_count") or 0),
        "taken_at": int(p.get("taken_at") or 0),
    }


def parse_blobs(blobs: list[str], url: str, meta: dict | None = None, dom: list | None = None) -> dict:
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
    posts, seen = [], set()
    for p in found:
        q = to_post(p)
        if q and q["id"] not in seen:
            seen.add(q["id"])
            posts.append(q)
    m = re.search(r"/post/([\w-]+)", url)
    code = m.group(1) if m else ""
    hm = re.search(r"/@([\w.]+)", url)
    author = hm.group(1) if hm else ""
    main = next((p for p in posts if code and p["code"] == code), None)
    norm = lambda t: re.sub(r"\s+", " ", t or "").strip()[:60]
    if main is None and meta and meta.get("text"):
        # link /share/ không đổi sang /post/: tìm bài có nội dung trùng thẻ meta
        main = next((p for p in posts if norm(p["text"]) and norm(p["text"]) == norm(meta["text"])), None)
    if main is None and posts:
        # bài được nhiều người trả lời nhất là bài chính
        from collections import Counter

        top = Counter(p["reply_to"] for p in posts if p["reply_to"]).most_common(1)
        if top:
            main = next((p for p in posts if p["handle"] == top[0][0] and not p["reply_to"]), None)
    if main is None and meta and meta.get("text"):
        if not author and dom:
            author = dom[0].get("handle") or ""
        d0 = dom[0] if dom and dom[0].get("handle") == author else {}
        main = {"id": "meta", "code": code, "handle": author or "nguoidung", "verified": bool(d0.get("verified")),
                "text": meta["text"], "likes": d0.get("likes", ""), "likes_n": 0, "replies": "",
                "time": d0.get("time", ""), "reply_to": ""}
    if main is None:
        return {"main": None, "replies": [], "source": "none"}
    # bình luận = bài trả lời tác giả bài chính (hoặc trả lời trong cùng chuỗi)
    # chỉ lấy bình luận trả lời trực tiếp bài chính (bỏ trả lời lồng nhau)
    replies = [p for p in posts if p["id"] != main["id"] and p["reply_to"] == main["handle"]
               and p["handle"] != main["handle"]]
    source = "json"
    if not replies and dom:
        replies = [d for d in dom if d.get("handle") and d.get("text") and norm(d["text"]) != norm(main["text"])
                   and d["handle"] != main["handle"]]
        source = "dom"
    return {"main": main, "replies": replies, "source": source if replies else "main-only"}


DOM_JS = r"""
() => {
  const out = [];
  for (const c of document.querySelectorAll('div[data-pressable-container="true"]')) {
    const a = [...c.querySelectorAll('a[href^="/@"]')].find(x => !x.getAttribute('href').includes('/post/'));
    if (!a) continue;
    const handle = a.getAttribute('href').split('/')[1].replace('@', '');
    const time = c.querySelector('time');
    const timeText = time ? time.innerText.trim() : '';
    const spans = [...c.querySelectorAll('span[dir="auto"]')]
      .filter(s => !s.closest('a') && !s.closest('time') && !s.querySelector('span[dir="auto"]'))
      .map(s => s.innerText.trim())
      .filter(t => t && t !== handle && t !== timeText && !/^\d[\d.,]*\s*[KkMm]?$/.test(t)
                   && !/^(Tác giả|Author|Đã ghim|Pinned|Xem thêm|Dịch|Translate)$/i.test(t));
    const nums = [...c.querySelectorAll('span')].map(s => s.innerText.trim()).filter(t => /^\d[\d.,]*\s*[KkMm]?$/.test(t));
    out.push({handle, text: spans.join('\n').trim(), likes: nums[0] || '', time: timeText, verified: !!c.querySelector('svg[aria-label*="erif"], svg[aria-label*="xác minh"]')});
  }
  return out;
}
"""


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
            if '"user"' in t:
                blobs.append(t)
        meta = {}
        try:
            meta["text"] = await page.get_attribute('meta[property="og:description"]', "content", timeout=2000)
        except Exception:
            pass
        try:
            dom = await page.evaluate(DOM_JS)
        except Exception:
            dom = []
        logged_in = not await page.locator('a[href*="/login"]').count()
        final_url = page.url  # link /share/... sẽ chuyển sang /@ten/post/MA
        if "/post/" not in final_url:
            try:
                canon = await page.get_attribute('link[rel="canonical"]', "href", timeout=2000) or ""
                if "/post/" in canon:
                    final_url = canon
            except Exception:
                pass
        await ctx.close()
    res = parse_blobs(blobs, final_url, meta, dom)
    res["url"] = final_url
    res["logged_in"] = logged_in
    return res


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
            print("source:", r.get("source"), "logged_in:", r.get("logged_in"))
            for q in [r["main"]] + r["replies"]:
                if q:
                    print(q.get("code"), q["handle"], "->", q.get("reply_to"), q.get("likes"), q["text"][:50].replace("\n", " "))
        else:
            print(json.dumps(fetch(sys.argv[1]), ensure_ascii=False, indent=1))
