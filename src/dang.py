"""Đăng một video lên danh sách nơi đăng (vd ["tiktok", "youtube", "youtube:kenh2"]) và ghi kết quả vào bản ghi."""
from __future__ import annotations

import time
import traceback
from pathlib import Path

import publish
import theo_doi


def post_to(targets: list[str], video: Path, meta: dict, cfg: dict, rec: dict, lines: list[str]) -> bool:
    """Trả về True nếu có lỗi."""
    failed = False
    for target in targets:
        name, acc = publish.split_target(target)
        key = publish.target_key(target)
        if key in (rec.get("posts") or {}):
            continue
        try:
            mod = publish.get(name)
        except KeyError:
            lines.append(f"- ⚠️ Không biết nền tảng `{target}`")
            continue
        miss = publish.missing_secrets(mod, acc)
        if miss:
            lines.append(f"- ⏭ {publish.label(key)}: chưa kết nối ({', '.join(miss)}), không đăng.")
            continue
        try:
            r = mod.publish(video, meta, cfg, acc)
            link = f" {r['url']}" if r.get("url") else ""
            lines.append(f"- 📤 {publish.label(key)}: {r['note']}{link}")
            rec.setdefault("posts", {})[key] = {"id": r.get("id", ""), "url": r.get("url", ""), "at": time.time(),
                                                "views": 0}
            theo_doi.log("posted", id=rec["id"], target=key, url=r.get("url", ""))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            lines.append(f"- ❌ {publish.label(key)}: {e}")
            theo_doi.log("error", id=rec["id"], where=key, msg=str(e)[:300])
            failed = True
    return failed
