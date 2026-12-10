"""Expose the existing Workshop Vertex media transports to the agent registry."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from tools.base_tool import BaseTool, Determinism, ResourceProfile, ToolResult, ToolRuntime, ToolStatus
from workshop import media, project, vertex
from workshop.project import WorkshopError

OPERATION_FILE = "vertex-operation.json"
ASPECT = {"type": "string", "enum": ["16:9", "9:16"], "default": "16:9"}
PROMPT = {"type": "string", "minLength": 3, "maxLength": 24_000}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def operation(folder: Path) -> dict:
    path = folder / OPERATION_FILE
    return project.read_json(path) if path.is_file() else {}


def image_paths(values: list[str]) -> list[Path]:
    paths = [Path(item) for item in values]
    if any(path.suffix.lower() not in IMAGE_EXTENSIONS or not path.is_file() for path in paths):
        raise WorkshopError("Chọn ảnh JPG, PNG hoặc WebP có sẵn trong dự án.")
    return paths


def output_path(inputs: dict, extension: str) -> Path:
    path = Path(inputs["output_path"])
    accepted = {extension, ".jpeg"} if extension == ".jpg" else {extension}
    if path.suffix.lower() not in accepted:
        raise WorkshopError(f"Đầu ra cần có phần mở rộng {extension}.")
    return path


class VertexMedia(BaseTool):
    provider = "vertex_ai"
    runtime = ToolRuntime.API
    determinism = Determinism.STOCHASTIC
    resource_profile = ResourceProfile(network_required=True)
    install_instructions = "Dùng Google Cloud Project ID và Service Account JSON ở Kết nối và cài đặt."

    def get_status(self) -> ToolStatus:
        config = vertex.get_settings()
        credential = config.get("credential")
        return (ToolStatus.AVAILABLE if config.get("project") and (not credential or Path(credential).is_file())
                else ToolStatus.UNAVAILABLE)


class WorkshopVertexImage(VertexMedia):
    name = "workshop_vertex_image"
    capability = "image_generation"
    agent_skills = ["nano-banana"]
    supports = {"model": vertex.NANO, "reference_images": True, "pricing_url": vertex.PRICING}
    input_schema = {"type": "object", "required": ["prompt", "output_path"], "additionalProperties": False,
                    "properties": {"prompt": PROMPT, "aspect": ASPECT,
                                   "reference_paths": {"type": "array", "items": {"type": "string"}, "maxItems": vertex.IMAGE_REF_LIMIT},
                                   "model": {"type": "string", "enum": list(vertex.IMAGE_MODELS)},
                                   "output_path": {"type": "string", "description": "New project-relative .jpg file."}}}

    def estimate_cost(self, inputs: dict) -> float:
        output_path(inputs, ".jpg")
        image_paths(inputs.get("reference_paths", []))
        return vertex.image_quote(len(inputs.get("reference_paths", [])))

    def execute(self, inputs: dict) -> ToolResult:
        output = output_path(inputs, ".jpg")
        refs = image_paths(inputs.get("reference_paths", []))
        client = vertex.VertexClient(vertex.get_settings())
        with tempfile.TemporaryDirectory(prefix="vertex-frame-", dir=output.parent) as folder:
            staged = Path(folder) / "source.img"
            model = inputs.get("model", vertex.NANO)
            staged.write_bytes(client.frame(inputs["prompt"], inputs.get("aspect", "16:9"), refs, model=model))
            packed = Path(folder) / "packed.jpg"
            media.save_image(staged, packed)
            os.replace(packed, output)
        return ToolResult(success=True, data={"model": model, "imageSize": vertex.IMAGE_SIZE, "location": "global"}, artifacts=[str(output)])


class WorkshopVertexVideo(VertexMedia):
    name = "workshop_vertex_video"
    capability = "video_generation"
    agent_skills = ["gemini-omni", "ai-video-gen"]
    supports = {"models": vertex.MODELS, "resolution": "720p", "pricing_url": vertex.PRICING}
    input_schema = {"type": "object", "required": ["model", "prompt", "seconds", "output_path"],
                    "additionalProperties": False,
                    "properties": {"model": {"type": "string", "enum": list(vertex.MODELS)}, "prompt": PROMPT,
                                   "seconds": {"type": "integer", "minimum": 3, "maximum": 15}, "aspect": ASPECT,
                                   "first_frame_path": {"type": "string"}, "last_frame_path": {"type": "string"},
                                   "output_path": {"type": "string", "description": "New project-relative .mp4 file."}}}

    def estimate_cost(self, inputs: dict) -> float:
        output_path(inputs, ".mp4")
        if not vertex.allows_length(inputs["model"], inputs["seconds"]):
            raise WorkshopError("Thời lượng chưa phù hợp với model Vertex đã chọn.")
        if inputs.get("last_frame_path") and not inputs.get("first_frame_path"):
            raise WorkshopError("Hãy thêm ảnh đầu để dùng ảnh cuối.")
        image_paths([inputs[k] for k in ("first_frame_path", "last_frame_path") if inputs.get(k)])
        return vertex.media_quote(inputs["model"], inputs["seconds"], "take")

    def execute(self, inputs: dict) -> ToolResult:
        output = output_path(inputs, ".mp4")
        model = inputs["model"]
        folder = Path.cwd()
        saved = operation(folder)
        handle = saved.get("handle")
        client = vertex.VertexClient(vertex.get_settings())
        if not saved:
            self.estimate_cost(inputs)
            first = Path(inputs["first_frame_path"]) if inputs.get("first_frame_path") else None
            last = Path(inputs["last_frame_path"]) if inputs.get("last_frame_path") else None
            project.write_json(folder / OPERATION_FILE, {"state": "sending", "model": model})
            try:
                handle = client.start_video(model, inputs["prompt"], inputs["seconds"], inputs.get("aspect", "16:9"),
                                            first, last, f"run-{folder.name}")
            except vertex.ProviderError as exc:
                project.write_json(folder / OPERATION_FILE, {"state": "uncertain" if exc.uncertain else "failed", "model": model})
                raise
            project.write_json(folder / OPERATION_FILE, {"state": "accepted", "model": model, "handle": handle})
        elif not handle or saved.get("state") != "accepted":
            raise WorkshopError("Lượt gửi trước chưa có mã hợp lệ. Kiểm tra trong Google Cloud trước khi tạo lượt mới.")
        if not output.is_file():
            try:
                content = client.wait_video(model, handle)
            except vertex.ProviderError as exc:
                if exc.terminal:
                    project.write_json(folder / OPERATION_FILE, {"state": "failed", "model": model, "handle": handle})
                raise
            with tempfile.TemporaryDirectory(prefix="vertex-video-", dir=output.parent) as folder_name:
                staged = Path(folder_name) / "checked.mp4"
                staged.write_bytes(content)
                media.probe(staged)
                os.replace(staged, output)
        data = media.probe(output)
        return ToolResult(success=True, data={"model": model, "seconds": data["seconds"]}, artifacts=[str(output)])
