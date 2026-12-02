"""Connect one production agent per turn using its configured credentials."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import requests

from lib.paths import REPO_ROOT
from workshop import full_tools, planning, project, vertex
from workshop.media import CREATE_FLAGS
from workshop.project import WorkshopError

LABELS = {"codex": "ChatGPT · Codex", "claude": "Claude", "gemini": "Gemini · Vertex AI"}
GEMINI_MODEL = "gemini-3.5-flash"
GEMINI_MODELS = {
    "gemini-3.5-flash": "Gemini 3.5 Flash",
    "gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    "gemini-3.8-flash": "Gemini 3.8 Flash",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen",
    "gemini-4-neon": "Gemini 4 Neon",
}
GEMINI_TURNS = 24
ANTHROPIC = "https://api.anthropic.com/v1"
CLAUDE_TURNS = 24


def claude_binary() -> str | None:
    arch = "arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "x64"
    bundled = REPO_ROOT / ".runtime" / "claude" / "node_modules" / "@anthropic-ai" / f"claude-code-win32-{arch}"
    candidates = [
        shutil.which("claude"),
        str(Path.home() / ".local" / "bin" / "claude.exe"),
        str(bundled / "claude.exe"),
    ]
    return next((name for name in candidates if name and Path(name).is_file()), None)


def cli_environment(agent: str) -> dict[str, str]:
    allowed = set(planning.cli_env())
    env = {key: value for key, value in full_tools.full_env(credentials=False).items() if key in allowed}
    env["PYTHONUTF8"] = "1"
    if agent == "claude":
        env = {key: value for key, value in env.items()
               if not key.upper().startswith(("ANTHROPIC_", "CLAUDE_CODE_"))}
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["DISABLE_AUTOUPDATER"] = "1"
    return env


def claude_signed_in(binary: str) -> bool:
    try:
        reply = subprocess.run([binary, "auth", "status", "--json"], capture_output=True, timeout=15,
                               env=cli_environment("claude"), creationflags=CREATE_FLAGS)
        return reply.returncode == 0 and bool(json.loads(reply.stdout).get("loggedIn"))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def claude_config() -> dict:
    path = vertex.home() / "claude-agent.json"
    return project.read_json(path) if path.is_file() else {}


def anthropic_request(key: str, route: str, payload: dict | None = None) -> dict:
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    try:
        response = requests.request("GET" if payload is None else "POST", f"{ANTHROPIC}/{route}",
                                    headers=headers, json=payload, allow_redirects=False,
                                    timeout=(10, 25 if payload is None else 150))
    except requests.RequestException as exc:
        raise WorkshopError("Không nhận được phản hồi từ Anthropic.", 502) from exc
    if response.status_code in {401, 403}:
        raise WorkshopError("Anthropic từ chối API key hoặc key thiếu quyền dùng API Claude.", 401)
    if response.status_code == 429:
        raise WorkshopError("Anthropic báo vượt hạn mức. Hãy thử lại sau.", 429)
    if not 200 <= response.status_code < 300:
        raise WorkshopError(f"Anthropic trả lỗi HTTP {response.status_code}. Kiểm tra hạn mức và thanh toán trong Console.", 502)
    try:
        data = response.json()
    except ValueError as exc:
        raise WorkshopError("Phản hồi Anthropic sai định dạng.", 502) from exc
    if not isinstance(data, dict):
        raise WorkshopError("Phản hồi Anthropic sai định dạng.", 502)
    return data


def save_claude_key(value: str) -> str:
    key = value.strip()
    if not key or len(key) > 512 or not key.isascii() or any(c.isspace() for c in key):
        raise WorkshopError("Hãy nhập nguyên API key Anthropic.")
    models = anthropic_request(key, "models?limit=100").get("data", [])
    ids = [item["id"] for item in models if isinstance(item, dict) and isinstance(item.get("id"), str)]
    model = next((item for item in ids if item.startswith("claude-sonnet-")), None)
    if not model:
        model = next((item for item in ids if item.startswith(("claude-opus-", "claude-haiku-"))), None)
    if not model:
        raise WorkshopError("API key chưa có quyền truy cập model Claude dùng cho Agent.")
    project.write_json(vertex.home() / "claude-agent.json", {"key": key, "model": model})
    return model


def check_claude_key() -> str:
    current = claude_config()
    if not current:
        raise WorkshopError("Chưa lưu API key Anthropic.")
    model = current["model"]
    anthropic_request(current["key"], f"models/{quote(model, safe='')}")
    return model


def select_gemini_model(model: str | None) -> str:
    selected = model or GEMINI_MODEL
    if selected not in GEMINI_MODELS:
        raise WorkshopError("Chọn một model Gemini trong danh sách.", 422)
    return selected


def gemini_route(client: vertex.VertexClient, method: str, model: str) -> str:
    return (f"{vertex.GLOBAL}/v1/projects/{client.project}/locations/global/publishers/google/models/"
            f"{select_gemini_model(model)}:{method}")


def gemini_probe(model: str = GEMINI_MODEL) -> int:
    client = vertex.VertexClient(vertex.get_settings())
    result = client.call("POST", gemini_route(client, "countTokens", model), {
        "contents": [{"role": "user", "parts": [{"text": "Kiểm tra Agent Gemini của Xưởng Dựng Phim."}]}],
    }, timeout=30)
    if not isinstance(result.get("totalTokens"), int):
        raise WorkshopError("Gemini chưa trả kết quả kiểm tra kết nối.", 502)
    return result["totalTokens"]


def status(agent: str | None = None) -> dict:
    result = {}
    if agent in {None, "codex"}:
        codex = planning.codex_binary()
        result["codex"] = {"label": LABELS["codex"], "installed": bool(codex),
                           "ready": bool(codex and planning.check_codex())}
    if agent in {None, "claude"}:
        claude = claude_binary()
        claude_key = claude_config()
        result["claude"] = {"label": LABELS["claude"], "installed": bool(claude),
                            "ready": bool(claude_key or (claude and claude_signed_in(claude))),
                            "auth": "api_key" if claude_key else "session", "model": claude_key.get("model")}
    if agent in {None, "gemini"}:
        settings = vertex.get_settings()
        credential = settings.get("credential")
        configured = bool(settings.get("project")) and (not credential or Path(credential).is_file())
        result["gemini"] = {"label": LABELS["gemini"], "model": GEMINI_MODEL, "ready": configured,
                            "models": GEMINI_MODELS, "project": settings.get("project") or None}
    return result


def start_login(agent: str) -> None:
    if agent == "codex":
        binary, args = planning.codex_binary(), ["login"]
    elif agent == "claude":
        binary, args = claude_binary(), ["auth", "login"]
    else:
        raise WorkshopError("Dùng cấu hình Google Cloud hiện có để kết nối Gemini.")
    if not binary:
        raise WorkshopError("Chưa tìm thấy CLI để mở phiên đăng nhập.", 503)
    if os.name != "nt":
        raise WorkshopError("Chạy lệnh đăng nhập CLI trên máy, rồi kiểm tra lại kết nối.")
    with_login = cli_environment(agent)
    subprocess.Popen([binary, *args], cwd=Path.home(), env=with_login,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)


def cli_chat(agent: str, binary: str, directory: Path, prompt: str, local_env: dict, output: Path) -> str:
    if agent == "codex":
        command = [
            binary, "-a", "never", "exec", "-s", "workspace-write", "--skip-git-repo-check",
            "--ignore-user-config", "--ephemeral", "--color", "never",
            "-c", "mcp_servers.openmontage.command=" + json.dumps(sys.executable),
            "-c", 'mcp_servers.openmontage.args=["-m","workshop.agent_mcp"]',
            "-c", "mcp_servers.openmontage.cwd=" + json.dumps(str(REPO_ROOT)),
            "-c", 'mcp_servers.openmontage.env_vars=["XDP_AGENT_TOKEN","XDP_AGENT_ENDPOINT","PYTHONPATH","PYTHONUTF8"]',
            "-c", "mcp_servers.openmontage.startup_timeout_sec=25",
            "-c", "mcp_servers.openmontage.tool_timeout_sec=3600",
            "--output-last-message", str(output), "-",
        ]
    else:
        mcp = {"mcpServers": {"openmontage": {
            "type": "stdio", "command": sys.executable, "args": ["-m", "workshop.agent_mcp"],
        }}}
        command = [
            binary, "-p", "--output-format", "json", "--no-session-persistence", "--strict-mcp-config",
            "--mcp-config", json.dumps(mcp), "--restricted", "--tools", "", "--allowedTools", "mcp__openmontage",
            "--permission-mode", "dontAsk", "--max-turns", "36",
        ]
    try:
        completed = subprocess.run(command, cwd=directory, input=prompt.encode("utf-8"), capture_output=True,
                                   env={**cli_environment(agent), **local_env}, timeout=5400, creationflags=CREATE_FLAGS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkshopError(f"Lượt {LABELS[agent]} dừng hoặc quá thời gian. Có thể tiếp tục từ biên nhận.") from exc
    if agent == "claude":
        try:
            result = json.loads(completed.stdout)
            message = result.get("result")
            if completed.returncode == 0 and not result.get("is_error") and isinstance(message, str) and message.strip():
                return message
        except (ValueError, AttributeError):
            pass
    elif completed.returncode == 0 and output.is_file():
        return output.read_text(encoding="utf-8-sig")
    error = completed.stderr.decode("utf-8", errors="replace")
    error = full_tools.redact({"error": error[-10000:]})["error"].replace(local_env.get("XDP_AGENT_TOKEN", "\x00"), "[đã ẩn]")
    output.with_suffix(".log").write_text(error, encoding="utf-8")
    detail = "Kiểm tra trạng thái đăng nhập và nhật ký của dự án."
    raise WorkshopError(f"{LABELS[agent]} chưa hoàn tất lượt làm việc. {detail}")


def gemini_chat(prompt: str, tools: list[dict], invoke, progress, *, model: str = GEMINI_MODEL) -> str:
    client = vertex.VertexClient(vertex.get_settings())
    declarations = [{"name": item["name"], "description": item["description"],
                     "parametersJsonSchema": item["inputSchema"]} for item in tools]
    contents = [{"role": "user", "parts": [{"text": prompt}]}]
    allowed = {item["name"] for item in tools}
    for _ in range(GEMINI_TURNS):
        result = client.call("POST", gemini_route(client, "generateContent", model), {
            "contents": contents, "tools": [{"functionDeclarations": declarations}],
            "generationConfig": {"maxOutputTokens": 6144, "thinkingConfig": {"thinkingLevel": "LOW"}},
        }, timeout=150)
        candidate = next(iter(result.get("candidates", [])), {})
        content = candidate.get("content", {})
        parts = content.get("parts", [])
        calls = [part["functionCall"] for part in parts if "functionCall" in part]
        if not calls:
            text = "\n".join(p["text"] for p in parts if p.get("text") and not p.get("thought"))
            if text.strip():
                return text
            raise WorkshopError("Gemini không trả lời. Trạng thái " + str(candidate.get("finishReason", "trống")), 502)
        # Echo the exact model message, including thought signatures, and one
        # response with the same name and ID for each function call.
        contents.append(content)
        responses = []
        for call in calls:
            name = call["name"]
            progress(f"Gemini đang dùng {name}")
            answer = invoke(name, call.get("args", {})) if name in allowed else {"error": "Công cụ không khả dụng."}
            packed = json.dumps(answer, ensure_ascii=False)
            if len(packed) > 80_000:
                answer = {"truncated": True, "preview": packed[:80_000]}
            function = {"name": name, "response": answer}
            if call.get("id"):
                function["id"] = call["id"]
            responses.append({"functionResponse": function})
        contents.append({"role": "user", "parts": responses})
    raise WorkshopError("Gemini đã tới giới hạn vòng công cụ của lượt này. Tiếp tục từ biên nhận đã lưu.")


def claude_messages_chat(config: dict, prompt: str, tools: list[dict], invoke, progress) -> str:
    definitions = [{"name": item["name"], "description": item["description"],
                    "input_schema": item["inputSchema"]} for item in tools]
    allowed = {item["name"] for item in tools}
    messages = [{"role": "user", "content": prompt}]
    for _ in range(CLAUDE_TURNS):
        result = anthropic_request(config["key"], "messages", {
            "model": config["model"], "max_tokens": 4096, "messages": messages, "tools": definitions,
        })
        content = result.get("content", [])
        calls = [item for item in content if item.get("type") == "tool_use"]
        if not calls:
            text = "\n".join(item["text"] for item in content if item.get("type") == "text")
            if text.strip():
                return text
            raise WorkshopError("Claude không trả nội dung hoàn chỉnh.", 502)
        messages.append({"role": "assistant", "content": content})
        responses = []
        for call in calls:
            name = call["name"]
            progress(f"Claude đang dùng {name}")
            answer = invoke(name, call.get("input", {})) if name in allowed else {"error": "Công cụ không khả dụng."}
            packed = json.dumps(answer, ensure_ascii=False)
            if len(packed) > 80_000:
                packed = json.dumps({"truncated": True, "preview": packed[:80_000]}, ensure_ascii=False)
            responses.append({"type": "tool_result", "tool_use_id": call["id"], "content": packed,
                              "is_error": "error" in answer})
        messages.append({"role": "user", "content": responses})
    raise WorkshopError("Claude đã tới giới hạn vòng công cụ của lượt này. Tiếp tục từ biên nhận đã lưu.")
