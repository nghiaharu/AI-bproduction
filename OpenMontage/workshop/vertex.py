"""Vertex-only media transport with recoverable operation handles."""

from __future__ import annotations

import base64
import io
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote

import google.auth
import requests
from google.auth.transport.requests import Request
from google.oauth2 import service_account
from PIL import Image, ImageOps

from tools.google_credentials import CLOUD_PLATFORM_SCOPE
from workshop.project import WorkshopError, read_json, write_json

OMNI = "gemini-omni-1.2-flash"
VEO_FAST = "veo-3.1-fast-generate-001"
VEO = "veo-3.1-generate-001"
NANO = "gemini-nano-banana-3"
NANO_LEGACY = "gemini-nano-banana-2.1"
IMAGE_MODELS = (NANO, NANO_LEGACY)
IMAGE_SIZE = "1K"
IMAGE_REF_LIMIT = 14


def image_quote(reference_count: int) -> float:
    return 0.0336 + reference_count * 0.00168
MODELS = {
    OMNI: {"label": "Gemini Omni 1.2 Flash", "min": 3, "max": 15, "usdSecond": .069504},
    VEO_FAST: {"label": "Veo 3.1 Fast", "seconds": [4, 6, 8], "usdSecond": .10},
    VEO: {"label": "Veo 3.1", "seconds": [4, 6, 8], "usdSecond": .40},
}
PRICING = "https://cloud.google.com/model-garden/pricing"
GLOBAL = "https://aiplatform.googleapis.com"
REGIONAL = "https://us-central1-aiplatform.googleapis.com"
SETTINGS_LOCK = threading.RLock()


def home() -> Path:
    if override := os.environ.get("XDP_HOME"):
        return Path(override)
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "XuongDungPhim"


def settings_path() -> Path:
    return home() / "settings.json"


def get_settings() -> dict:
    with SETTINGS_LOCK:
        if settings_path().is_file():
            return read_json(settings_path())
        return {
            "project": os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
            "credential": os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", ""), "checked": None,
        }


def validate_project(project: str) -> str:
    value = project.strip()
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", value):
        raise WorkshopError("Project ID Google Cloud không hợp lệ.")
    return value


def configure(project: str, credential: str) -> dict:
    project = validate_project(project)
    credential = credential.strip().strip('"')
    if credential:
        path = Path(credential).expanduser()
        if not path.is_absolute() or path.suffix.lower() != ".json" or not path.is_file():
            raise WorkshopError("Hãy nhập đường dẫn đầy đủ tới tệp Service Account JSON.")
        credential = str(path.resolve())
    result = {"project": project, "credential": credential, "checked": None}
    with SETTINGS_LOCK:
        write_json(settings_path(), result)
    return result


def allows_length(model: str, seconds: int | float) -> bool:
    if not float(seconds).is_integer():
        return False
    rule = MODELS[model]
    if "seconds" in rule:
        return seconds in rule["seconds"]
    return rule["min"] <= seconds <= rule["max"]


def media_quote(model: str, seconds: float, kind: str) -> float:
    if kind == "frame":
        return image_quote(0)
    return round(MODELS[model]["usdSecond"] * seconds, 6)


class ProviderError(WorkshopError):
    def __init__(self, message: str, *, uncertain=False, terminal=False, http_status=None):
        super().__init__(message, 502)
        self.uncertain = uncertain
        self.terminal = terminal
        self.http_status = http_status


