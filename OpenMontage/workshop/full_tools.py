"""Run the upstream tool registry with project-relative files and durable receipts."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import jsonschema

from lib.paths import REPO_ROOT
from workshop import full_catalog, project, vertex
from workshop.media import CREATE_FLAGS
from workshop.project import WorkshopError

MEDIA = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".png", ".jpeg", ".jpg", ".webp", ".gif",
         ".wav", ".aac", ".aiff", ".mp3", ".m4a", ".ogg", ".flac", ".srt", ".vtt"}
REVIEW = MEDIA | {".json", ".md", ".txt", ".png", ".svg", ".glb", ".gltf", ".csv", ".zip", ".ass"}
OUTPUT_KEYS = {"output_path", "output_file", "output_dir", "output_directory", "destination", "export_dir"}
INPUT_KEYS = {"path", "paths", "clips", "source", "audio", "video", "image", "asset", "assets",
              "first_frame", "last_frame", "media", "workspace", "composition_path"}
PROJECT_PREFIXES = ("assets/", "artifacts/", "renders/", "inputs/", "snapshots/", "workspace/")
NETWORK_RUNTIMES = {"api", "hybrid"}
# Project aspect -> the size and media profile the production agent renders at.
FRAMES = {"9:16": (1080, 1920, "tiktok"), "16:9": (1920, 1080, "youtube_landscape")}
FRAME_KEYS = ("aspect", "aspect_ratio")
RECORD_LOCK = threading.RLock()
PREFLIGHT_LOCK = threading.Lock()
_PREFLIGHT = (0.0, None)


def env_keys() -> dict[str, str]:
    headers = {}
    comment = ""
    for line in (REPO_ROOT / ".env.example").read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("#") and line.lstrip("# ").strip():
            comment = line.lstrip("# ").strip()
        if key := re.match(r"^([A-Z][A-Z0-9_]+)=", line):
            headers[key[1]] = comment[:220]
    return headers


def env_path() -> Path:
    return vertex.home() / "openmontage-providers.json"


def saved_env() -> dict[str, str]:
    return project.read_json(env_path()) if env_path().is_file() else {}


def full_env(credentials: bool = True) -> dict[str, str]:
    from workshop.__main__ import configure_runtime
    configure_runtime()
    environment = dict(os.environ)
    environment["PYTHONUTF8"] = "1"
    environment["HYPERFRAMES_NO_TELEMETRY"] = "1"
    environment["DO_NOT_TRACK"] = "1"
    environment.setdefault("NPM_CONFIG_CACHE", str(REPO_ROOT / ".runtime" / "npm-cache"))
    runtime = str(Path(sys.executable).parent)
    if runtime not in environment.get("PATH", "").split(os.pathsep):
        environment["PATH"] = runtime + os.pathsep + environment.get("PATH", "")
    if credentials:
        environment.update(saved_env())
        connection = vertex.get_settings()
        if connection.get("project"):
            environment["GOOGLE_CLOUD_PROJECT"] = connection["project"]
        if connection.get("credential"):
            environment["GOOGLE_APPLICATION_CREDENTIALS"] = connection["credential"]
            environment["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
    else:
        known = set(env_keys()) | set(saved_env())
        environment = {key: val for key, val in environment.items() if key.upper() not in known}
    return environment


def provider_fields() -> list[dict]:
    env = full_env()
    return [{"key": key, "configured": bool(env.get(key)), "hint": hint,
             "vertex": key in {"GOOGLE_CLOUD_PROJECT", "GOOGLE_APPLICATION_CREDENTIALS"}}
            for key, hint in env_keys().items()]


def save_field(key: str, value: str) -> None:
    if key not in env_keys() or key in {"GOOGLE_CLOUD_PROJECT", "GOOGLE_APPLICATION_CREDENTIALS"}:
        raise WorkshopError("Biến này được cấu hình ở mục Vertex AI hoặc ngoài ứng dụng.")
    with RECORD_LOCK:
        fields = saved_env()
        if value.strip():
            fields[key] = value.strip()
        else:
            fields.pop(key, None)
        project.write_json(env_path(), fields)
        reset_preflight()


def safe_json(value):
    if isinstance(value, dict):
        private_keys = {"api_key", "apikey", "secret", "password", "access_token", "private_key", "authorization"}
        return {str(key): safe_json(item) for key, item in value.items() if str(key).lower() not in private_keys}
    if isinstance(value, (list, tuple, set)):
        return [safe_json(item) for item in value]
    if isinstance(value, bytes):
        return {"bytes": len(value)}
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool, type(None))):
        return value
    return str(value)


def redact(value: dict) -> dict:
    raw = json.dumps(safe_json(value), ensure_ascii=False)
    for name, val in os.environ.items():
        if len(val) > 10 and re.search(r"(KEY|TOKEN|SECRET|PASSWORD)$", name):
            raw = raw.replace(json.dumps(val, ensure_ascii=False)[1:-1], "[đã ẩn]")
    return json.loads(raw)


def normalize_inputs(directory: Path, values: dict, *, running: bool = False, recovering: bool = False) -> dict:
    """Resolve original schema paths against the project, including nested asset manifests."""
    def visit(key: str, value):
        if isinstance(value, dict):
            return {child: visit(child, item) for child, item in value.items()}
        if isinstance(value, list):
            return [visit(key, item) for item in value]
        if not isinstance(value, str) or not value or value.startswith(("data:", "https://", "http://", "gs://")):
            return value
        raw = value.replace("\\", "/")
        if raw.startswith("source:") and key not in OUTPUT_KEYS:
            return str(full_catalog.source_file(raw.removeprefix("source:"), text=False))
        candidate = Path(raw)
        is_path = (key in OUTPUT_KEYS or key.endswith(("_path", "_paths", "_dir", "_directory"))
                   or raw.startswith(PROJECT_PREFIXES) or candidate.is_absolute()
                   or key in INPUT_KEYS and ("/" in raw or candidate.suffix.lower() in REVIEW))
        if not is_path:
            return value
        if raw.lower().startswith("file:"):
            raise WorkshopError("Dùng đường dẫn tệp tương đối với dự án.")
        path = project.local(directory, raw)
        if key in OUTPUT_KEYS:
            if path.is_file() and not recovering:
                raise WorkshopError("Đường dẫn đầu ra đã có tệp. Chọn một tên bản xuất mới.")
            if running:
                path.parent.mkdir(parents=True, exist_ok=True)
        return str(path)

    return {key: visit(key, val) for key, val in values.items()}


def describe(tool) -> dict:
    data = tool.get_info()
    data["skill_paths"] = full_catalog.existing_guides(data.get("agent_skills", []))
    return data


def frame_fields(schema: dict, aspect: str) -> list[str]:
    """Inputs of a tool that choose the frame and accept the project's aspect."""
    properties = schema.get("properties", {})
    return [key for key in FRAME_KEYS if aspect in (properties.get(key) or {}).get("enum", [])]


