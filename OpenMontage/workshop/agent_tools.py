"""Project tool definitions shared by the API production agents (Claude, Gemini, OpenAI)."""

from __future__ import annotations


def tool(name: str, description: str, fields: dict | None = None, needed: tuple[str, ...] = ()) -> dict:
    return {
        "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": fields or {}, "required": list(needed),
                        "additionalProperties": False},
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
