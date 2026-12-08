"""Bật / tắt chạy tự động theo lịch (đổi dòng bat: trong auto/cau-hinh.txt)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from auto_run import load_config, load_keys  # noqa: E402
from bao_cao import _set_bat, is_on  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
load_keys()
cfg = load_config()
arg = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
new = {"bat": True, "on": True, "tat": False, "off": False}.get(arg, not is_on(cfg))
_set_bat("yes" if new else "no")
print("▶️  ĐÃ BẬT chạy tự động theo lịch." if new else "⏸  ĐÃ TẮT chạy tự động. Bấm lại file này để bật.")
try:
    import telegram

    if telegram.ready():
        telegram.send("▶️ Tự động đã được BẬT từ máy tính." if new else "⏸ Tự động đã được TẮT từ máy tính.")
except Exception:
    pass