def apply_project_frame(name: str, schema: dict, values: dict, aspect: str) -> None:
    """Use the project's frame where a call names none. An explicit aspect, profile or compose_target is kept.

    video_compose defaults to landscape 1920x1080, which letterboxes a vertical project, so a vertical project
    gets the same size turned upright.
    """
    for key in frame_fields(schema, aspect):
        values.setdefault(key, aspect)
    decisions = values.get("edit_decisions")
    if (name == "video_compose" and aspect == "9:16" and isinstance(decisions, dict)
            and not values.get("profile") and not values.get("output_profile")):
        width, height, _ = FRAMES[aspect]
        metadata = decisions.get("metadata") if isinstance(decisions.get("metadata"), dict) else {}
        decisions["metadata"] = {"compose_target": {"width": width, "height": height, "fit": "pad"}, **metadata}


def worker(request: dict) -> dict:
    from tools.provider_pricing import PriceQuoteRequired
    from tools.tool_registry import registry
    from workshop.__main__ import app_browser
    from workshop.vertex_tools import WorkshopVertexImage, WorkshopVertexVideo

    registry.ensure_discovered()
    registry.register(WorkshopVertexImage())
    registry.register(WorkshopVertexVideo())
    action = request["action"]
    if action == "catalog":
        capabilities = []
        for name in sorted(registry.list_all()):
            tool = registry.get(name)
            try:
                status = tool.get_status().value
            except Exception:
                status = "unavailable"
            capabilities.append({
                "name": tool.name, "capability": tool.capability, "provider": tool.provider,
                "status": status, "runtime": tool.runtime.value, "skills": tool.agent_skills,
            })
        return {"tools": capabilities, "engines": registry.get("video_compose").get_info().get("render_engines", {})}

    tool = registry.get(request["name"])
    if not tool:
        raise WorkshopError("Công cụ này không có trong registry OpenMontage.", 404)
    if action == "info":
        return describe(tool)
    values = request["inputs"]
    try:
        jsonschema.validate(values, tool.input_schema)
    except jsonschema.ValidationError as exc:
        location = ".".join(map(str, exc.path))
        raise WorkshopError(f"{location + ': ' if location else ''}{exc.message}") from exc
    if tool.get_status().value == "unavailable":
        raise WorkshopError(tool.install_instructions or "Công cụ cần thêm runtime hoặc kết nối.", 409)
    directory = Path(request["project"])
    mapped = normalize_inputs(directory, values, running=action in {"run", "recover"}, recovering=action == "recover")
    if "project_dir" in tool.input_schema.get("properties", {}):
        mapped.setdefault("project_dir", str(directory))
    if tool.name == "video_compose" and (browser := app_browser()):
        mapped.setdefault("remotion_browser_executable", browser)
        if os.name == "nt":
            mapped.setdefault("remotion_concurrency", 1)
    if (saved := directory / "workshop.json").is_file():
        apply_project_frame(tool.name, tool.input_schema, mapped, project.read_json(saved)["aspect"])
    if action == "prepare":
        try:
            price = tool.estimate_cost(mapped)
            reason = None
        except PriceQuoteRequired as exc:
            price, reason = None, str(exc)
        if tool.name == "workshop_vertex_image":
            reason = "Dự toán cho một ảnh 1K. Google có thể tính riêng phần ảnh tham chiếu và token."
        external = (tool.runtime.value in NETWORK_RUNTIMES or tool.resource_profile.network_required
                    or tool.capability == "screen_capture" or price is None or price > 0)
        return {"external": external, "estimatedUsd": price, "quoteNote": reason,
                "provider": tool.provider, "runtime": tool.runtime.value, "skills": full_catalog.existing_guides(tool.agent_skills)}
    result = dataclasses.asdict(tool.execute(mapped))
    return result