class VertexClient:
    def __init__(self, settings: dict):
        self.project = validate_project(settings.get("project", ""))
        scopes = [CLOUD_PLATFORM_SCOPE]
        try:
            path = settings.get("credential")
            if path:
                creds = service_account.Credentials.from_service_account_file(path, scopes=scopes)
            else:
                creds, _ = google.auth.default(scopes=scopes)
            self.credentials = creds
            self.refresh()
        except Exception as exc:
            raise WorkshopError("Không xác thực được Google Cloud. Kiểm tra Service Account JSON hoặc Google ADC.") from exc

    def refresh(self) -> None:
        if not self.credentials.valid:
            self.credentials.refresh(Request())

    def call(self, method: str, url: str, body: dict | None = None, *, submit: bool = False, timeout: int = 85) -> dict:
        try:
            self.refresh()
            response = requests.request(
                method, url, json=body, allow_redirects=False, timeout=(12, timeout),
                headers={"Authorization": f"Bearer {self.credentials.token}", "x-goog-user-project": self.project},
            )
        except requests.RequestException as exc:
            raise ProviderError("Không nhận được phản hồi từ Vertex AI.", uncertain=submit) from exc
        except Exception as exc:
            raise ProviderError("Phiên Google Cloud đã hết hoặc kết nối bị gián đoạn.", uncertain=submit) from exc
        if response.status_code >= 400 or response.status_code < 200 or response.status_code >= 300:
            try:
                error = response.json()["error"].get("message", "")
            except (ValueError, KeyError, AttributeError, TypeError):
                error = ""
            uncertain = submit and (response.status_code >= 500 or response.status_code == 408)
            terminal = response.status_code in {400, 403, 404, 422} and not submit
            raise ProviderError(f"Vertex AI HTTP {response.status_code}. {error[:420]}", uncertain=uncertain,
                                terminal=terminal, http_status=response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderError("Phản hồi Vertex AI sai định dạng.", uncertain=submit) from exc

    def probe(self) -> None:
        path = f"{GLOBAL}/v1/projects/{self.project}/locations/global/publishers/google/models"
        data = self.call("POST", f"{path}/gemini-3.1-flash-lite:countTokens", {
            "contents": [{"role": "user", "parts": [{"text": "Kiểm tra kết nối Xưởng Dựng Phim."}]}],
        }, timeout=25)
        if "totalTokens" not in data:
            raise ProviderError("Vertex AI chưa trả kết quả kiểm tra.")

    def image_bytes(self, path: Path, aspect: str | None = None) -> str:
        with Image.open(path) as original:
            raster = original.convert("RGB")
            if aspect:
                dims = (720, 1280) if aspect == "9:16" else (1280, 720)
                raster = ImageOps.fit(raster, dims, Image.Resampling.LANCZOS)
            else:
                raster.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            raster.save(buf, "JPEG", quality=92)
        return base64.b64encode(buf.getvalue()).decode("ascii")

    def interactions(self) -> str:
        return f"{GLOBAL}/v1beta1/projects/{self.project}/locations/global/interactions"

    def veo_operation(self, model: str) -> str:
        return f"{REGIONAL}/v1/projects/{self.project}/locations/us-central1/publishers/google/models/{model}"

    def start_video(self, model: str, prompt: str, seconds: int, aspect: str,
                    first: Path | None, last: Path | None, label: str, *, references=()) -> str:
        if references and (model != OMNI or first or last):
            raise ProviderError("Chế độ tham chiếu chủ thể yêu cầu Omni và dùng riêng với chế độ khung đầu/cuối.")
        frames = [self.image_bytes(path, aspect) for path in (first, last) if path]
        if model == OMNI:
            task = "reference_to_video" if references else "image_to_video" if frames else "text_to_video"
            if references:
                frames = [self.image_bytes(path) for path in references]
                prompt += "\nUse the attached images as identity and environment references, not exact opening frames."
            if not references and len(frames) == 2:
                prompt += "\nThe first attached image is the first frame. The second is the exact final frame."
            body = {
                "model": model, "background": True, "store": True,
                "labels": {"app": "xuong-dung-phim", "shot": label.lower()},
                "input": [{"type": "text", "text": prompt}] + [
                    {"type": "image", "data": data, "mime_type": "image/jpeg"} for data in frames
                ],
                "response_format": [{
                    "type": "video", "delivery": "inline", "aspect_ratio": aspect,
                    "resolution": "720p", "duration": f"{seconds}s",
                }],
                "generation_config": {"video_config": {"task": task}},
            }
            reference = self.call("POST", self.interactions(), body, submit=True).get("id")
        else:
            instance = {"prompt": prompt}
            for key, data in zip(("image", "lastFrame"), frames):
                instance[key] = {"bytesBase64Encoded": data, "mimeType": "image/jpeg"}
            body = {
                "instances": [instance],
                "parameters": {
                    "sampleCount": 1, "aspectRatio": aspect, "resolution": "720p",
                    "durationSeconds": seconds, "generateAudio": True,
                },
            }
            reference = self.call("POST", f"{self.veo_operation(model)}:predictLongRunning", body, submit=True).get("name")
        if not isinstance(reference, str) or not reference:
            raise ProviderError("Vertex AI không trả mã công việc. Cần kiểm tra lượt gửi.", uncertain=True)
        return reference

    def collect_video(self, model: str, reference: str) -> tuple[str, bytes | None]:
        if model == OMNI:
            data = self.call("GET", f"{self.interactions()}/{quote(reference, safe='')}", timeout=100)
            status = data.get("status")
            if status in {"failed", "cancelled", "canceled", "expired", "requires_action", "incomplete"}:
                raise ProviderError(f"Google kết thúc lượt tạo với trạng thái {status}.", terminal=True)
            if status != "completed":
                return "pending", None
            content = [item for step in data.get("steps", []) if step.get("type") == "model_output"
                       for item in step.get("content", [])]
            encoded = next((c.get("data") for c in content if c.get("type") == "video" and c.get("data")), None)
        else:
            data = self.call("POST", f"{self.veo_operation(model)}:fetchPredictOperation", {"operationName": reference}, timeout=100)
            if not data.get("done"):
                return "pending", None
            if data.get("error"):
                raise ProviderError(f"Veo trả lỗi. {str(data['error'].get('message', ''))[:360]}", terminal=True)
            result = data.get("response", {})
            encoded = next((v.get("bytesBase64Encoded") for v in result.get("videos", []) if v.get("bytesBase64Encoded")), None)
        if not encoded:
            raise ProviderError("Vertex không trả clip trực tiếp. Kiểm tra phản hồi và bộ lọc nội dung.", terminal=True)
        video = base64.b64decode(encoded, validate=True)
        if len(video) < 16 or video[4:8] != b"ftyp":
            raise ProviderError("Vertex trả một tệp MP4 không đọc được.", terminal=True)
        return "completed", video

    def wait_video(self, model: str, reference: str, timeout: int = 900) -> bytes:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status, data = self.collect_video(model, reference)
            if status == "completed":
                return data
            time.sleep(8)
        raise ProviderError("Vertex đang xử lý. Bạn có thể dùng Lấy kết quả để tiếp tục từ mã đã lưu.")

    def frame(self, prompt: str, aspect: str, references: list[Path], *, model: str = NANO) -> bytes:
        if model not in IMAGE_MODELS or len(references) > IMAGE_REF_LIMIT:
            raise WorkshopError("Model ảnh hoặc số lượng ảnh tham chiếu không hợp lệ.", 422)
        parts = [{"text": prompt}] + [
            {"inlineData": {"data": self.image_bytes(path), "mimeType": "image/jpeg"}} for path in references
        ]
        route = f"{GLOBAL}/v1/projects/{self.project}/locations/global/publishers/google/models/{model}:generateContent"
        result = self.call("POST", route, {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"aspectRatio": aspect, "imageSize": IMAGE_SIZE}},
        }, submit=True, timeout=180)
        for candidate in result.get("candidates", []):
            for item in candidate.get("content", {}).get("parts", []):
                data = item.get("inlineData", {})
                if data.get("mimeType", "").startswith("image/") and data.get("data"):
                    return base64.b64decode(data["data"], validate=True)
        raise ProviderError(f"{model} không trả ảnh. Kiểm tra prompt hoặc chọn model dự phòng cho lượt mới.", terminal=True)
