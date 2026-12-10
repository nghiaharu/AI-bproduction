"""Structured JSON calls for storyboard and captions through a selectable API provider.

Replaces the former Codex CLI calls. Prompts stay with their callers; this module only
sends them to Gemini (Vertex AI), Claude (Anthropic API) or OpenAI and returns the JSON.
"""

from __future__ import annotations

import base64
import io
import json
import threading
from pathlib import Path

import requests
from PIL import Image

from workshop import project, vertex
from workshop.project import WorkshopError

PROVIDERS = {"gemini": "Gemini · Vertex AI", "claude": "Claude · Anthropic API", "openai": "ChatGPT · OpenAI API"}
DEFAULT_PROVIDER = "gemini"
OPENAI = "https://api.openai.com/v1"
OPENAI_PREFERRED = ("gpt-5.5", "gpt-5.2", "gpt-5.1", "gpt-5", "gpt-4.1", "gpt-4o")
MAX_OUTPUT = 32_000
LOCK = threading.RLock()


# ---------- settings ----------

def settings_path() -> Path:
    return vertex.home() / "llm.json"


def get_settings() -> dict:
    with LOCK:
        saved = project.read_json(settings_path()) if settings_path().is_file() else {}
    provider = saved.get("provider") if saved.get("provider") in PROVIDERS else DEFAULT_PROVIDER
    return {"provider": provider, "geminiModel": saved.get("geminiModel")}


def save_settings(provider: str, gemini_model: str | None = None) -> dict:
    if provider not in PROVIDERS:
        raise WorkshopError("Chọn Gemini, Claude hoặc OpenAI.", 422)
    from workshop import agent_backends
    data = {"provider": provider,
            "geminiModel": agent_backends.select_gemini_model(gemini_model) if gemini_model else None}
    with LOCK:
        project.write_json(settings_path(), data)
    return status()


def openai_config() -> dict:
    path = vertex.home() / "openai-agent.json"
    return project.read_json(path) if path.is_file() else {}


def status() -> dict:
    from workshop import agent_backends
    current = get_settings()
    ready = {
        "gemini": agent_backends.status("gemini")["gemini"]["ready"],
        "claude": bool(agent_backends.claude_config()),
        "openai": bool(openai_config()),
    }
    return {**current, "label": PROVIDERS[current["provider"]], "ready": ready[current["provider"]],
            "providers": PROVIDERS, "configured": ready}


def require_ready() -> None:
    info = status()
    if not info["ready"]:
        raise WorkshopError(f"Chưa cấu hình {info['label']}. Mở Kết nối và cài đặt để nhập API key hoặc Vertex.", 503)


# ---------- OpenAI ----------

def openai_request(key: str, route: str, payload: dict | None = None, timeout: int = 150) -> dict:
    try:
        response = requests.request("GET" if payload is None else "POST", f"{OPENAI}/{route}",
                                    headers={"Authorization": f"Bearer {key}"}, json=payload,
                                    allow_redirects=False, timeout=(10, timeout))
    except requests.RequestException as exc:
        raise WorkshopError("Không nhận được phản hồi từ OpenAI.", 502) from exc
    if response.status_code in {401, 403}:
        raise WorkshopError("OpenAI từ chối API key hoặc key thiếu quyền.", 401)
    if response.status_code == 429:
        raise WorkshopError("OpenAI báo vượt hạn mức hoặc hết tín dụng. Hãy thử lại sau.", 429)
    if not 200 <= response.status_code < 300:
        try:
            detail = response.json()["error"]["message"][:300]
        except (ValueError, KeyError, TypeError):
            detail = ""
        raise WorkshopError(f"OpenAI trả lỗi HTTP {response.status_code}. {detail}", 502)
    try:
        data = response.json()
    except ValueError as exc:
        raise WorkshopError("Phản hồi OpenAI sai định dạng.", 502) from exc
    if not isinstance(data, dict):
        raise WorkshopError("Phản hồi OpenAI sai định dạng.", 502)
    return data


def save_openai_key(value: str, model: str | None = None) -> str:
    key = value.strip()
    if not key or len(key) > 512 or not key.isascii() or any(c.isspace() for c in key):
        raise WorkshopError("Hãy nhập nguyên API key OpenAI.")
    ids = {item["id"] for item in openai_request(key, "models").get("data", [])
           if isinstance(item, dict) and isinstance(item.get("id"), str)}
    chosen = (model or "").strip() or next((m for m in OPENAI_PREFERRED if m in ids), None)
    if not chosen or chosen not in ids:
        raise WorkshopError("API key chưa có quyền dùng model này. Hãy nhập tên model có trong tài khoản OpenAI.")
    project.write_json(vertex.home() / "openai-agent.json", {"key": key, "model": chosen})
    return chosen


def check_openai_key() -> str:
    current = openai_config()
    if not current:
        raise WorkshopError("Chưa lưu API key OpenAI.")
    openai_request(current["key"], f"models/{current['model']}")
    return current["model"]


# ---------- shared helpers ----------

