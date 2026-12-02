"""Small stdio MCP adapter for the authenticated local workshop bridge."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

from workshop import __version__


def tool(name: str, description: str, fields: dict | None = None, needed: tuple[str, ...] = ()) -> dict:
    return {
        "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": fields or {}, "required": list(needed),
                        "additionalProperties": False},
        "annotations": {"readOnlyHint": name not in {"run_tool", "save_checkpoint", "write_project_text", "import_result"},
                        "destructiveHint": False, "openWorldHint": False},
    }


STR = {"type": "string"}
TOOLS = [
    tool("pipeline", "Read the selected original OpenMontage pipeline manifest."),
    tool("guide", "Read OpenMontage's original guides, stage skills, or provider references.",
         {"path": STR, "offset": {"type": "integer", "minimum": 0}}, ("path",)),
    tool("catalog", "Find original tools by capability, provider, or name and see readiness.",
         {"query": STR, "available_only": {"type": "boolean"}}),
    tool("tool_info", "Get the registered tool schema and the original skills you must read before executing.",
         {"name": STR}, ("name",)),
    tool("workspace", "List media and artifacts already in this production workspace."),
    tool("read_project_text", "Read a UTF-8 text, JSON, subtitle, or DOCX script from the current workspace.",
         {"path": STR}, ("path",)),
    tool("write_project_text", "Save a new UTF-8 JSON, text, Markdown or subtitle file under artifacts/work/. Returns its project-relative path.",
         {"path": STR, "text": STR}, ("path", "text")),
    tool("recent_runs", "List the saved tool runs for this project."),
    tool("read_receipt", "Read the result and saved files of an exact tool receipt.", {"id": STR}, ("id",)),
    tool("import_result", "Add a finished receipt's media to the current project as footage, a take, a reference, narration, music or subtitles.",
         {"id": STR, "path": STR, "role": {"type": "string", "enum": ["footage", "take", "character",
          "location", "prop", "frame", "reference", "music", "voice", "sfx", "audio", "subtitle"]}, "shot": STR},
         ("id", "path", "role")),
    tool("checkpoint", "Read a stage checkpoint, or omit stage to get the next step.", {"stage": STR}),
    tool("save_checkpoint", "Write a validated OpenMontage checkpoint. Gated stages use awaiting_human until approved in the app.",
         {"stage": STR, "status": {"type": "string", "enum": ["in_progress", "completed", "awaiting_human", "failed"]},
          "artifacts": {"type": "object"}, "review": {"type": "object"}, "metadata": {"type": "object"}},
         ("stage", "status", "artifacts")),
    tool("run_tool", "Run a local registry tool or prepare a receipt requiring user confirmation for external or billed work.",
         {"name": STR, "inputs": {"type": "object"}}, ("name", "inputs")),
]


def backend(name: str, arguments: dict) -> dict:
    request = urllib.request.Request(
        os.environ["XDP_AGENT_ENDPOINT"], method="POST",
        data=json.dumps({"name": name, "args": arguments}, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + os.environ["XDP_AGENT_TOKEN"],
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=3600) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            return {"error": json.load(exc).get("detail", str(exc))}
        except (OSError, ValueError):
            return {"error": str(exc)}


def dispatch(method: str, params: dict) -> dict:
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "OpenMontage Workshop", "version": __version__}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        result = backend(params["name"], params.get("arguments", {}))
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "isError": "error" in result}
    raise KeyError(method)


def main() -> None:
    for line in sys.stdin.buffer:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if "id" not in message:
            continue
        response = {"jsonrpc": "2.0", "id": message["id"]}
        try:
            response["result"] = dispatch(message["method"], message.get("params", {}))
        except KeyError:
            response["error"] = {"code": -32601, "message": "Method or argument unavailable"}
        except Exception as exc:
            response["error"] = {"code": -32603, "message": str(exc)}
        sys.stdout.buffer.write((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
