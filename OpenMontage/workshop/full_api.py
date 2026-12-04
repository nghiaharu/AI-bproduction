"""Full OpenMontage library, tool execution and pipeline routes."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.datastructures import UploadFile

from lib.checkpoint import read_checkpoint, write_checkpoint
from workshop import agent_backends, full_agent, full_catalog, full_tools, jobs, llm, project, vertex
from workshop.project import WorkshopError


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ToolInput(Payload):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_]+$")
    inputs: dict = Field(default_factory=dict)


class ProviderInput(Payload):
    key: str = Field(max_length=150)
    value: str = Field(max_length=12_000)


class ProductionInput(Payload):
    title: str = Field(min_length=1, max_length=140)
    brief: str = Field(default="", max_length=25_000)
    pipeline: str = Field(max_length=100)


AgentName = Literal["openai", "claude", "gemini"]
DEFAULT_AGENT = "gemini"


def saved_agent(state: dict) -> str:
    """Projects saved before the API switch may still say "codex"."""
    agent = state.get("agent") or DEFAULT_AGENT
    return "openai" if agent == "codex" else agent


class ChatInput(Payload):
    prompt: str = Field(min_length=2, max_length=35_000)
    agent: AgentName | None = None
    gemini_model: str | None = Field(default=None, max_length=80)


class ClaudeKeyInput(Payload):
    key: SecretStr


class OpenAIKeyInput(Payload):
    key: SecretStr
    model: str | None = Field(default=None, max_length=80)


class LLMSettingsInput(Payload):
    provider: Literal["gemini", "claude", "openai"]
    gemini_model: str | None = Field(default=None, max_length=80)


class ResultImport(Payload):
    path: str = Field(max_length=700)
    role: Literal["footage", "take", "character", "location", "prop", "frame", "reference", "logo", "music", "voice", "sfx", "audio", "subtitle"]
    shot: str | None = None


class GateInput(Payload):
    stage: str
    concept: str | None = None
    runtime: Literal["ffmpeg", "remotion", "hyperframes"] | None = None


def notebook(directory: Path, state: dict) -> dict:
    pipeline = full_catalog.pipeline(state.get("pipeline_type", "cinematic"))
    stages = []
    for row in pipeline["stages"] if state["mode"] == "native" else []:
        cp = read_checkpoint(directory.parent, state["id"], row["name"])
        stages.append({
            "name": row["name"], "guide": row["guide"], "approval": row.get("human_approval_default", False),
            "status": cp["status"] if cp else "waiting", "concepts": cp.get("artifacts", {}).get(
                "proposal_packet", {}).get("concept_options", []) if cp and row["name"] == "proposal" else [],
        })
    renders = [
        path.relative_to(directory).as_posix() for path in sorted((directory / "renders").glob("*"))
        if path.is_file() and path.resolve().is_relative_to(directory.resolve()) and path.suffix.lower() in {".mp4", ".mov", ".webm"}
    ]
    return {"pipeline": pipeline["name"], "agent": saved_agent(state), "geminiModel": state.get("geminiModel"),
            "stages": stages, "messages": full_agent.messages(directory)[-24:],
            "renders": renders}


def authorize_stage(directory: Path, state: dict, payload: GateInput) -> dict:
    manifest = full_catalog.pipeline(state["pipeline_type"])
    if not any(row["name"] == payload.stage for row in manifest["stages"]):
        raise WorkshopError("Bước không có trong pipeline.")
    cp = read_checkpoint(directory.parent, state["id"], payload.stage)
    if not cp or cp["status"] != "awaiting_human":
        raise WorkshopError("Bước này chưa có bản chờ duyệt.", 409)
    artifacts = cp["artifacts"]
    if payload.stage == "proposal":
        proposal = artifacts["proposal_packet"]
        runtime = payload.runtime or proposal["production_plan"].get("render_runtime")
        if not runtime or not full_tools.preflight()["engines"].get(runtime):
            raise WorkshopError("Hãy chọn một bộ dựng đang sẵn sàng.")
        concept = payload.concept or proposal["selected_concept"]["concept_id"]
        if not any(option["id"] == concept for option in proposal["concept_options"]):
            raise WorkshopError("Chọn một ý tưởng có trong đề xuất.")
        proposal["selected_concept"]["concept_id"] = concept
        proposal["production_plan"]["render_runtime"] = runtime
        proposal["approval"]["status"] = "approved"
    try:
        write_checkpoint(directory.parent, state["id"], payload.stage, "completed", artifacts,
                         pipeline_type=state["pipeline_type"], style_playbook=cp.get("style_playbook"),
                         checkpoint_policy=cp["checkpoint_policy"], human_approval_required=True, human_approved=True,
                         review=cp.get("review"), cost_snapshot=cp.get("cost_snapshot"), metadata=cp.get("metadata"))
    except ValueError as exc:
        raise WorkshopError(str(exc)) from exc
    full_agent.append(directory, "user", f"Đã duyệt bước {payload.stage}." + (
        f" Ý tưởng {concept}, bộ dựng {runtime}." if payload.stage == "proposal" else ""))
    return notebook(directory, state)


def register(app, add_upload):
    def import_file(directory, state, rid, payload):
        saved = full_tools.receipt(directory, rid)
        if saved["status"] != "done" or payload.path not in saved.get("files", []) or (
                Path(payload.path).suffix.lower() not in full_tools.MEDIA):
            raise WorkshopError("Chọn một tệp media trong biên nhận hoàn tất.")
        source = project.local(directory, payload.path)
        if not source.is_file():
            raise WorkshopError("Không còn tệp media trong dự án.", 404)
        with source.open("rb") as stream:
            add_upload(directory, state, UploadFile(file=stream, filename=source.name), payload.role, payload.shot)

    def agent_call(directory, state, name, args):
        full_agent.validate_call(name, args)
        if name == "import_result":
            with jobs.LOCK:
                directory, state = project.load(state["id"])
                payload = ResultImport.model_validate({k: v for k, v in args.items() if k != "id"})
                entry = [args["id"], payload.path, payload.role, payload.shot]
                imports = state.setdefault("agentImports", [])
                if entry not in imports:
                    import_file(directory, state, args["id"], payload)
                    imports.append(entry)
                    project.save(directory, state, storyboard=True)
            return {"path": payload.path, "role": payload.role, "imported": True}
        return full_agent.call_from_agent(directory, state, name, args)

    @app.get("/workshop/api/agents")
    def agents(agent: AgentName | None = None):
        return agent_backends.status(agent)

    @app.put("/workshop/api/agents/openai/key")
    def openai_key(payload: OpenAIKeyInput):
        return {"ok": True, "model": llm.save_openai_key(payload.key.get_secret_value(), payload.model)}

    @app.post("/workshop/api/agents/openai/check")
    def openai_check():
        return {"ok": True, "model": llm.check_openai_key()}

    @app.get("/workshop/api/llm")
    def llm_settings():
        return llm.status()

    @app.put("/workshop/api/llm")
    def save_llm_settings(payload: LLMSettingsInput):
        return llm.save_settings(payload.provider, payload.gemini_model)

    @app.put("/workshop/api/agents/claude/key")
    def claude_key(payload: ClaudeKeyInput):
        return {"ok": True, "model": agent_backends.save_claude_key(payload.key.get_secret_value())}

    @app.post("/workshop/api/agents/claude/check")
    def claude_check():
        return {"ok": True, "model": agent_backends.check_claude_key()}

    @app.post("/workshop/api/agents/gemini/check")
    def check_gemini_agent(model: str | None = None):
        selected = agent_backends.select_gemini_model(model)
        return {"ok": True, "model": selected, "tokens": agent_backends.gemini_probe(selected)}

    @app.get("/workshop/api/full")
    def library():
        return {"skills": full_catalog.skills(), "pipelines": full_catalog.pipelines()}

    @app.get("/workshop/api/full/preflight")
    def tools_ready(refresh: bool = False):
        return full_tools.preflight(force=refresh)

    @app.get("/workshop/api/full/guide")
    def guide(path: str, offset: int = 0):
        if offset < 0 or len(path) > 600:
            raise WorkshopError("Đường dẫn tài liệu không hợp lệ.")
        return full_catalog.guide(path, offset)

    @app.get("/workshop/api/full/pipelines/{name}")
    def manifest(name: str):
        return full_catalog.pipeline(name)

    @app.get("/workshop/api/full/tools/{name}")
    def tool_details(name: str):
        return full_tools.tool_info(name)

    @app.get("/workshop/api/full/providers")
    def setup_fields():
        return {"fields": full_tools.provider_fields()}

    @app.put("/workshop/api/full/providers")
    def set_provider(payload: ProviderInput):
        full_tools.save_field(payload.key, payload.value)
        return {"ok": True}

    @app.post("/workshop/api/full/productions", status_code=201)
    def new_production(payload: ProductionInput):
        manifest = full_catalog.pipeline(payload.pipeline)
        with jobs.LOCK:
            _, state = project.new_project(payload.title, payload.brief, "16:9", 30, vertex.OMNI,
                                           "native", pipeline_type=manifest["name"])
        return project.public_state(state)

    @app.get("/workshop/api/projects/{pid}/full/agent")
    def read_production(pid: str):
        directory, state = project.load(pid)
        return notebook(directory, state)

    @app.post("/workshop/api/projects/{pid}/full/agent", status_code=202)
    def ask_agent(pid: str, payload: ChatInput):
        with jobs.LOCK:
            jobs.require_idle(pid)
            directory, state = project.load(pid)
            agent = payload.agent or saved_agent(state)
            gemini_model = None
            if agent == "gemini":
                gemini_model = agent_backends.select_gemini_model(payload.gemini_model or state.get("geminiModel"))
                state["geminiModel"] = gemini_model
            work = full_agent.run_chat(directory, state, payload.prompt, agent, agent_call,
                                      gemini_model=gemini_model)
            state["agent"] = agent
            job = jobs.begin(directory, state, "openmontage-agent", 1,
                             f"Đang mở {agent_backends.LABELS[agent]}", work)
        return {"job": job}

    @app.post("/workshop/api/projects/{pid}/full/gate")
    def approve_stage(pid: str, payload: GateInput):
        with jobs.LOCK:
            jobs.require_idle(pid)
            directory, state = project.load(pid)
            if state["mode"] != "native":
                raise WorkshopError("Chỉ dùng checkpoint gốc trong dự án pipeline.")
            return authorize_stage(directory, state, payload)

    @app.get("/workshop/api/projects/{pid}/full/runs")
    def recent_runs(pid: str):
        directory, _ = project.load(pid)
        return [{k: val for k, val in row.items() if k not in {"result", "inputs", "fingerprint"}}
                for row in full_tools.history(directory)]

    @app.get("/workshop/api/projects/{pid}/full/runs/{rid}")
    def run_report(pid: str, rid: str):
        directory, _ = project.load(pid)
        return full_tools.receipt(directory, rid)

    @app.post("/workshop/api/projects/{pid}/full/runs", status_code=201)
    def prepare_run(pid: str, payload: ToolInput):
        directory, _ = project.load(pid)
        jobs.require_idle(pid)
        return full_tools.prepare(directory, payload.name, payload.inputs)

    @app.post("/workshop/api/projects/{pid}/full/runs/{rid}/start", status_code=202)
    def start_run(pid: str, rid: str, recover: bool = False):
        with jobs.LOCK:
            jobs.require_idle(pid)
            directory, state = project.load(pid)
            saved = full_tools.receipt(directory, rid)
            if recover and not saved["canRecover"]:
                raise WorkshopError("Biên nhận này chưa có mã Vertex có thể lấy lại.", 409)
            if not recover and saved["status"] != "prepared":
                raise WorkshopError("Lượt này đã được gửi. Xem biên nhận hiện có.", 409)

            def work(_job_id, _progress):
                done = full_tools.run(directory, rid, confirmed=True, recover=recover)
                if done["status"] != "done":
                    raise WorkshopError(done.get("error") or done.get("result", {}).get("error") or "Công cụ kết thúc với lỗi.")
                jobs.adopt_renders(directory, pid, done)
                return f"{saved['name']} đã hoàn tất"

            job = jobs.begin(directory, state, "openmontage-tool", 1, f"Đang chạy {saved['name']}", work)
        return {"job": job, "receipt": rid}

    @app.post("/workshop/api/projects/{pid}/full/runs/{rid}/import")
    def import_result(pid: str, rid: str, payload: ResultImport):
        with jobs.LOCK:
            jobs.require_idle(pid)
            directory, state = project.load(pid)
            import_file(directory, state, rid, payload)
            project.save(directory, state, storyboard=True)
            return project.public_state(state)