def encode_image(path: Path) -> str:
    """JPEG, longest side 1280, same treatment as Vertex reference images."""
    with Image.open(path) as original:
        raster = original.convert("RGB")
        raster.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        raster.save(buffer, "JPEG", quality=92)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def parse_json(text: str, label: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise WorkshopError(f"{label} trả về JSON không đọc được. Hãy thử lại.", 502) from exc
    if not isinstance(data, dict):
        raise WorkshopError(f"{label} trả về JSON không đúng cấu trúc. Hãy thử lại.", 502)
    return data


# ---------- structured call ----------

def structured(prompt: str, schema: dict, *, images: list[Path] | None = None,
               timeout: int = 600, audio: Path | None = None) -> dict:
    """Send one prompt (plus optional reference images) and return JSON matching schema."""
    images = images or []
    provider = get_settings()["provider"]
    require_ready()
    if provider == "gemini":
        return gemini_structured(prompt, schema, images, timeout, audio=audio)
    if provider == "claude":
        return claude_structured(prompt, schema, images, timeout)
    return openai_structured(prompt, schema, images, timeout)


def gemini_structured(prompt: str, schema: dict, images: list[Path], timeout: int, *, audio: Path | None = None) -> dict:
    from workshop import agent_backends
    client = vertex.VertexClient(vertex.get_settings())
    model = get_settings()["geminiModel"] or agent_backends.GEMINI_MODEL
    parts = [{"text": prompt}] + [{"inlineData": {"data": encode_image(p), "mimeType": "image/jpeg"}} for p in images]
    if audio:
        parts.append({"inlineData":{"data":base64.b64encode(audio.read_bytes()).decode("ascii"),"mimeType":"audio/wav"}})
    result = client.call("POST", agent_backends.gemini_route(client, "generateContent", model), {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema,
                             "maxOutputTokens": MAX_OUTPUT},
    }, timeout=timeout)
    candidate = next(iter(result.get("candidates", [])), {})
    text = "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []) if not p.get("thought"))
    if not text.strip():
        raise WorkshopError("Gemini không trả nội dung. Trạng thái " + str(candidate.get("finishReason", "trống")), 502)
    return parse_json(text, "Gemini")


def claude_structured(prompt: str, schema: dict, images: list[Path], timeout: int) -> dict:
    from workshop import agent_backends
    config = agent_backends.claude_config()
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": encode_image(p)}}
               for p in images] + [{"type": "text", "text": prompt}]
    result = agent_backends.anthropic_request(config["key"], "messages", {
        "model": config["model"], "max_tokens": MAX_OUTPUT, "messages": [{"role": "user", "content": content}],
        "tools": [{"name": "submit_result", "description": "Return the final result matching the schema.",
                   "input_schema": schema}],
        "tool_choice": {"type": "tool", "name": "submit_result"},
    }, timeout=timeout)
    call = next((item for item in result.get("content", []) if item.get("type") == "tool_use"), None)
    if not call or not isinstance(call.get("input"), dict):
        raise WorkshopError("Claude không trả kết quả theo schema. Hãy thử lại.", 502)
    return call["input"]


def openai_structured(prompt: str, schema: dict, images: list[Path], timeout: int) -> dict:
    config = openai_config()
    content = [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encode_image(p)}"}} for p in images]
    result = openai_request(config["key"], "chat/completions", {
        "model": config["model"], "messages": [{"role": "user", "content": content}],
        "max_completion_tokens": MAX_OUTPUT,
        "response_format": {"type": "json_schema", "json_schema": {"name": "result", "schema": schema, "strict": True}},
    }, timeout=timeout)
    message = next(iter(result.get("choices", [])), {}).get("message", {})
    if message.get("refusal"):
        raise WorkshopError("OpenAI từ chối yêu cầu: " + str(message["refusal"])[:300], 502)
    return parse_json(message.get("content") or "", "OpenAI")


# ---------- agent chat with tools (OpenAI) ----------

def openai_chat(prompt: str, tools: list[dict], invoke, progress, turns: int = 24) -> str:
    config = openai_config()
    definitions = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                     "parameters": t["inputSchema"]}} for t in tools]
    allowed = {t["name"] for t in tools}
    messages: list[dict] = [{"role": "user", "content": prompt}]
    for _ in range(turns):
        result = openai_request(config["key"], "chat/completions", {
            "model": config["model"], "messages": messages, "tools": definitions,
            "max_completion_tokens": 8192,
        })
        message = next(iter(result.get("choices", [])), {}).get("message", {})
        calls = message.get("tool_calls") or []
        if not calls:
            text = message.get("content") or ""
            if text.strip():
                return text
            raise WorkshopError("OpenAI không trả nội dung hoàn chỉnh.", 502)
        messages.append({k: message[k] for k in ("role", "content", "tool_calls") if k in message})
        for call in calls:
            name = call["function"]["name"]
            progress(f"ChatGPT đang dùng {name}")
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = None
            answer = (invoke(name, args) if name in allowed and isinstance(args, dict)
                      else {"error": "Công cụ hoặc tham số không hợp lệ."})
            packed = json.dumps(answer, ensure_ascii=False)
            if len(packed) > 80_000:
                packed = json.dumps({"truncated": True, "preview": packed[:80_000]}, ensure_ascii=False)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": packed})
    raise WorkshopError("ChatGPT đã tới giới hạn vòng công cụ của lượt này. Tiếp tục từ biên nhận đã lưu.")
