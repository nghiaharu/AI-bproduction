"""Project tool definitions shared by the API production agents (Claude, Gemini, OpenAI)."""

from __future__ import annotations

from workshop.post import Operation


def tool(name: str, description: str, fields: dict | None = None, needed: tuple[str, ...] = ()) -> dict:
    return {
        "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": fields or {}, "required": list(needed),
                        "additionalProperties": False},
    }


STR = {"type": "string"}
_POST_SCHEMA = Operation.model_json_schema()
_POST_DEFINITIONS = _POST_SCHEMA.pop("$defs")


def inline_schema(value, definitions):
    if isinstance(value, dict):
        if "$ref" in value:
            return inline_schema(definitions[value["$ref"].rsplit("/", 1)[-1]], definitions)
        return {key: inline_schema(item, definitions) for key, item in value.items()}
    if isinstance(value, list):
        return [inline_schema(item, definitions) for item in value]
    return value


POST_OPERATION = inline_schema(_POST_SCHEMA, _POST_DEFINITIONS)
from workshop.content_plan import ContentDraft

_CONTENT_SCHEMA = ContentDraft.model_json_schema()
CONTENT_DRAFT = inline_schema(_CONTENT_SCHEMA, _CONTENT_SCHEMA.pop("$defs"))
TOOLS = [
    tool("pipeline", "Read the active pipeline or a proposed Phase 2 candidate with its Executive Producer and Director paths.", {"name": STR}),
    tool("guide", "Read OpenMontage's original guides, stage skills, or provider references.",
         {"path": STR, "offset": {"type": "integer", "minimum": 0}}, ("path",)),
    tool("catalog", "Find original tools by capability, provider, or name and see readiness.",
         {"query": STR, "available_only": {"type": "boolean"}}),
    tool("tool_info", "Get the registered tool schema and the original skills you must read before executing.",
         {"name": STR}, ("name",)),
    tool("post_library", "Read an existing configured Phase 2 finishing or review guide.", {"topic":{"type":"string","enum":["editing","sound","skill","review","adaptive"]}}, ("topic",)),
    tool("review_media", "Inspect actual selected take, anchor or exported MP4. Set visual=true only when authorized. Otherwise return measured technical facts.", {"shot":STR,"export":STR,"anchor":{"type":"boolean"},"visual":{"type":"boolean"}}),
    tool("render_post_timeline", "Render the exact saved edit, retaining the MP4 for preview and subsequent review.", {"timeline_id":STR}, ("timeline_id",)),
    tool("post_timeline", "Read the current shared Workshop timeline, selected footage, content plan, overlays and audio tracks."),
    tool("edit_post_timeline", "Apply an atomic batch to the shared timeline. Use post_timeline first and pass its id as timeline_id. Operations: clip (id, optional start/end, finish with speed/scale/x/y/brightness/contrast/saturation/effect, volume, transition/overlap); move (id, before or null); split (id, start); overlay (overlay with id, kind=text/cta/logo/composition, text or asset. A full-frame composition uses composition.module professional-title (Remotion) or editorial-stagger (HyperFrames), composition.subtitle, text and color; place it over an intentional picture interval (1–15 seconds), retaining timeline audio, at/end, x/y/size percentages); remove-overlay (id); mix (mix from post_timeline). For J/L cuts use clip.native with source start/end, signed timeline offset, fadeIn/fadeOut. Overlay supports font, color, mask, treatment, fades and position keyframes at relative seconds. Preserve approved constraints and existing media.",
         {"timeline_id": STR, "edits":{"type":"array", "items":{
             **POST_OPERATION,
         }}}, ("timeline_id","edits")),
    tool("workspace", "List media and artifacts already in this production workspace."),
    tool("read_project_text", "Read a UTF-8 text, JSON, subtitle, or DOCX script from the current workspace.",
         {"path": STR}, ("path",)),
    tool("write_project_text", "Save a new UTF-8 JSON, text, Markdown or subtitle file under artifacts/work/. Returns its project-relative path.",
         {"path": STR, "text": STR}, ("path", "text")),
    tool("save_content_plan", "Save an editable draft for human approval. Include pipeline, optional branch, concept, message, creativeDirection, artDirection, storyline, optional postDirection, voiceoverText and creativeReview (compare alternatives by hook, payoff and feasibility), progression array (Narrative/Visual/Emotional/Information/Persuasive/Rhythmic), and beats array with role, message, picture, sound and connection. Use the current content version, or 0 for a new draft.",
         {"draft": CONTENT_DRAFT, "version": {"type": "integer", "minimum": 0}}, ("draft", "version")),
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
