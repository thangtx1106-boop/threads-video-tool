"""Dùng Claude (API của Anthropic, cần ANTHROPIC_API_KEY trong auto/khoa.env) viết tiếp Phần 2/3.

AI viết lời dẫn của CHÍNH KÊNH BẠN (tóm tắt, bình luận, kể tiếp diễn biến dựa trên bài gốc và bình luận),
không giả làm người dùng Threads.
"""
from __future__ import annotations

import os
import re

MODEL = "claude-sonnet-5-5"

PROMPT = """Bạn viết lời dẫn cho video ngắn dạng "đọc bài Threads" trên TikTok/YouTube Shorts, bằng tiếng Việt.
Video Phần 1 đọc bài gốc và các bình luận bên dưới đã được nhiều người xem. Hãy viết lời dẫn cho Phần {part},
do chính kênh nói (không giả làm người dùng khác, không bịa tên người hay sự kiện có thật không có trong dữ liệu):
- bám vào bài gốc và các bình luận, có thể tóm tắt các luồng ý kiến, nêu góc nhìn mới, đặt câu hỏi cho người xem;
- {n} đoạn, mỗi đoạn 1–3 câu ngắn, dễ đọc thành tiếng; đoạn cuối mời người xem bình luận ý kiến;
- không dùng từ ngữ thô tục, không nội dung nhạy cảm; không emoji; không đánh số đoạn;
- chỉ trả về các đoạn, mỗi đoạn cách nhau một dòng trống.

BÀI GỐC (@{author}):
{text}

MỘT SỐ BÌNH LUẬN:
{comments}
"""


def ready() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def write_next(main: dict, replies: list[dict], part: int, n: int = 6, model: str = "") -> list[str]:
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"].strip())
    comments = "\n".join(f"- {r.get('text', '').strip()[:300]}" for r in replies[:25] if r.get("text")) or "(không có)"
    resp = client.beta.messages.create(
        model=model or MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": PROMPT.format(
            part=part, n=n, author=main.get("handle", ""), text=main.get("text", "").strip()[:3000], comments=comments)}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("AI từ chối viết phần tiếp cho bài này.")
    text = "".join(b.text for b in resp.content if b.type == "text")
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text)]
    return [p for p in paras if len(p) > 3][: n + 2]
