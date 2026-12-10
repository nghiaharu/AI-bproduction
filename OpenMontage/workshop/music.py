"""Prepare a quoted Lyria run and place the verified result on the shared mix."""
from copy import deepcopy
import re

from workshop import brand, full_tools, media, production_policy, project
from workshop.project import WorkshopError

MODEL = "lyria-3-pro-preview"
TERMS = "https://cloud.google.com/terms/genai-preview-products"
OUTPUT = "assets/music/workshop-bgm.mp3"


def requested(state):
    mood = (state.get("brand") or {}).get("music")
    brief = str(state.get("musicBrief") or "").strip()
    return mood != brand.NO_MUSIC and not re.match(r"^no music\b", brief, re.I) and bool(mood or brief)


def duration(state):
    frames = project.timeline(project.active_shots(state))["frames"]
    branding = brand.plan_export(state)
    if branding and branding["endCard"]:
        frames += max(1, round(branding["endCardSeconds"] * project.FPS))
    return round(frames / project.FPS, 3)


def inputs(state):
    production_policy.require_plan(state, storyboard=True)
    shots = project.active_shots(state)
    if not shots or not requested(state):
        raise WorkshopError("Cần storyboard và phương án sử dụng nhạc nền.", 409)
    plan = state.get("contentPlan") or {}
    profile = state.get("brand") or {}
    seconds = duration(state)
    timing = project.timeline(shots)
    beats = {f"B{index}": beat for index, beat in enumerate(plan.get("beats", []), 1)}
    cues = []
    for shot, entry in zip(shots, timing["entries"]):
        beat = beats.get(shot.get("beatId")) or {}
        context = " / ".join(str(part)[:180] for part in (
            shot.get("title"), beat.get("role") or beat.get("message"), beat.get("sound")) if part)
        cues.append(f"{entry['start']/project.FPS:.2f}–{entry['end']/project.FPS:.2f}s {context}")
    prompt = (
        f"Compose an original instrumental background score for this {seconds:g}s edit. "
        "No voices, words, choir, humming, vocal chops, quotes or recognizable samples. "
        "Use a restrained arrangement under voice and SFX and resolve naturally at the target duration. "
        f"Customer mood and style: {profile.get('music') or ''}; {profile.get('style') or ''}. "
        f"Concept: {str(plan.get('concept') or '')[:300]}. Storyline: {str(plan.get('storyline') or '')[:380]}. "
        f"Approved score direction: {str(state.get('musicBrief') or '')[:1000]}. "
        f"Post direction: {str(plan.get('postDirection') or '')[:400]}. "
        f"Edit beats: {'; '.join(cues)[:1050]}."
    )
    return {"model": MODEL, "prompt": prompt, "duration_seconds": min(184, max(5, seconds)), "output_path": OUTPUT}


def has_music(state):
    assets = {asset["id"] for asset in state["library"] if asset["kind"] == "audio"}
    return any(t["role"] == "music" and t["volume"] and t["asset"] in assets
               for t in project.audio_mix(state)["tracks"])


def managed(receipt):
    return receipt["name"] == "google_music" and re.fullmatch(
        r"assets/music/workshop-bgm-[0-9a-f]{12}\.mp3", receipt["inputs"].get("output_path", ""))


def prepare(directory, state, regenerate=False):
    params = inputs(state)
    if not regenerate:
        for receipt in full_tools.history(directory):
            if managed(receipt) and receipt["status"] == "prepared" and all(
                receipt["inputs"].get(key) == value for key, value in params.items() if key != "output_path"
            ):
                return receipt
    params["output_path"] = f"assets/music/workshop-bgm-{project.make_id()}.mp3"
    return full_tools.prepare(directory, "google_music", params)


def validate_start(state, receipt):
    current = inputs(state)
    if any(receipt["inputs"].get(k) != current[k] for k in ("model", "prompt", "duration_seconds")):
        raise WorkshopError("Timeline hoặc phương án âm nhạc đã thay đổi. Hãy chuẩn bị lại lượt nhạc.", 409)
    generated = {a["id"] for a in state["library"] if a.get("musicGeneration")}
    if any(t["role"] == "music" and t["volume"] and t["asset"] not in generated
           for t in project.audio_mix(state)["tracks"]):
        raise WorkshopError("Timeline đang dùng nhạc nhập. Hãy tắt lớp đó trước khi tạo nhạc thay thế.", 409)


def place(directory, state, receipt):
    """Link the provider file to the project library without rewriting the source."""
    rid = receipt["id"]
    if any((asset.get("musicGeneration") or {}).get("receipt") == rid for asset in state["library"]):
        return
    if receipt["status"] != "done" or receipt["name"] != "google_music" or receipt["inputs"].get("model") != MODEL:
        raise WorkshopError("Lượt Lyria chưa có kết quả hợp lệ.", 409)
    expected = receipt["inputs"].get("output_path")
    paths = [path for path in receipt.get("files", []) if path == expected and path.endswith(".mp3")]
    if len(paths) != 1:
        raise WorkshopError("Lyria không trả về đúng một tệp nhạc MP3 có thể đưa vào timeline.", 422)
    source = project.local(directory, paths[0])
    seconds = media.probe(source, expect_video=False)["seconds"]
    relative = paths[0]
    if not relative.startswith("assets/music/"):
        from shutil import copyfile
        relative = f"assets/music/workshop-bgm-{rid}.mp3"
        copyfile(source, project.local(directory, relative))
    if seconds <= 0:
        raise WorkshopError("Tệp nhạc Lyria không có thời lượng hợp lệ.", 422)
    length = duration(state)
    asset_id = project.make_id()
    old = {a["id"] for a in state["library"] if a.get("musicGeneration")}
    mix = deepcopy(project.audio_mix(state))
    if any(t["role"] == "music" and t["volume"] and t["asset"] not in old for t in mix["tracks"]):
        raise WorkshopError("Timeline đang dùng nhạc nhập. Kết quả Lyria còn trong Lượt công cụ.", 409)
    # Retain imported tracks and previous AI source files. Replace the active AI layer.
    mix["tracks"] = [t for t in mix["tracks"] if t["role"] != "music" or t["asset"] not in old]
    state["library"].append({"id": asset_id, "name": f"Nhạc AI · {rid}", "role": "music", "kind": "audio",
        "path": relative, "seconds": seconds, "musicGeneration": {
            "provider": "Google Cloud Vertex AI", "model": MODEL, "receipt": rid,
            "requestedSeconds": receipt["inputs"]["duration_seconds"], "sourceSeconds": seconds,
            "terms": TERMS, "rights": "Google Cloud Generative AI Preview terms apply",
        }})
    mix["tracks"].append({"id": project.make_id(), "asset": asset_id, "role": "music", "at": 0,
        "volume": 18, "fadeIn": min(.45, length / 4), "fadeOut": min(1.5, length / 4),
        "loop": seconds < length, "inPoint": 0, "outPoint": length if seconds >= length else None,
        "license": f"Google Cloud Vertex AI {MODEL} · {TERMS}"})
    mix["duckMusic"] = True
    production_policy.validate_audio_mix(state, mix)
    state["audioMix"] = mix
    state["bgmReceipt"] = rid
