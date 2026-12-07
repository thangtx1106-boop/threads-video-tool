#!/usr/bin/env python3
"""Tạo video dọc 9:16 từ một kịch bản dạng thread (bài viết + bình luận).

Cách dùng:
    python src/make_video.py scripts/vi-du.txt -o out/vi-du.mp4
    python src/make_video.py --url https://www.threads.com/@user/post/XXXX -o out/post.mp4

Định dạng kịch bản: xem README.md.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
FPS = 30

# ---------------------------------------------------------------- data model


@dataclass
class Post:
    handle: str = "nguoidung"
    name: str = ""
    text: str = ""
    likes: str = ""
    replies: str = ""
    time: str = ""
    verified: bool = False
    avatar: str = ""  # đường dẫn ảnh (tùy chọn)
    speak: str = ""  # câu đọc thay cho text (tùy chọn)


@dataclass
class Script:
    title: str = ""
    voice: str = "vi-VN-HoaiMyNeural"
    rate: str = "+10%"
    theme: str = "dark"
    background: str = ""
    music: str = ""
    card_x: str = "50"  # tâm thẻ theo % chiều ngang
    card_y: str = "50"  # tâm thẻ theo % chiều dọc
    card_size: str = "89"  # bề rộng thẻ theo % khung hình
    hide_names: str = "no"
    alt_voice: str = "no"  # đổi giọng giữa các bình luận
    voice2: str = ""
    music_volume: str = "25"  # %
    transition: str = "random"  # random | fade | slide-up | slide-left | slide-right | drop | none
    meme: str = "random"  # random (thư mục assets/memes) | none | tên file
    meme_every: str = "2"  # chèn meme sau mỗi N thẻ
    meme_max_sec: str = "3"  # meme dài tối đa (giây)
    top: str = "10"  # chỉ lấy N bình luận nhiều tim nhất (0 = tất cả)
    order: str = "likes"  # original | likes | random
    posts: list[Post] = field(default_factory=list)


HEADER_KEYS = {"title", "voice", "rate", "theme", "background", "music", "card_x", "card_y", "card_size",
               "hide_names", "alt_voice", "voice2", "music_volume", "transition", "top", "order",
               "meme", "meme_every", "meme_max_sec"}
POST_KEYS = {"likes", "replies", "time", "verified", "avatar", "speak", "name"}


def parse_script(raw: str) -> Script:
    """Kịch bản = header (key: value) + các khối bài viết ngăn cách bởi dòng '---'."""
    sc = Script()
    blocks = re.split(r"^\s*-{3,}\s*$", raw.replace("\r\n", "\n"), flags=re.M)
    for block in blocks:
        lines = block.strip("\n").split("\n")
        # bỏ comment
        lines = [l for l in lines if not l.lstrip().startswith("#")]
        if not any(l.strip() for l in lines):
            continue
        # header chung (khối không có dòng @)
        if not any(l.strip().startswith("@") for l in lines):
            is_header = all(
                (not l.strip()) or (":" in l and l.split(":", 1)[0].strip().lower() in HEADER_KEYS)
                for l in lines
            )
            if is_header:
                for l in lines:
                    if ":" in l:
                        k, v = l.split(":", 1)
                        setattr(sc, k.strip().lower(), v.strip())
                continue
        p = Post()
        body: list[str] = []
        started = False
        for l in lines:
            s = l.strip()
            if not started and not s:
                continue
            if not started and s.startswith("@"):
                # @handle | Tên hiển thị
                head = s[1:]
                if "|" in head:
                    h, n = head.split("|", 1)
                    p.handle, p.name = h.strip(), n.strip()
                else:
                    p.handle = head.strip()
                if p.handle.endswith("✓") or p.handle.endswith("✔"):
                    p.handle = p.handle[:-1].strip()
                    p.verified = True
                started = True
                continue
            m = re.match(r"^(\w+)\s*:\s*(.*)$", s)
            if m and m.group(1).lower() in POST_KEYS and not body:
                k, v = m.group(1).lower(), m.group(2).strip()
                if k == "verified":
                    p.verified = v.lower() in ("1", "true", "yes", "co", "có", "x")
                else:
                    setattr(p, k, v)
                started = True
                continue
            started = True
            body.append(l.rstrip())
        p.text = "\n".join(body).strip()
        if p.text:
            sc.posts.append(p)
    return sc


def fetch_threads_post(url: str) -> Script:
    """Lấy nội dung bài chính từ link Threads (qua thẻ meta og:*). Chỉ là best-effort."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        page = r.read().decode("utf-8", "replace")
        url = r.geturl() or url  # link /share/ chuyển hướng sang link bài thật

    def meta(prop: str) -> str:
        m = re.search(
            r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(prop), page
        ) or re.search(
            r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % re.escape(prop), page
        )
        return html.unescape(m.group(1)) if m else ""

    desc = meta("og:description") or meta("description")
    title = meta("og:title")
    m = re.search(r"/@([\w.]+)", url) or re.search(r"\(@([\w.]+)\)", meta("og:title")) or re.search(
        r'<link[^>]+rel="canonical"[^>]+href="[^"]*/@([\w.]+)', page)
    handle = m.group(1) if m else "nguoidung"
    name = re.sub(r"\s*\(@[\w.]+\).*$", "", title).strip() or handle
    if not desc:
        raise SystemExit(
            "Không đọc được nội dung từ link (Threads có thể đã chặn). Hãy dán nội dung vào kịch bản."
        )
    sc = Script()
    sc.posts.append(Post(handle=handle, name=name, text=desc))
    return sc


