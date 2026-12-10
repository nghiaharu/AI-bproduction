"""Read-only Phase 2 routing candidates for approved Web snapshots."""

import json
import unicodedata
from pathlib import Path

# Project-authored Phase 2 routing data from production/order-routes.json.
ROUTES = json.loads(Path(__file__).with_name("phase2-order-routes.json").read_text(encoding="utf-8"))


def _key(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip().casefold()


def analyze_snapshot(snapshot: dict) -> dict:
    form = snapshot.get("phieu") or {}
    summary = snapshot.get("tom_luoc") or {}
    video_type = str(form.get("ten_bo") or "")
    aliases = {"video " + _key(name): name for name in ROUTES if not _key(name).startswith("video ")}
    aliases.update({_key(name): name for name in ROUTES})
    group = aliases.get(_key(video_type))
    route = ROUTES.get(group, {})
    fields = {
        "purpose": summary.get("muc_dich"),
        "audience": summary.get("nguoi_xem"),
        "platform": summary.get("noi_dang"),
    }
    missing = [name for name, value in fields.items() if not value]
    missing.extend(("aiRights", "budget"))
    if not group:
        missing.append("videoType")
    return {
        "videoType": video_type,
        "workflow": group,
        "confirmed": {name: value for name, value in fields.items() if value},
        "missing": missing,
        "candidates": [{"id": key, **rule} for key, rule in route.get("branches", {}).items()],
        "qc": route.get("qc"),
    }