def call_worker(payload: dict, *, cwd: Path | None = None, timeout: int = 120, credentials: bool = True) -> dict:
    with tempfile.TemporaryDirectory(prefix="om-tool-") as temp:
        output = Path(temp) / "reply.json"
        env = full_env(credentials=credentials)
        old = env.get("PYTHONPATH")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + old if old else "")
        try:
            response = subprocess.run(
                [sys.executable, "-m", "workshop.full_tools", str(output)],
                input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True,
                cwd=cwd or REPO_ROOT, env=env, timeout=timeout, creationflags=CREATE_FLAGS,
            )
        except subprocess.TimeoutExpired as exc:
            raise WorkshopError("Quá thời gian chờ. Kiểm tra biên nhận trước khi gửi lại.", 504) from exc
        if not output.is_file():
            raise WorkshopError(f"Tiến trình OpenMontage dừng với mã {response.returncode}.", 502)
        result = project.read_json(output)
    if "workerError" in result:
        raise WorkshopError(result["workerError"], result.get("status", 400))
    return result


def reset_preflight() -> None:
    global _PREFLIGHT
    _PREFLIGHT = (0.0, None)


def preflight(force: bool = False) -> dict:
    global _PREFLIGHT
    with PREFLIGHT_LOCK:
        checked, snapshot = _PREFLIGHT
        if force or not snapshot or time.monotonic() - checked > 120:
            snapshot = call_worker({"action": "catalog"})
            _PREFLIGHT = (time.monotonic(), snapshot)
        return snapshot


def tool_info(name: str) -> dict:
    return call_worker({"action": "info", "name": name})


def runs(directory: Path) -> Path:
    return directory / "artifacts" / "openmontage-runs"


def receipt_path(directory: Path, run_id: str) -> Path:
    if not re.fullmatch("[0-9a-f]{12}", run_id):
        raise WorkshopError("Không tìm thấy lượt công cụ.", 404)
    return runs(directory) / run_id / "receipt.json"