# ---------------------------------------------------------------- fonts

FONT_CANDIDATES = {
    "regular": [
        ROOT / "assets/fonts/BeVietnamPro-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ],
    "bold": [
        ROOT / "assets/fonts/BeVietnamPro-SemiBold.ttf",
        ROOT / "assets/fonts/BeVietnamPro-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ],
    "emoji": [
        ROOT / "assets/fonts/NotoColorEmoji.ttf",
        "C:/Windows/Fonts/seguiemj.ttf",
        "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
        "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    ],
}


def _find(kind: str) -> str | None:
    for c in FONT_CANDIDATES[kind]:
        if Path(c).exists():
            return str(c)
    return None


_font_cache: dict = {}


def font(kind: str, size: int):
    key = (kind, size)
    if key not in _font_cache:
        path = _find(kind)
        if path is None:
            _font_cache[key] = ImageFont.load_default(size)
        elif kind == "emoji":
            _font_cache[key] = ImageFont.truetype(path, 109)  # Noto Color Emoji chỉ có size 109
        else:
            _font_cache[key] = ImageFont.truetype(path, size)
    return _font_cache[key]


EMOJI_RE = re.compile(
    "(?:[\U0001F1E6-\U0001F1FF]{2})"  # cờ
    "|(?:[\U0001F300-\U0001FAFF☀-➿⬀-⯿⌀-⏿]"
    "(?:️)?(?:\U0001F3FB-\U0001F3FF)?(?:‍[\U0001F300-\U0001FAFF☀-➿](?:️)?)*)"
)


def split_runs(text: str):
    """Tách chuỗi thành các đoạn (is_emoji, s)."""
    out, pos = [], 0
    for m in EMOJI_RE.finditer(text):
        if m.start() > pos:
            out.append((False, text[pos : m.start()]))
        out.append((True, m.group(0)))
        pos = m.end()
    if pos < len(text):
        out.append((False, text[pos:]))
    return out


def _emoji_img(e: str, size: int):
    path = _find("emoji")
    if not path:
        return None
    f = font("emoji", 109)
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    try:
        d.text((0, 0), e, font=f, embedded_color=True)
    except Exception:
        return None
    bbox = im.getbbox()
    if not bbox:
        return None
    im = im.crop(bbox)
    s = int(size * 1.05)
    ratio = s / max(im.height, 1)
    return im.resize((max(1, int(im.width * ratio)), s), Image.LANCZOS)


def text_width(s: str, f, size: int) -> float:
    w = 0.0
    for is_e, chunk in split_runs(s):
        if is_e:
            w += size * 1.15
        else:
            w += f.getlength(chunk)
    return w


def draw_rich(img: Image.Image, xy, s: str, f, size: int, fill):
    d = ImageDraw.Draw(img)
    x, y = xy
    for is_e, chunk in split_runs(s):
        if is_e:
            em = _emoji_img(chunk, size)
            if em is not None:
                img.alpha_composite(em, (int(x), int(y + size * 0.08)))
            x += size * 1.15
        else:
            d.text((x, y), chunk, font=f, fill=fill)
            x += f.getlength(chunk)


def wrap(text: str, f, size: int, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append("")
            continue
        cur = ""
        for word in para.split(" "):
            cand = (cur + " " + word) if cur else word
            if text_width(cand, f, size) <= max_w:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            # từ quá dài -> cắt theo ký tự
            while text_width(word, f, size) > max_w:
                i = len(word)
                while i > 1 and text_width(word[:i], f, size) > max_w:
                    i -= 1
                lines.append(word[:i])
                word = word[i:]
            cur = word
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- card render

THEMES = {
    "dark": dict(card=(16, 16, 18, 255), text=(243, 245, 247), sub=(119, 119, 128), line=(52, 52, 58), accent=(0, 149, 246)),
    "light": dict(card=(255, 255, 255, 255), text=(16, 16, 18), sub=(130, 130, 138), line=(222, 222, 226), accent=(0, 149, 246)),
}

PALETTE = [(255, 99, 132), (255, 159, 64), (255, 205, 86), (75, 192, 192), (54, 162, 235), (153, 102, 255), (46, 204, 113), (231, 76, 60)]


def make_avatar(p: Post, size: int) -> Image.Image:
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    src = None
    if p.avatar:
        ap = Path(p.avatar)
        if not ap.is_absolute():
            ap = ROOT / ap
        if ap.exists():
            src = Image.open(ap).convert("RGB")
            m = min(src.size)
            src = src.crop(((src.width - m) // 2, (src.height - m) // 2, (src.width + m) // 2, (src.height + m) // 2)).resize((size, size), Image.LANCZOS)
    if src is None:
        h = int(hashlib.md5(p.handle.encode()).hexdigest(), 16)
        c1 = PALETTE[h % len(PALETTE)]
        c2 = PALETTE[(h // 7) % len(PALETTE)]
        src = Image.new("RGB", (size, size))
        d = ImageDraw.Draw(src)
        for i in range(size):
            t = i / size
            d.line([(0, i), (size, i)], fill=tuple(int(c1[k] * (1 - t) + c2[k] * t) for k in range(3)))
        initial = (p.name or p.handle or "?")[0].upper()
        f = font("bold", int(size * 0.45))
        bb = d.textbbox((0, 0), initial, font=f)
        d.text(((size - (bb[2] - bb[0])) / 2 - bb[0], (size - (bb[3] - bb[1])) / 2 - bb[1]), initial, font=f, fill="white")
    out = Image.new("RGBA", (size, size))
    out.paste(src, (0, 0), mask)
    return out


def draw_icon_heart(d, x, y, s, col, w=4):
    # trái tim đơn giản bằng 2 cung + 2 đường
    r = s / 4
    d.arc((x, y, x + 2 * r, y + 2 * r), 140, 360, fill=col, width=w)
    d.arc((x + 2 * r, y, x + 4 * r, y + 2 * r), 180, 40, fill=col, width=w)
    d.line((x + 0.25 * r, y + 1.6 * r, x + 2 * r, y + 3.6 * r), fill=col, width=w)
    d.line((x + 3.75 * r, y + 1.6 * r, x + 2 * r, y + 3.6 * r), fill=col, width=w)


def draw_icon_bubble(d, x, y, s, col, w=4):
    d.ellipse((x, y, x + s, y + s * 0.9), outline=col, width=w)
    d.line((x + s * 0.15, y + s * 0.7, x, y + s), fill=col, width=w)


def draw_icon_repost(d, x, y, s, col, w=4):
    d.rounded_rectangle((x, y + s * 0.2, x + s, y + s * 0.8), radius=int(s * 0.25), outline=col, width=w)
    d.polygon([(x + s * 0.65, y + s * 0.05), (x + s * 0.85, y + s * 0.2), (x + s * 0.65, y + s * 0.35)], fill=col)


def draw_icon_send(d, x, y, s, col, w=4):
    d.polygon([(x, y + s * 0.1), (x + s, y + s * 0.5), (x, y + s * 0.9), (x + s * 0.2, y + s * 0.5)], outline=col, width=w)


def truthy(v) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "y", "co", "có", "x", "on")


def parse_count(v: str) -> float:
    """'12,4K' -> 12400, '1.2M' -> 1200000, '856' -> 856."""
    v = (v or "").strip().upper().replace(" ", "")
    m = re.match(r"^([\d.,]+)([KMN]?)", v)
    if not m:
        return 0
    num, unit = m.group(1), m.group(2)
    if unit:
        num = num.replace(",", ".")
    else:
        num = num.replace(",", "").replace(".", "")
    try:
        x = float(num)
    except ValueError:
        return 0
    return x * {"K": 1e3, "N": 1e3, "M": 1e6}.get(unit, 1)


def select_posts(sc: Script) -> list[Post]:
    """Bài chính luôn đứng đầu; bình luận lọc top N theo tim và sắp xếp."""
    if not sc.posts:
        return []
    main, replies = sc.posts[0], list(sc.posts[1:])
    n = int(float(sc.top or 0))
    if n > 0:
        keep = sorted(replies, key=lambda p: parse_count(p.likes), reverse=True)[:n]
        replies = [p for p in replies if p in keep]
    if sc.order == "likes":
        replies.sort(key=lambda p: parse_count(p.likes), reverse=True)
    elif sc.order == "random":
        random.shuffle(replies)
    return [main] + replies


def render_card(p: Post, theme: str, card_w: int = 960, max_h: int = 1500, is_reply: bool = False,
                hide_name: bool = False) -> Image.Image:
    th = THEMES.get(theme, THEMES["dark"])
    pad = 44
    av = 96
    text_x = pad + av + 28
    text_w = card_w - text_x - pad
    # tự giảm cỡ chữ nếu bài quá dài
    for size in (50, 46, 42, 38, 35, 32, 29, 26, 23):
        f = font("regular", size)
        lines = wrap(p.text, f, size, text_w)
        lh = int(size * 1.38)
        body_h = len(lines) * lh
        total = pad + 62 + body_h + 36 + 50 + pad
        if total <= max_h:
            break
    card = Image.new("RGBA", (card_w, total), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, card_w - 1, total - 1), radius=40, fill=th["card"])
    if hide_name:
        d.ellipse((pad, pad, pad + av, pad + av), fill=th["line"])
    else:
        card.alpha_composite(make_avatar(p, av), (pad, pad))

    # tên + tích + thời gian
    fb = font("bold", 40)
    name = p.handle
    x = text_x
    if hide_name:
        d.rounded_rectangle((x, pad + 8, x + 220, pad + 40), radius=16, fill=th["line"])
        x += 232
    else:
        draw_rich(card, (x, pad), name, fb, 40, th["text"])
        x += text_width(name, fb, 40) + 12
    if p.verified:
        cy = pad + 25
        d.ellipse((x, cy - 15, x + 30, cy + 15), fill=th["accent"])
        d.line((x + 8, cy, x + 13, cy + 6, x + 23, cy - 6), fill="white", width=4)
        x += 42
    if p.time:
        d.text((x, pad + 2), p.time, font=font("regular", 38), fill=th["sub"])
    d.text((card_w - pad - 50, pad - 6), "···", font=font("bold", 40), fill=th["sub"])

    y = pad + 62
    for ln in lines:
        draw_rich(card, (text_x, y), ln, f, size, th["text"])
        y += lh

    # hàng icon
    y += 30
    ix = text_x
    s = 42
    col = th["text"]
    draw_icon_heart(d, ix, y, s, col)
    ix += s + 14
    if p.likes:
        d.text((ix, y), p.likes, font=font("regular", 34), fill=th["sub"])
        ix += font("regular", 34).getlength(p.likes) + 26
    else:
        ix += 26
    draw_icon_bubble(d, ix, y, s * 0.9, col)
    ix += s + 14
    if p.replies:
        d.text((ix, y), p.replies, font=font("regular", 34), fill=th["sub"])
        ix += font("regular", 34).getlength(p.replies) + 26
    else:
        ix += 26
    draw_icon_repost(d, ix, y, s, col)
    ix += s + 40
    draw_icon_send(d, ix, y, s * 0.9, col)

    # bóng đổ
    shadow = Image.new("RGBA", (card_w + 80, total + 80), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((40, 50, card_w + 40, total + 40), radius=40, fill=(0, 0, 0, 140))
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    shadow.alpha_composite(card, (40, 40))
    return shadow


# ---------------------------------------------------------------- audio / video


async def _tts(text: str, voice: str, rate: str, out: Path):
    import edge_tts

    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def reading_time(text: str) -> float:
    """Thời gian hiển thị khi không có giọng đọc (~3 từ/giây, tối thiểu 3s)."""
    return max(3.0, len(text.split()) / 3.0)


def make_silence(path: Path, seconds: float):
    run(["ffmpeg", "-y", "-hide_banner", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-t", f"{seconds:.2f}", "-c:a", "libmp3lame", "-q:a", "6", str(path)])


def tts_with_fallback(text: str, voice: str, rate: str, out: Path):
    if not re.search(r"\w", text):  # chỉ có emoji/dấu câu: không có gì để đọc
        make_silence(out, 2.0)
        return
    for attempt in range(3):
        try:
            asyncio.run(_tts(text, voice, rate, out))
            if out.exists() and out.stat().st_size > 0:
                return
        except Exception as e:  # mạng chập chờn
            print(f"[!] Edge TTS lỗi ({e}), thử lại...")
    try:  # dự phòng: Google TTS
        from gtts import gTTS

        gTTS(text, lang=voice.split("-")[0] or "vi").save(str(out))
        print("[i] Dùng giọng Google TTS dự phòng")
        return
    except Exception as e:
        print(f"[!] Google TTS cũng lỗi ({e})")
    if os.environ.get("ALLOW_SILENT") == "1":
        print("[!] Không có giọng đọc, dùng khoảng lặng")
        make_silence(out, reading_time(text))
        return
    raise SystemExit("Không tạo được giọng đọc.")


def clean_for_speech(text: str) -> str:
    t = EMOJI_RE.sub(" ", text)
    t = re.sub(r"https?://\S+", " đường link ", t)
    t = re.sub(r"[#@](\w+)", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t or "..."


def ffmpeg_bin() -> str:
    """ffmpeg trong PATH, hoặc bản đóng gói sẵn của imageio-ffmpeg (Windows không cần cài)."""
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit("Không tìm thấy ffmpeg. Chạy: pip install imageio-ffmpeg")


def run(cmd: list[str]):
    if cmd and cmd[0] == "ffmpeg":
        cmd = [ffmpeg_bin(), *cmd[1:]]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-3000:])
        raise SystemExit(f"Lệnh lỗi: {' '.join(cmd[:4])} ...")
    return r.stdout


def duration(path: Path) -> float:
    # đọc "Duration: 00:00:03.12" từ ffmpeg -i (không cần ffprobe)
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", r.stderr)
    if not m:
        raise SystemExit(f"Không đọc được độ dài của {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def resolve_asset(value: str, folder: str, exts: tuple[str, ...]) -> Path | None:
    """value: đường dẫn cụ thể, 'none', hoặc rỗng (= chọn ngẫu nhiên trong assets/<folder>)."""
    if value and value.lower() in ("none", "khong", "không", "off"):
        return None
    if value and re.match(r"^https?://", value):
        return download_media(value, folder)
    if value:
        p = Path(value)
        if not p.is_absolute() and not p.exists() and not (ROOT / p).exists():
            p = Path("assets") / folder / value  # cho phép chỉ ghi tên file
        if not p.is_absolute():
            p = ROOT / p
        if p.exists():
            return p
        print(f"[!] Không thấy file {value}, bỏ qua.")
        return None
    d = ROOT / "assets" / folder
    files = sorted(f for f in d.glob("*") if f.suffix.lower() in exts) if d.exists() else []
    return random.choice(files) if files else None


DIRECT_EXT = (".mp4", ".mov", ".webm", ".mkv", ".jpg", ".jpeg", ".png", ".mp3", ".m4a", ".wav", ".ogg", ".aac")


def download_media(url: str, folder: str) -> Path | None:
    """Tải video/nhạc từ link. Link trực tiếp tải thẳng, còn lại (YouTube, TikTok...) dùng yt-dlp."""
    cache = Path(tempfile.gettempdir()) / "tvid_dl"
    cache.mkdir(exist_ok=True)
    key = hashlib.md5(url.encode()).hexdigest()[:12]
    path_part = url.split("?", 1)[0].lower()
    try:
        if path_part.endswith(DIRECT_EXT):
            out = cache / f"{key}{Path(path_part).suffix}"
            if not out.exists():
                print(f"[i] Tải {url}")
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=120) as r, open(out, "wb") as f:
                    shutil.copyfileobj(r, f)
            return out
        audio = folder == "music"
        fmt = "bestaudio/best" if audio else "bestvideo[height<=1920][ext=mp4]+bestaudio/best[ext=mp4]/best"
        print(f"[i] Tải bằng yt-dlp: {url}")
        cmd = [sys.executable, "-m", "yt_dlp", "-q", "--no-playlist", "--no-warnings", "-f", fmt,
               "-o", str(cache / f"{key}.%(ext)s"), url]
        if not audio:
            cmd[5:5] = ["--merge-output-format", "mp4"]
        subprocess.run(cmd, check=True, timeout=600)
        got = sorted(cache.glob(f"{key}.*"))
        if got:
            return got[0]
    except Exception as e:
        print(f"[!] Không tải được {url}: {e}")
    print("[!] Bỏ qua, dùng nền mặc định.")
    return None


def gradient_bg(path: Path, seed: str):
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    c1 = PALETTE[h % len(PALETTE)]
    c2 = PALETTE[(h // 11) % len(PALETTE)]
    small = Image.new("RGB", (W // 8, H // 8))
    d = ImageDraw.Draw(small)
    for i in range(small.height):
        t = i / small.height
        d.line([(0, i), (small.width, i)], fill=tuple(int((c1[k] * (1 - t) + c2[k] * t) * 0.55) for k in range(3)))
    small.resize((W, H), Image.BICUBIC).save(path)


MEME_EXT = (".mp4", ".mov", ".webm", ".mkv", ".gif", ".jpg", ".jpeg", ".png", ".webp")


def has_audio(path: Path) -> bool:
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    return "Audio:" in r.stderr


TRANSITIONS = ["fade", "slide-up", "slide-left", "slide-right", "drop", "none"]


def build_video(sc: Script, out_path: Path, keep_tmp: bool = False):
    if not sc.posts:
        raise SystemExit("Kịch bản không có bài viết nào.")
    tmp = Path(tempfile.mkdtemp(prefix="tvid_"))
    print(f"[i] {len(select_posts(sc))} thẻ, giọng {sc.voice}, thư mục tạm {tmp}")

    # 1) ảnh thẻ + giọng đọc
    segs = []
    posts = select_posts(sc)
    hide = truthy(sc.hide_names)
    size_pct = min(100.0, max(30.0, float(sc.card_size or 89)))
    target_w = int(W * size_pct / 100)
    voice2 = sc.voice2 or ("vi-VN-NamMinhNeural" if "HoaiMy" in sc.voice else "vi-VN-HoaiMyNeural")
    for i, p in enumerate(posts):
        card = render_card(p, sc.theme, is_reply=i > 0, hide_name=hide)
        # card đã có lề bóng 40px mỗi bên; co giãn theo bề rộng mong muốn
        scale = (target_w + 80 * target_w / 960) / card.width
        if abs(scale - 1) > 0.01:
            card = card.resize((int(card.width * scale), int(card.height * scale)), Image.LANCZOS)
        if card.height > H - 40:
            r = (H - 40) / card.height
            card = card.resize((int(card.width * r), H - 40), Image.LANCZOS)
        cpath = tmp / f"card_{i:03d}.png"
        card.save(cpath)
        apath = tmp / f"voice_{i:03d}.mp3"
        speech = clean_for_speech(p.speak or p.text)
        if sc.voice.lower() in ("none", "off", "khong", "không"):
            make_silence(apath, reading_time(p.text))
        else:
            v = voice2 if (truthy(sc.alt_voice) and i % 2 == 1) else sc.voice
            tts_with_fallback(speech, v, sc.rate, apath)
        dur = duration(apath) + 0.6
        segs.append((cpath, apath, dur, card.size))
        print(f"    thẻ {i + 1}: {dur:.1f}s")

    # 1b) meme chèn giữa các thẻ (thư mục assets/memes, ngẫu nhiên)
    memes = []
    if str(sc.meme).lower() not in ("none", "no", "off", "khong", "không", "0"):
        d = ROOT / "assets" / "memes"
        if sc.meme and sc.meme.lower() not in ("random", "yes", "on", "co", "có"):
            one = resolve_asset(sc.meme, "memes", MEME_EXT)
            memes = [one] if one else []
        elif d.exists():
            memes = [f for f in d.glob("*") if f.suffix.lower() in MEME_EXT]
    every = max(1, int(float(sc.meme_every or 2)))
    max_sec = max(0.5, float(sc.meme_max_sec or 3))
    timeline = []  # ("card", seg) | ("meme", path, dur, has_audio)
    for i, seg in enumerate(segs):
        timeline.append(("card", seg))
        if memes and (i + 1) % every == 0 and i < len(segs) - 1:
            mp = random.choice(memes)
            if mp.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                md, has_a = min(2.0, max_sec), False
            else:
                try:
                    md = min(duration(mp), max_sec)
                except SystemExit:
                    continue
                has_a = mp.suffix.lower() not in (".gif",) and has_audio(mp)
            timeline.append(("meme", mp, md, has_a))
            print(f"    meme: {mp.name} ({md:.1f}s)")

    total = sum(e[1][2] if e[0] == "card" else e[2] for e in timeline) + 0.5

    # 2) nền
    bg = resolve_asset(sc.background, "backgrounds", (".mp4", ".mov", ".webm", ".mkv", ".jpg", ".jpeg", ".png"))
    inputs: list[str] = []
    if bg is None:
        gp = tmp / "bg.png"
        gradient_bg(gp, sc.posts[0].text)
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.2f}", "-i", str(gp)]
        bg_chain = "[0:v]scale=%d:%d,setsar=1[bg]" % (W, H)
    elif bg.suffix.lower() in (".jpg", ".jpeg", ".png"):
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.2f}", "-i", str(bg)]
        bg_chain = "[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,gblur=sigma=6,eq=brightness=-0.12[bg]" % (W, H, W, H)
    else:
        bdur = duration(bg)
        start = random.uniform(0, max(0.0, bdur - total)) if bdur > total else 0
        inputs += ["-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", str(bg)]
        bg_chain = "[0:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d,eq=brightness=-0.08[bg]" % (W, H, W, H, FPS)

    # 3) thẻ và meme theo dòng thời gian
    filters = [bg_chain]
    last = "bg"
    t = 0.25
    audio_parts = []  # (input_idx, start_time, volume)
    n_in = 1
    for j, e in enumerate(timeline):
        if e[0] == "meme":
            _, mp, md, has_a = e
            t0, t1 = t, t + md
            ext = mp.suffix.lower()
            if ext in (".jpg", ".jpeg", ".png", ".webp"):
                inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{md + 0.2:.2f}", "-i", str(mp)]
            elif ext == ".gif":
                inputs += ["-ignore_loop", "0", "-t", f"{md + 0.2:.2f}", "-i", str(mp)]
            else:
                inputs += ["-t", f"{md + 0.2:.2f}", "-i", str(mp)]
            idx = n_in
            n_in += 1
            mw = int(W * 0.86)
            filters.append(f"[{idx}:v]fps={FPS},scale={mw}:-2:force_original_aspect_ratio=decrease,format=rgba,"
                           f"fade=t=in:st=0:d=0.15:alpha=1,setpts=PTS-STARTPTS+{t0:.3f}/TB[m{j}]")
            filters.append(f"[{last}][m{j}]overlay=x=(W-w)/2:y=(H-h)/2:enable='between(t,{t0:.3f},{t1:.3f})':eof_action=pass[v{j}]")
            if has_a:
                audio_parts.append((idx, t0, 1.0, md))
            last = f"v{j}"
            t = t1
            continue
        cpath, apath, dur, (cw, ch) = e[1]
        idx = n_in
        n_in += 1
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 0.5:.2f}", "-i", str(cpath)]
        t0, t1 = t, t + dur
        fade = "" if sc.transition == "none" else "fade=t=in:st=0:d=0.3:alpha=1,"
        filters.append(f"[{idx}:v]format=rgba,{fade}setpts=PTS+{t0:.3f}/TB[c{j}]")
        cx = W * float(sc.card_x or 50) / 100
        cy = H * float(sc.card_y or 50) / 100
        x = int(min(max(cx - cw / 2, -40), W - cw + 40))
        ybase = int(min(max(cy - ch / 2, -40), H - ch + 40))
        tr = sc.transition if sc.transition in TRANSITIONS else "random"
        if tr == "random":
            tr = random.choice(TRANSITIONS[:-1])
        k = f"max(0\\,1-(t-{t0:.3f})/0.35)"  # 1 -> 0 trong 0.35s đầu
        k2 = f"({k}*{k})"
        x_expr, y_expr = str(x), str(ybase)
        if tr == "slide-up":
            y_expr = f"{ybase}+120*{k2}"
        elif tr == "drop":
            y_expr = f"{ybase}-160*{k2}"
        elif tr == "slide-left":
            x_expr = f"{x}+{W}*{k2}"
        elif tr == "slide-right":
            x_expr = f"{x}-{W}*{k2}"
        filters.append(
            f"[{last}][c{j}]overlay=x='{x_expr}':y='{y_expr}':enable='between(t,{t0:.3f},{t1:.3f})':eof_action=pass[v{j}]"
        )
        last = f"v{j}"
        inputs += ["-i", str(apath)]
        audio_parts.append((n_in, t0, 1.0, dur))
        n_in += 1
        t = t1

    # 4) âm thanh: giọng đọc + tiếng meme + nhạc nền nhỏ
    alabels = []
    for k_, (aidx, t0, vol, dur_) in enumerate(audio_parts):
        ms = int(t0 * 1000)
        filters.append(f"[{aidx}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{dur_ + 0.1:.2f},"
                       f"volume={vol},adelay={ms}|{ms}[a{k_}]")
        alabels.append(f"[a{k_}]")
    filters.append(f"{''.join(alabels)}amix=inputs={len(alabels)}:normalize=0:dropout_transition=0[voice]")
    n_img = n_in - len(segs)  # giữ tương thích biến cũ (không dùng)
    music = resolve_asset(sc.music, "music", (".mp3", ".m4a", ".wav", ".ogg", ".aac"))
    if music is not None:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        midx = n_in
        filters.append(f"[{midx}:a]aresample=44100,volume={max(0.0, min(100.0, float(sc.music_volume or 25))) / 100 * 0.5:.3f},afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[bgm]")
        filters.append("[voice][bgm]amix=inputs=2:normalize=0:duration=first[aout]")
        aout = "[aout]"
    else:
        aout = "[voice]"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", f"[{last}]", "-map", aout,
        "-t", f"{total:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        str(out_path),
    ]
    print("[i] Đang ghép video...")
    run(cmd)
    # ảnh xem trước (thẻ đầu tiên)
    run(["ffmpeg", "-y", "-hide_banner", "-ss", "1.0", "-i", str(out_path), "-frames:v", "1", str(out_path.with_suffix(".jpg"))])
    if not keep_tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"[✓] Xong: {out_path} ({total:.1f}s)")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Tạo video dọc từ kịch bản dạng thread")
    ap.add_argument("script", nargs="?", help="file kịch bản .txt")
    ap.add_argument("--url", help="link bài Threads (chỉ lấy bài chính)")
    ap.add_argument("--text", help="nội dung nhanh, các bài cách nhau bằng ' || '")
    ap.add_argument("-o", "--out", default="out/video.mp4")
    ap.add_argument("--voice")
    ap.add_argument("--rate")
    ap.add_argument("--theme", choices=list(THEMES))
    ap.add_argument("--background")
    ap.add_argument("--music")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="ghi đè tùy chọn kịch bản, vd --set card_y=35 --set hide_names=yes")
    ap.add_argument("--script-b64", help="nội dung kịch bản mã hóa base64 (dùng cho web)")
    ap.add_argument("--keep-tmp", action="store_true")
    a = ap.parse_args()

    if a.script_b64:
        import base64

        sc = parse_script(base64.b64decode(a.script_b64).decode("utf-8"))
    elif a.script:
        sc = parse_script(Path(a.script).read_text(encoding="utf-8"))
    elif a.url:
        sc = fetch_threads_post(a.url)
    elif a.text:
        sc = Script()
        for i, part in enumerate(a.text.split("||")):
            part = part.strip()
            if not part:
                continue
            m = re.match(r"^@([\w.]+)\s*[:：]\s*(.*)$", part, flags=re.S)
            if m:
                sc.posts.append(Post(handle=m.group(1), text=m.group(2).strip()))
            else:
                sc.posts.append(Post(handle="tacgia" if i == 0 else f"nguoidung{i}", text=part))
    else:
        ap.error("Cần file kịch bản, --url hoặc --text")

    for k in ("voice", "rate", "theme", "background", "music"):
        v = getattr(a, k)
        if v:
            setattr(sc, k, v)
    for kv in a.set:
        if "=" in kv:
            k, v = kv.split("=", 1)
            if k.strip() in HEADER_KEYS:
                setattr(sc, k.strip(), v.strip())
    build_video(sc, Path(a.out), keep_tmp=a.keep_tmp)


if __name__ == "__main__":
    main()
