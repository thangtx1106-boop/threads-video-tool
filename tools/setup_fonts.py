"""Tải font Be Vietnam Pro vào assets/fonts (chạy một lần). Emoji dùng font có sẵn của Windows."""
import urllib.request
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "assets" / "fonts"
D.mkdir(parents=True, exist_ok=True)
FILES = {
    "BeVietnamPro-Regular.ttf": "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-Regular.ttf",
    "BeVietnamPro-SemiBold.ttf": "https://github.com/google/fonts/raw/main/ofl/bevietnampro/BeVietnamPro-SemiBold.ttf",
}
for name, url in FILES.items():
    f = D / name
    if f.exists() and f.stat().st_size > 10000:
        continue
    print(f"Tải font {name}...")
    try:
        urllib.request.urlretrieve(url, f)
    except Exception as e:  # không có font vẫn chạy được, dùng font hệ thống
        print(f"  bỏ qua ({e})")