def receipt(directory: Path, run_id: str) -> dict:
    path = receipt_path(directory, run_id)
    if not path.is_file():
        raise WorkshopError("Không tìm thấy lượt công cụ.", 404)
    value = project.read_json(path)
    value["canRecover"] = recoverable(path.parent, value)
    return value


def recoverable(folder: Path, value: dict) -> bool:
    if value["name"] != "workshop_vertex_video" or value["status"] not in {"error", "interrupted", "running"}:
        return False
    from workshop.vertex_tools import operation
    saved = operation(folder)
    return saved.get("state") == "accepted" and bool(saved.get("handle"))


def history(directory: Path, limit: int = 40) -> list[dict]:
    entries = sorted(runs(directory).glob("*/receipt.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [project.read_json(path) for path in entries[:limit]]


def prepare(directory: Path, name: str, inputs: dict) -> dict:
    if len(json.dumps(inputs, ensure_ascii=False)) > 240_000:
        raise WorkshopError("Tham số quá lớn. Hãy đưa dữ liệu dài vào tệp của dự án.")
    canonical = json.dumps([name, inputs], sort_keys=True, ensure_ascii=False)
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    preview = call_worker({"action": "prepare", "project": str(directory), "name": name, "inputs": inputs})
    with RECORD_LOCK:
        matches = [r for r in history(directory) if r["fingerprint"] == fingerprint]
        if name == "workshop_vertex_video":
            from workshop.vertex_tools import operation
            for r in matches:
                marker = operation(receipt_path(directory, r["id"]).parent)
                if r["status"] != "done" and marker.get("state") in {"sending", "uncertain", "accepted"}:
                    raise WorkshopError(f"Lượt Vertex {r['id']} đã gửi. Xem biên nhận cũ để kiểm tra hoặc lấy kết quả.", 409)
        prior = next((r for r in matches if r["status"] == "prepared"), None)
        if prior:
            return prior
        run_id = project.make_id()
        value = {"id": run_id, "name": name, "inputs": inputs, "fingerprint": fingerprint,
                 "status": "prepared", "created": project.now(), **preview}
        project.write_json(receipt_path(directory, run_id), value)
        return value


def collect_files(directory: Path, folder: Path, output: dict) -> list[str]:
    paths = list(folder.rglob("*"))
    paths.extend(folder / str(name) for name in output.get("artifacts", []))
    result = set()
    for path in paths:
        resolved = path.resolve()
        if resolved.is_relative_to(directory.resolve()) and resolved.suffix.lower() in REVIEW and resolved.is_file():
            relative = resolved.relative_to(directory.resolve()).as_posix()
            if resolved.name not in {"receipt.json", "workshop.json", "events.jsonl", "project.json", "vertex-operation.json"}:
                result.add(relative)
    return sorted(result)[:150]


def run(directory: Path, run_id: str, *, confirmed: bool = False, recover: bool = False) -> dict:
    path = receipt_path(directory, run_id)
    with RECORD_LOCK:
        saved = receipt(directory, run_id)
        can_recover = saved.pop("canRecover")
        if (recover and not can_recover) or (not recover and saved["status"] != "prepared"):
            return saved
        if saved["external"] and not confirmed:
            return saved
        saved.update(status="running", started=project.now())
        project.write_json(path, saved)
    try:
        result = call_worker({
            "action": "recover" if recover else "run", "project": str(directory),
            "name": saved["name"], "inputs": saved["inputs"],
        }, cwd=path.parent, timeout=3600, credentials=saved["external"])
        saved.update(status="done" if result["success"] else "error", result=result,
                     files=collect_files(directory, path.parent, result))
    except WorkshopError as exc:
        saved.update(status="interrupted" if exc.status in {502, 504} else "error", error=str(exc))
    project.write_json(path, saved)
    return saved


if __name__ == "__main__":
    output = Path(sys.argv[1])
    try:
        answer = worker(json.load(sys.stdin))
    except WorkshopError as exc:
        answer = {"workerError": str(exc), "status": exc.status}
    except Exception as exc:
        answer = {"workerError": f"{type(exc).__name__}: {exc}", "status": 502}
    project.write_json(output, redact(answer))
