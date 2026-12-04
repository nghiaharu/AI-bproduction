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
                      start: float, end: float, audio: bool, volume: int = 100) -> int:
    frames = max(1, round((end - start) * FPS))
    samples = frames * SAMPLES_PER_FRAME
    vf = f"{scale_filter(aspect)},fps={FPS},tpad=stop_mode=clone:stop_duration=1"
    ffmpeg("-ss", f"{start:.6f}", "-i", str(source), "-map", "0:v:0", "-an",
           "-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "fast",
           "-crf", "18", "-threads", "4", "-pix_fmt", "yuv420p", "-video_track_timescale", "12288", str(picture))
    source_args = ["-ss", f"{start:.6f}", "-i", str(source), "-map", "0:a:0"] if audio and volume else [
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
    ]
    ffmpeg(*source_args, "-vn", "-af",
           f"aresample=48000,aformat=channel_layouts=stereo,volume={volume / 100},"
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


def mix_sound(directory: Path, state: dict, native: Path, scratch: Path, frames: int) -> Path:
    plan = audio_mix(state)
    assets = {asset["id"]: asset for asset in state["library"] if asset["kind"] == "audio"}
    seconds = frames / FPS
    layers = [{"path": str(native), "role": "sfx", "volume": plan["sourceVolume"] / 100}]
    for index, track in enumerate(plan["tracks"]):
        if track["at"] >= seconds or not track["volume"]:
            continue
        asset = assets[track["asset"]]
        play_length = seconds - track["at"]
        if not track["loop"]:
            play_length = min(play_length, asset["seconds"])
        prepared = scratch / f"layer-{index:02}.wav"
        ffmpeg(*(["-stream_loop", "-1"] if track["loop"] else []), "-i", str(local(directory, asset["path"])),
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
                              state["aspect"], start, end, take["audio"], shot.get("sourceVolume", 100))
            pictures.append(picture)
            sounds.append(sound)
        progress(len(shots), "Ghép hình, phối tiếng và kiểm tra MP4")
        if any(entry["overlap"] for entry in timing["entries"]):
            stitched, native = assemble_transitions(scratch, pictures, sounds, timing)
        else:
            stitched, native = assemble_cuts(directory, scratch, pictures, sounds)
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
        sound = mix_sound(directory, state, native, scratch, frames)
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
    return {
        "id": output_id, "label": label, "path": final_rel, "poster": poster_rel, "branding": applied,
        "seconds": data["seconds"], "frames": data["frames"], "subtitle": subtitle.get("preview") if subtitle else None,
        "srt": subtitle.get("path") if subtitle else None, "created": now(), "baseRevision": state["revision"],
        "subtitleLanguage": subtitle.get("language", "vi") if subtitle else None,
    }
