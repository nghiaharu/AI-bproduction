"""Media import, preview, normalization, and final assembly."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageOps

from tools.audio.audio_mixer import AudioMixer
from tools.video.video_stitch import VideoStitch
from workshop import brand
from workshop.project import FPS, XFADE, WorkshopError, audio_mix, local, make_id, now, selected_take, timeline

SAMPLE_RATE = 48_000
SAMPLES_PER_FRAME = SAMPLE_RATE // FPS
CREATE_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SUBTITLE_TAGS = {"vi": "vie", "en": "eng", "ja": "jpn", "und": "und"}


def media_ready() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def require_media() -> None:
    if not media_ready():
        raise WorkshopError("Thiếu FFmpeg hoặc FFprobe. Hãy mở qua trình khởi động của ứng dụng.", 503)


def command(args: list[str], timeout: int = 240, *, cwd: Path | None = None) -> bytes:
    try:
        result = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=CREATE_FLAGS, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkshopError("Bộ xử lý hình ảnh gặp lỗi hoặc tác vụ đã quá thời gian.", 503) from exc
    if result.returncode:
        reason = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise WorkshopError("FFmpeg: " + " ".join(reason[-3:])[-550:])
    return result.stdout


def ffmpeg(*args: str, timeout: int = 240, cwd: Path | None = None) -> None:
    command(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args], timeout, cwd=cwd)


def number(value, default=0):
    return default if value in (None, "N/A", "0/0") else value


def probe(path: Path, *, expect_video: bool = True) -> dict:
    raw = command(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], 45)
    data = json.loads(raw)
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), {})
    audio = next((s for s in streams if s["codec_type"] == "audio"), {})
    selected = video if expect_video else audio
    if not selected:
        raise WorkshopError("Tệp không có luồng hình hoặc tiếng theo định dạng đã chọn.")
    seconds = float(number(selected.get("duration"), data.get("format", {}).get("duration", 0)))
    if not math.isfinite(seconds) or not 0.2 <= seconds <= 3_600:
        raise WorkshopError("Không đọc được thời lượng tệp hoặc tệp vượt quá 60 phút.")
    return {
        "seconds": round(seconds, 3), "audio": bool(audio), "width": video.get("width"),
        "height": video.get("height"), "codec": video.get("codec_name"),
        "fps": float(Fraction(number(video.get("avg_frame_rate")))),
        "frames": int(number(video.get("nb_frames"))), "audio_rate": int(number(audio.get("sample_rate"))),
        "audio_seconds": float(number(audio.get("duration"), 0)),
    }


def dimensions(aspect: str) -> tuple[int, int]:
    return (720, 1280) if aspect == "9:16" else (1280, 720)


def scale_filter(aspect: str) -> str:
    w, h = dimensions(aspect)
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"


def save_image(source: Path, destination: Path) -> None:
    try:
        with Image.open(source) as original:
            if original.format not in {"PNG", "JPEG", "WEBP"}:
                raise WorkshopError("Hãy dùng ảnh JPG, PNG hoặc WebP.")
            raster = ImageOps.exif_transpose(original).convert("RGB")
            raster.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            raster.save(destination, "JPEG", quality=93, optimize=True)
    except (OSError, Image.DecompressionBombError) as exc:
        raise WorkshopError("Không đọc được ảnh tham chiếu.") from exc


def make_poster(source: Path, destination: Path, seconds: float, width: int = 600) -> None:
    seek = min(max(seconds * 0.32, 0.1), 2.8)
    ffmpeg("-ss", str(seek), "-i", str(source), "-map", "0:v:0",
           "-vf", f"scale={width}:-2", "-frames:v", "1", "-q:v", "3", str(destination), timeout=40)
    if not destination.is_file():
        raise WorkshopError("Không trích xuất được ảnh xem trước.")


def import_take(directory: Path, path: Path, aspect: str, *, source: str, model: str | None = None) -> dict:
    """Validate the video and create a browser-compatible take."""
    data = probe(path)
    if data["seconds"] > 300:
        raise WorkshopError("Mỗi góc quay dài tối đa 5 phút.")
    uid = make_id()
    relative = f"assets/video/{uid}.mp4"
    destination = local(directory, relative)
    thumb = f"assets/images/{uid}-preview.jpg"
    try:
        if path.suffix.lower() == ".mp4" and data["codec"] == "h264":
            ffmpeg("-i", str(path), "-map", "0:v:0", "-map", "0:a:0?",
                   "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                   "-movflags", "+faststart", str(destination))
        else:
            ffmpeg("-i", str(path), "-map", "0:v:0", "-map", "0:a:0?",
                   "-vf", scale_filter(aspect), "-r", str(FPS), "-c:v", "libx264",
                   "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(destination))
        data = probe(destination)
        make_poster(destination, local(directory, thumb), data["seconds"])
    except Exception:
        destination.unlink(missing_ok=True)
        local(directory, thumb).unlink(missing_ok=True)
        raise
    return {
        "id": uid, "path": relative, "poster": thumb, "seconds": data["seconds"],
        "width": data["width"], "height": data["height"], "fps": data["fps"],
        "audio": data["audio"], "created": now(), "source": source, "model": model,
    }


def normalize_segment(source: Path, picture: Path, sound: Path, aspect: str,
                      start: float, end: float, audio: bool, volume: int = 100, *, finish: dict | None = None) -> int:
    finish = finish or {}
    speed = finish.get("speed", 1)
    frames = max(1, round((end - start) * FPS / speed))
    samples = frames * SAMPLES_PER_FRAME
    width, height = dimensions(aspect)
    scale, x, y = finish.get("scale", 1), finish.get("x", 0), finish.get("y", 0)
    filters = [scale_filter(aspect)]
    if (scale, x, y) != (1, 0, 0):
        filters.extend([
            f"scale={round(width * scale / 2) * 2}:{round(height * scale / 2) * 2}",
            f"pad={width * 3}:{height * 3}:(ow-iw)/2:(oh-ih)/2",
            f"crop={width}:{height}:(iw-ow)/2-({width*x/100:.3f}):(ih-oh)/2-({height*y/100:.3f})",
        ])
    if finish:
        filters.append(f"eq=brightness={finish['brightness']}:contrast={finish['contrast']}:saturation={finish['saturation']}")
        if finish["effect"] == "mono":
            filters.append("hue=s=0")
        if finish["effect"] == "vignette":
            filters.append("vignette=PI/5")
    if speed != 1:
        filters.append(f"setpts=PTS/{speed}")
    filters.extend([f"fps={FPS}", "tpad=stop_mode=clone:stop_duration=1"])
    vf = ",".join(filters)
    ffmpeg("-ss", f"{start:.6f}", "-i", str(source), "-map", "0:v:0", "-an",
           "-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "fast",
           "-crf", "18", "-threads", "4", "-pix_fmt", "yuv420p", "-video_track_timescale", "12288", str(picture))
    source_args = ["-ss", f"{start:.6f}", "-i", str(source), "-map", "0:a:0"] if audio and volume else [
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
    ]
    ffmpeg(*source_args, "-vn", "-af",
           f"aresample=48000,aformat=channel_layouts=stereo,volume={volume / 100},atempo={speed},"
           f"apad,atrim=end_sample={samples},asetpts=N/SR/TB",
           "-c:a", "pcm_s16le", str(sound))
    return frames


def to_webvtt(source: Path, destination: Path) -> None:
    try:
        text = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise WorkshopError("Phụ đề SRT cần được lưu bằng UTF-8.") from exc
    if "-->" not in text or not any(line.strip().isdigit() for line in text.splitlines()):
        raise WorkshopError("Tệp phụ đề SRT không có mốc thời gian hợp lệ.")
    ffmpeg("-f", "srt", "-i", str(source), "-f", "webvtt", str(destination), timeout=30)


def extract_sound(directory: Path, shot: dict) -> dict:
    require_media()
    take = selected_take(shot)
    if not take or not take["audio"]:
        raise WorkshopError("Take đang dùng không có luồng âm thanh để tách.")
    asset_id = make_id()
    relative = f"assets/audio/{asset_id}.wav"
    target = local(directory, relative)
    result = AudioMixer().execute({
        "operation": "extract", "input_path": str(local(directory, take["path"])),
        "output_path": str(target), "project_dir": str(directory),
    })
    if not result.success:
        target.unlink(missing_ok=True)
        raise WorkshopError(result.error or "Không tách được âm thanh của take.")
    details = probe(target, expect_video=False)
    return {
        "id": asset_id, "name": f'{shot["id"]} · Âm thanh take', "kind": "audio",
        "role": "audio", "path": relative, "seconds": details["seconds"], "fromTake": take["id"],
    }


def assemble_transitions(scratch: Path, pictures: list[Path], sounds: list[Path], timing: dict) -> tuple[Path, Path]:
    """Mix exact overlapping picture frames and paired audio samples across each edit."""
    count = len(pictures)
    graph = [f"[{i}:v]format=yuv420p,settb=1/{FPS},setpts=N[v{i}]" for i in range(count)]
    graph.extend(f"[{count+i}:a]asetpts=N/SR/TB[a{i}]" for i in range(count))
    previous_picture, previous_sound = "v0", "a0"
    for i, entry in enumerate(timing["entries"][1:], 1):
        left_picture, left_sound = f"[{previous_picture}][v{i}]", f"[{previous_sound}][a{i}]"
        previous_picture, previous_sound = f"vp{i}", f"ap{i}"
        if entry["overlap"]:
            effect = XFADE[entry["transition"]]
            graph.append(
                f"{left_picture}xfade=transition={effect}:duration={entry['overlap'] / FPS:.9f}:"
                f"offset={entry['start'] / FPS:.9f},format=yuv420p,settb=1/{FPS},setpts=N[{previous_picture}]"
            )
            graph.append(
                f"{left_sound}acrossfade=ns={entry['overlap'] * SAMPLES_PER_FRAME}:c1=tri:c2=tri[{previous_sound}]"
            )
        else:
            graph.append(f"{left_picture}concat=n=2:v=1:a=0,settb=1/{FPS},setpts=N[{previous_picture}]")
            graph.append(f"{left_sound}concat=n=2:v=0:a=1[{previous_sound}]")
    frames = timing["frames"]
    graph.append(f"[{previous_picture}]trim=end_frame={frames},setpts=N/{FPS}/TB[picture]")
    graph.append(f"[{previous_sound}]atrim=end_sample={frames*SAMPLES_PER_FRAME},asetpts=N/SR/TB[sound]")
    (scratch / "transitions.ffgraph").write_text(";\n".join(graph), encoding="ascii")
    args = [arg for path in [*pictures, *sounds] for arg in ("-i", path.name)]
    ffmpeg(*args, "-filter_complex_threads", "2", "-/filter_complex", "transitions.ffgraph",
           "-map", "[picture]", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "17",
           "-pix_fmt", "yuv420p", "-video_track_timescale", "12288", "stitched.mp4",
           "-map", "[sound]", "-vn", "-c:a", "pcm_s24le", "native.wav", cwd=scratch, timeout=1200)
    return scratch / "stitched.mp4", scratch / "native.wav"


def assemble_cuts(directory: Path, scratch: Path, pictures: list[Path], sounds: list[Path]) -> tuple[Path, Path]:
    if len(pictures) == 1:
        return pictures[0], sounds[0]
    stitched = scratch / "stitched.mp4"
    result = VideoStitch().execute({
        "operation": "stitch", "clips": [str(p) for p in pictures], "transition": "cut",
        "output_path": str(stitched), "project_dir": str(directory),
    })
    if not result.success:
        raise WorkshopError(result.error or "Không ghép được các góc quay.")
    audio_list = scratch / "audio.ffconcat"
    audio_list.write_text("".join("file " + f.name + "\n" for f in sounds), encoding="utf-8")
    native = scratch / "native.wav"
    ffmpeg("-f", "concat", "-safe", "1", "-i", str(audio_list), "-c:a", "copy", str(native))
    return stitched, native


def mix_sound(directory: Path, state: dict, native: Path, scratch: Path, frames: int, shots: list[dict]) -> Path:
    from workshop import production_policy
    plan = audio_mix(state)
    assets = {asset["id"]: asset for asset in state["library"] if asset["kind"] == "audio"}
    seconds = frames / FPS
    native_role = "speech" if production_policy.native_voice_windows(state, shots) else "sfx"
    layers = [{"path": str(native), "role": native_role, "volume": plan["sourceVolume"] / 100}]
    for index, track in enumerate(plan["tracks"]):
        if track["at"] >= seconds or not track["volume"]:
            continue
        asset = assets[track["asset"]]
        play_length = production_policy.audio_track_end(track, asset, seconds) - track["at"]
        if play_length <= 0:
            continue
        prepared = scratch / f"layer-{index:02}.wav"
        ffmpeg(*(["-stream_loop", "-1"] if track["loop"] else []),
               *(["-ss", str(track["inPoint"])] if track.get("inPoint") else []),
               "-i", str(local(directory, asset["path"])),
               "-map", "0:a:0", "-vn", "-t", f"{play_length:.9f}", "-ar", "48000", "-ac", "2",
               "-c:a", "pcm_s24le", str(prepared))
        layers.append({
            "path": str(prepared), "role": track["role"], "volume": track["volume"] / 100,
            "start_seconds": track["at"], "fade_in_seconds": min(track["fadeIn"], play_length / 2),
            "fade_out_seconds": min(track["fadeOut"], play_length / 2),
        })
    if len(layers) == 1 and plan["sourceVolume"] == 100 and not plan["normalize"]:
        return native
    output = scratch / "mix.wav"
    result = AudioMixer().execute({
        "operation": "full_mix", "tracks": layers, "target_duration": seconds,
        "ducking": {"enabled": plan["duckMusic"], "music_volume_during_speech": 1 / 3,
                    "attack_ms": 85, "release_ms": 350},
        "normalize": plan["normalize"], "loudnorm_target": -16,
        "output_path": str(output), "project_dir": str(directory),
    })
    if not result.success:
        raise WorkshopError(result.error or "Không phối được các nguồn âm thanh.")
    return output


def mix_native_cues(directory, shots, timing, native, scratch):
    sources = [(shot, entry) for shot, entry in zip(shots, timing["entries"]) if shot.get("nativeCue")]
    if not sources:
        return native
    inputs = ["-i", str(native)]
    filters = []
    for index, (shot, entry) in enumerate(sources, 1):
        cue = shot["nativeCue"]
        at = entry["start"] / FPS + cue["offset"]
        start = cue["start"] + max(0, -at)
        duration = cue["end"] - start
        if duration <= 0:
            continue
        inputs.extend(["-i", str(local(directory, selected_take(shot)["path"]))])
        label = f"cue{index}"
        fade_in = min(duration / 2, cue["fadeIn"])
        fade_out = min(duration / 2, cue["fadeOut"])
        delay = round(max(0, at) * SAMPLE_RATE)
        filters.append(
            f"[{len(inputs)//2-1}:a:0]atrim=start={start}:end={cue['end']},asetpts=PTS-STARTPTS,"
            f"aresample={SAMPLE_RATE},aformat=channel_layouts=stereo,volume={shot.get('sourceVolume',100)/100},"
            f"afade=t=in:d={fade_in:.8f},afade=t=out:st={duration-fade_out:.8f}:d={fade_out:.8f},"
            f"adelay={delay}S:all=1[{label}]"
        )
    if not filters:
        return native
    labels = "".join("[" + row.rsplit("[", 1)[-1] for row in filters)
    filters.append(f"[0:a]{labels}amix=inputs={len(filters)+1}:duration=first:normalize=0,"
                   "alimiter=limit=0.89:level=0:latency=1[mix]")
    output = scratch / "native-cues.wav"
    ffmpeg(*inputs, "-filter_complex", ";".join(filters), "-map", "[mix]", "-c:a", "pcm_s24le", str(output))
    return output


def overlay_position(layer, axis, dimension, extent):
    def position(value):
        return max(0, min(dimension - extent, round(dimension * value / 100 - extent / 2)))
    points = [(0, getattr(layer, axis), "linear")]
    points.extend((key.at, getattr(key, axis), key.easing) for key in layer.keyframes)
    expr = str(position(points[-1][1]))
    for (start, a, _), (end, b, mode) in reversed(list(zip(points, points[1:]))):
        if end <= start:
            continue
        t = f"clip((t-{layer.at+start:.8f})/{end-start:.8f},0,1)"
        easing = t if mode == "linear" else f"({t}*{t}*(3-2*{t}))"
        expr = f"if(lt(t,{layer.at+end:.8f}),{position(a)}+({position(b)-position(a)})*{easing},{expr})"
    return expr


def render_library_card(layer, width: int, height: int, directory: Path) -> Path:
    from workshop.__main__ import app_browser
    root = Path(os.environ.get("WORKSHOP_PHASE2_ROOT", ""))
    browser = app_browser()
    node = shutil.which("node")
    if not node or not browser or not (root / "production/post/catalog.mjs").is_file():
        raise WorkshopError("Composition cần Node, Chromium và Production Library đã cấu hình.", 503)
    directory.mkdir()
    settings = directory / "card.json"
    frames = round(layer.end * FPS) - round(layer.at * FPS)
    settings.write_text(json.dumps(dict(module=layer.composition.module, title=layer.text,
        subtitle=layer.composition.subtitle, color=layer.color, width=width, height=height,
        fps=FPS, frames=frames, browser=browser, transparent=layer.composition.transparent,
        style=layer.composition.style.model_dump() if layer.composition.style else None)), encoding="utf-8")
    output = directory / ("card.mov" if layer.composition.transparent else "card.mp4")
    try:
        result = subprocess.run([node, str(Path(__file__).with_name("post_composition.mjs")),
                                 str(root.resolve()), str(settings), str(output)], capture_output=True,
                                timeout=190, creationflags=CREATE_FLAGS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkshopError("Renderer composition không khởi động được hoặc hết thời gian.", 503) from exc
    if result.returncode or not output.is_file():
        reason = result.stderr.decode("utf-8", "replace").strip()
        raise WorkshopError(f"Không thể render {layer.composition.module}: {reason[-900:]}", 503)
    info = probe(output)
    if (info["width"], info["height"], info["fps"], info["frames"]) != (width, height, FPS, frames):
        raise WorkshopError("Composition sai kích thước, fps hoặc số frame.", 422)
    return output


def composite_post_layers(directory: Path, state: dict, source: Path, scratch: Path) -> Path:
    from PIL import ImageDraw, ImageFont
    from workshop import post
    layers = [post.Overlay.model_validate(raw) for raw in state.get("postOverlays", [])]
    if not layers:
        return source
    width, height = dimensions(state["aspect"])
    inputs, filters = [], []
    for index, layer in enumerate(layers, 1):
        if layer.kind == "composition":
            path = render_library_card(layer, width, height, scratch / f"card-{index}")
            inputs.extend(["-i", str(path)])
            start, end = round(layer.at * FPS), round(layer.end * FPS)
            prev = "0:v" if index == 1 else f"layer{index-1}"
            filters.extend([f"[{index}:v]setpts=PTS-STARTPTS+{start}/({FPS}*TB)[card{index}]",
                            f"[{prev}][card{index}]overlay=eof_action=pass:"
                            f"enable='gte(t,{start/FPS:.8f})*lt(t,{end/FPS:.8f})'[layer{index}]"])
            continue
        if layer.kind == "logo":
            asset = next((a for a in state["library"] if a["id"] == layer.asset and a["role"] == "logo"), None)
            if not asset:
                raise WorkshopError("Lớp logo đã mất tệp nguồn.")
            with Image.open(local(directory, asset["path"])) as image:
                graphic = image.convert("RGBA")
            limit = round(width * layer.size / 100)
            graphic.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        else:
            size = round(min(width, height) * layer.size / 100)
            font_dir = Path(os.environ.get("WINDIR", "")) / "Fonts"
            filename = font_dir / ("georgia.ttf" if layer.font == "serif" else "segoeui.ttf")
            while True:
                font = ImageFont.truetype(str(filename), size) if filename.is_file() else ImageFont.load_default(size=size)
                left, top, right, bottom = font.getbbox(layer.text, stroke_width=1)
                if right - left < width * .86 or size <= 8:
                    break
                size -= 2
            padding = max(6, size // 3)
            graphic = Image.new("RGBA", (right-left+2*padding, bottom-top+2*padding))
            draw = ImageDraw.Draw(graphic)
            if layer.treatment == "panel" or (layer.kind == "cta" and layer.treatment == "default"):
                draw.rounded_rectangle((0, 0, graphic.width-1, graphic.height-1), padding, fill=(15, 13, 11, 222))
            draw.text((padding-left, padding-top), layer.text, font=font, fill=layer.color, stroke_width=1, stroke_fill=(0,0,0,160))
        if layer.mask == "rounded":
            from PIL import ImageChops
            mask = Image.new("L", graphic.size)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, graphic.width-1, graphic.height-1),
                                                   min(graphic.size)//5, fill=255)
            graphic.putalpha(ImageChops.multiply(graphic.getchannel("A"), mask))
        path = scratch / f"overlay-{index}.png"
        graphic.save(path)
        animated_alpha = layer.fadeIn > 0 or layer.fadeOut > 0
        inputs.extend([*(["-loop", "1", "-framerate", str(FPS)] if animated_alpha else []), "-i", str(path)])
        x = overlay_position(layer, "x", width, graphic.width)
        y = overlay_position(layer, "y", height, graphic.height)
        target = f"layer{index}"
        prev = "0:v" if index == 1 else f"layer{index-1}"
        start, end = round(layer.at * FPS), round(layer.end * FPS)
        image_label = f"{index}:v"
        if animated_alpha:
            fades = []
            if layer.fadeIn:
                fades.append(f"fade=t=in:st={layer.at:.8f}:d={layer.fadeIn:.8f}:alpha=1")
            if layer.fadeOut:
                fades.append(f"fade=t=out:st={layer.end-layer.fadeOut:.8f}:d={layer.fadeOut:.8f}:alpha=1")
            filters.append(f"[{index}:v]format=rgba,{','.join(fades)}[alpha{index}]")
            image_label = f"alpha{index}"
        stop = ":shortest=1" if animated_alpha else ""
        span = f"gte(t,{start/FPS:.8f})*lt(t,{end/FPS:.8f})"
        filters.append(f"[{prev}][{image_label}]overlay=x='{x}':y='{y}'{stop}:enable='{span}'[{target}]")
    rendered = scratch / "post-layers.mp4"
    ffmpeg("-i", str(source), *inputs, "-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
           "-map", f"[layer{len(layers)}]", "-an", "-c:v", "libx264", "-threads", "4",
           "-crf", "18", "-pix_fmt", "yuv420p", str(rendered))
    return rendered


def render_timeline(directory: Path, state: dict, shots: list[dict], output: Path, progress,
                    *, subtitle: dict | None = None, poster: Path | None = None, branding="auto") -> dict:
    """Render the timeline. With a logo in the library the customer's logo is composited (corner mark and/or end card,
    see brand.plan_export); pass branding=None for a clean picture."""
    require_media()
    if branding == "auto":
        branding = brand.plan_export(state)
    timing = timeline(shots)
    if timing["issues"]:
        raise WorkshopError(timing["issues"][0])
    frames = timing["frames"]
    with tempfile.TemporaryDirectory(prefix="workshop-export-", dir=directory / "artifacts") as tmp:
        scratch = Path(tmp)
        pictures, sounds = [], []
        for index, shot in enumerate(shots):
            take = selected_take(shot)
            if not take:
                raise WorkshopError(f"Chưa có take được chọn cho {shot['id']}.")
            progress(index, f"Chuẩn hóa {shot['id']} · {shot['title']}")
            picture = scratch / f"video-{index:03}.mp4"
            sound = scratch / f"audio-{index:03}.wav"
            start, end = shot["trim"] or (0, take["seconds"])
            normalize_segment(local(directory, take["path"]), picture, sound,
                              state["aspect"], start, end, take["audio"],
                              0 if shot.get("nativeCue") else shot.get("sourceVolume", 100), finish=shot.get("finish"))
            pictures.append(picture)
            sounds.append(sound)
        progress(len(shots), "Ghép hình, phối tiếng và kiểm tra MP4")
        if any(entry["overlap"] for entry in timing["entries"]):
            stitched, native = assemble_transitions(scratch, pictures, sounds, timing)
        else:
            stitched, native = assemble_cuts(directory, scratch, pictures, sounds)
        native = mix_native_cues(directory, shots, timing, native, scratch)
        stitched = composite_post_layers(directory, state, stitched, scratch)
        total = frames
        if branding:
            progress(len(shots), "Ghép logo thương hiệu vào phim")
            stitched, total = brand.composite(ffmpeg, scratch, stitched, frames, FPS, dimensions(state["aspect"]),
                                              local(directory, branding["logo"]["path"]), branding)
            if total > frames:      # end card: extend the source sound with silence so the music layer plays on under the logo
                padded = scratch / "native-padded.wav"
                ffmpeg("-i", str(native), "-af", f"apad,atrim=end_sample={total * SAMPLES_PER_FRAME},asetpts=N/SR/TB",
                       "-c:a", "pcm_s24le", str(padded))
                native = padded
        ending = ["-af", f"afade=t=out:st={max(0.0, total / FPS - 0.6):.6f}:d=0.6"] if total > frames else []
        frames = total
        sound = mix_sound(directory, state, native, scratch, frames, shots)
        inputs = ["-i", str(stitched), "-i", str(sound)]
        sub_mux = []
        if subtitle:
            inputs.extend(["-f", "srt", "-i", str(local(directory, subtitle["path"]))])
            tag = SUBTITLE_TAGS.get(subtitle.get("language", "vi"), "und")
            sub_mux = ["-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", f"language={tag}"]
        temp_final = scratch / "checked.mp4"
        ffmpeg(*inputs, "-map", "0:v:0", "-map", "1:a:0", *sub_mux,
               "-t", f"{frames / FPS:.6f}", "-c:v", "copy", *ending, "-c:a", "aac", "-ar", str(SAMPLE_RATE),
               "-b:a", "256k", "-movflags", "+faststart", str(temp_final))
        data = probe(temp_final)
        if (data["frames"] != frames or (data["width"], data["height"]) != dimensions(state["aspect"])
                or not data["audio"] or abs(data["audio_seconds"] - frames / FPS) > 1 / FPS):
            raise WorkshopError("Bản xuất không đạt kiểm tra số khung hình, kích thước hoặc âm thanh.")
        ffmpeg("-xerror", "-i", str(temp_final), "-map", "0:v", "-map", "0:a", "-f", "null", "-", timeout=360)
        if poster:
            make_poster(temp_final, poster, data["seconds"], width=1000)
        os.replace(temp_final, output)
    return data


def export_cut(directory: Path, state: dict, shots: list[dict], label: str, progress) -> dict:
    output_id = make_id()
    final_rel = f"renders/Phim-{output_id}.mp4"
    poster_rel = f"assets/images/export-{output_id}.jpg"
    subtitle = next((f for f in reversed(state["library"]) if f["role"] == "subtitle"), None)
    branding = brand.plan_export(state)
    data = render_timeline(directory, state, shots, local(directory, final_rel), progress,
                           subtitle=subtitle, poster=local(directory, poster_rel), branding=branding)
    wanted = brand.settings(state)
    if branding:
        applied = {"logo": branding["logo"]["id"], "watermark": branding["watermark"], "endCard": branding["endCard"]}
    else:       # a customer film that should carry a logo but has no logo file yet is flagged in the export list
        applied = {"missing": True} if state.get("brand") and (wanted["watermark"] or wanted["endCard"]) else None
    from workshop import post
    return {
        "postId": post.identity(state) if len(shots) == len([shot for shot in state["shots"] if not shot["omitted"]]) else None,
        "id": output_id, "label": label, "path": final_rel, "poster": poster_rel, "branding": applied,
        "postGraphics": [{key: layer.get(key) for key in ("kind", "text", "asset", "at", "end", "composition")}
                         for layer in state.get("postOverlays", [])],
        "seconds": data["seconds"], "frames": data["frames"], "subtitle": subtitle.get("preview") if subtitle else None,
        "srt": subtitle.get("path") if subtitle else None, "created": now(), "baseRevision": state["revision"],
        "subtitleLanguage": subtitle.get("language", "vi") if subtitle else None,
    }
