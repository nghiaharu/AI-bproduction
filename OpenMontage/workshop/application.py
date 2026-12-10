"""Loopback API and UI. The upstream Backlot remains available at / and /p/."""

from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from typing import Literal
from xml.etree.ElementTree import ParseError

from fastapi import File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.staticfiles import StaticFiles

from backlot.server import create_app as create_backlot
from lib.paths import REPO_ROOT
from workshop import __version__
from workshop import brand, captions, jobs, llm, media, planning, project, vertex
from workshop.project import WorkshopError

UI = Path(__file__).with_name("ui")
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE = {".jpeg", ".jpg", ".png", ".webp"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
ROLES = {
    "character": IMAGE, "location": IMAGE, "prop": IMAGE, "frame": IMAGE, "reference": IMAGE, "logo": IMAGE,
    "script": {".docx", ".txt"}, "music": AUDIO, "voice": AUDIO, "sfx": AUDIO, "audio": AUDIO,
    "subtitle": {".srt"}, "footage": VIDEO, "take": VIDEO,
}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class CaptionRequest(Input):
    language: Literal["vi", "en", "ja"]
    source: str | None = Field(default=None, max_length=350)


class NewProject(Input):
    title: str = Field(min_length=1, max_length=140)
    brief: str = Field(default="", max_length=22_000)
    aspect: Literal["16:9", "9:16"] = "16:9"
    duration: int = Field(default=24, ge=4, le=180)
    model: str = vertex.OMNI
    mode: Literal["ai", "local"] = "ai"


class ShotFields(Input):
    title: str = Field(min_length=1, max_length=140)
    seconds: float = Field(ge=.2, le=300)
    picture: str = Field(default="", max_length=3000)
    opening: str = Field(default="", max_length=3000)
    action: str = Field(default="", max_length=3000)
    camera: str = Field(default="", max_length=3000)
    sound: str = Field(default="", max_length=3000)
    dialogue: str = Field(default="", max_length=3000)
    continuity: str = Field(default="", max_length=3000)
    risk: str = Field(default="", max_length=3000)
    check: str = Field(default="", max_length=3000)
    avoid: str = Field(default="", max_length=3000)
    first: str | None = None
    last: str | None = None
    references: list[str] = Field(default_factory=list, max_length=3)


class ShotAction(Input):
    action: Literal["select", "omit", "keep", "up", "down", "trim", "split", "transition", "audio"]
    take: str | None = None
    start: float | None = None
    end: float | None = None
    transition: Literal[tuple(sorted(project.TRANSITIONS))] | None = None
    seconds: float = Field(default=.5, ge=0, le=3)
    volume: int = Field(default=100, ge=0, le=100)


class SoundTrack(Input):
    id: str = Field(min_length=1, max_length=48)
    asset: str = Field(min_length=1, max_length=48)
    role: Literal["speech", "music", "sfx"]
    at: float = Field(ge=0, le=3600)
    volume: int = Field(ge=0, le=100)
    fadeIn: float = Field(default=0, ge=0, le=15)
    fadeOut: float = Field(default=0, ge=0, le=15)
    loop: bool = False
    inPoint: float = Field(default=0, ge=0)
    outPoint: float | None = Field(default=None, gt=0)
    license: str = Field(default="", max_length=300)


class SoundMix(Input):
    sourceVolume: int = Field(default=100, ge=0, le=100)
    duckMusic: bool = True
    normalize: bool = False
    tracks: list[SoundTrack] = Field(default_factory=list, max_length=40)
    nativeSpeech: list[str] = Field(default_factory=list, max_length=200)


class PlanRequest(Input):
    brief: str = Field(min_length=3, max_length=22_000)


class CloudRequest(Input):
    kind: Literal["take", "frame", "draft"]
    shot: str | None = None


class CloudStart(CloudRequest):
    image_model: Literal[vertex.NANO, vertex.NANO_LEGACY] = vertex.NANO
    image_target: Literal["first", "last"] = "first"
    quality_review: bool = False
    resume_finish: bool = False
    automate_audio: bool = False
    audio_music_budget: float = Field(default=0, ge=0, le=10)
    allow_token_tts: bool = False
    automate_post: bool = False
    allow_post_media: bool = False
    revision: int
    confirm: Literal[True]
    cloud_project: str


class ExportRequest(Input):
    label: str = Field(default="Bản phim", min_length=1, max_length=140)
    last: str | None = None
    internalPreview: bool = False
    acceptFootageQcException: bool = False
    # Logo of the brand at export. None keeps the project's setting (from the customer's answer on the website).
    watermark: bool | None = None
    endCard: bool | None = None
    corner: Literal[brand.CORNERS] | None = None


class SettingsInput(Input):
    project: str = Field(max_length=64)
    credential: str = Field(default="", max_length=1024)


def edit_project(project_id: str) -> tuple[Path, dict]:
    jobs.require_idle(project_id)
    return project.load(project_id)


def update_shot(state: dict, shot: dict, fields: ShotFields) -> None:
    data = fields.model_dump()
    for ref in [data["first"], data["last"], *data["references"]]:
        asset = project.image_ref(state, ref) if ref is not None else None
        if ref is not None and not asset:
            raise WorkshopError("Ảnh đã chọn không có trong thư viện.")
        if asset and asset.get("role") == brand.ROLE:
            raise WorkshopError("Logo được ghép vào phim ở bước xuất. Hãy chọn ảnh khác làm ảnh đầu, ảnh cuối hoặc tham chiếu.")
    if data["last"] and not data["first"]:
        raise WorkshopError("Cần một ảnh đầu khi chọn ảnh cuối.")
    shot.update(data)


def split_at(state: dict, shot: dict, point: float | None) -> None:
    if shot.get("nativeCue"):
        raise WorkshopError("Bỏ điểm cắt tiếng độc lập trước khi tách clip.", 422)
    take = project.selected_take(shot)
    if not take or point is None:
        raise WorkshopError("Hãy chọn take và vị trí tách.")
    start, end = shot["trim"] or (0, take["seconds"])
    point = round(point * project.FPS) / project.FPS
    if point - start < .2 or end - point < .2:
        raise WorkshopError("Vị trí tách phải để lại ít nhất 0,2 giây ở hai bên.")
    right = {**shot, "title": f'{shot["title"][:130]} · tiếp', "id": project.next_shot_id(state),
             "transition": {"kind": "cut", "seconds": 0}, "trim": [point, end]}
    shot["trim"] = [start, point]
    state["shots"].insert(state["shots"].index(shot) + 1, right)


def set_transition(state: dict, shot: dict, payload: ShotAction) -> None:
    kind = payload.transition or "cut"
    duration = 0 if kind == "cut" else round(payload.seconds * project.FPS) / project.FPS
    active = project.active_shots(state)
    if kind != "cut" and (not active or shot not in active[1:] or duration < .125):
        raise WorkshopError("Cần góc đứng trước và ít nhất 0,125 giây để chuyển chồng hình.")
    shot["transition"] = {"kind": kind, "seconds": duration}
    issues = project.timeline(active)["issues"]
    if kind != "cut" and any(shot["id"] in issue for issue in issues):
        raise WorkshopError(next(issue for issue in issues if shot["id"] in issue))


def cloud_selection(state: dict, body: CloudRequest) -> list[dict]:
    from workshop import production_policy
    production_policy.require_plan(state, storyboard=True)
    production_policy.require_valid(state)
    if body.kind == "draft":
        production_policy.require_voice_track(state, require_narration=False)
    if not state["approved"]:
        raise WorkshopError("Hãy duyệt storyboard trước khi gửi lượt tạo.")
    if body.kind == "draft":
        if body.shot:
            raise WorkshopError("Bản nháp tự động dùng toàn bộ dòng thời gian.")
        shots = project.active_shots(state)
    elif body.shot:
        shots = [project.get_shot(state, body.shot)]
    elif body.kind == "take":
        shots = [shot for shot in project.active_shots(state) if not shot["takes"]]
    else:
        raise WorkshopError("Hãy chọn góc để tạo khung đầu.")
    if not shots:
        raise WorkshopError("Các góc đang dùng đều có take để xem.")
    if any(shot["omitted"] for shot in shots):
        raise WorkshopError("Hãy đưa góc quay trở lại bản dựng trước khi tạo.")
    generated = [s for s in shots if not s["takes"]] if body.kind == "draft" else shots
    from workshop.continuity import needs_anchor
    missing_frames = [s for s in generated if needs_anchor(state, s)]
    if body.kind == "take" and missing_frames:
        ids = ", ".join(shot["id"] for shot in missing_frames)
        raise WorkshopError(f"{ids}: chọn Tạo ảnh khung hình hoặc Tạo bản nháp tự động để có khung đầu trước khi tạo video.", 422)
    blocked = jobs.pending_runs(state, generated, "take" if body.kind == "draft" else body.kind)
    if body.kind == "draft":
        blocked += jobs.pending_runs(state, missing_frames, "frame")
    if blocked:
        ids = ", ".join(dict.fromkeys(r["shot"] for r in blocked))
        raise WorkshopError(f"Còn lượt Vertex cần kiểm tra ở {ids}. Dùng Lấy kết quả nếu có mã đã lưu.", 409)
    for shot in generated:
        if (body.kind == "frame" or body.kind == "draft" and draft_needs_frame(state, shot)) and not shot["opening"] and not shot["picture"]:
            raise WorkshopError(f"Thêm mô tả khung hình cho {shot['id']} trước.")
        if body.kind in {"take", "draft"}:
            production_policy.require_spoken_timing(state, shot)
            if not vertex.allows_length(state["model"], shot["seconds"]):
                raise WorkshopError(f"Thời lượng của {shot['id']} chưa phù hợp với model.")
            if not shot["action"].strip():
                raise WorkshopError(f"Thêm chuyển động cho {shot['id']} trước khi tạo.")
    return shots


def draft_needs_frame(state: dict, shot: dict) -> bool:
    from workshop.continuity import needs_anchor
    return not shot["takes"] and needs_anchor(state, shot)


def read_upload(upload: UploadFile, dest: Path, max_bytes: int) -> None:
    size = 0
    with dest.open("wb") as writer:
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                raise WorkshopError("Tệp vượt dung lượng nhập cho định dạng này.", 413)
            writer.write(chunk)
    if not size:
        raise WorkshopError("Tệp đang trống.")


def add_upload(directory: Path, state: dict, upload: UploadFile, role: str, shot_id: str | None,
               subtitle_language: str = "und") -> None:
    name = Path((upload.filename or "").replace("\\", "/")).name[:140]
    extension = Path(name).suffix.lower()
    if role not in ROLES or extension not in ROLES[role]:
        raise WorkshopError("Loại tệp không phù hợp với mục đã chọn.")
    take_shot = project.get_shot(state, shot_id) if role == "take" and shot_id else None
    if role == "take" and not take_shot:
        raise WorkshopError("Hãy chọn góc quay để nhập take.")
    max_bytes = 500 * 1024 ** 2 if extension in VIDEO else (100 if extension in AUDIO else 25) * 1024 ** 2
    with tempfile.TemporaryDirectory(prefix="workshop-import-", dir=directory / "artifacts") as staging:
        raw = Path(staging) / f"input{extension}"
        read_upload(upload, raw, max_bytes)
        if role in {"footage", "take"}:
            media.require_media()
            take = media.import_take(directory, raw, state["aspect"], source="import")
            if not take_shot:
                if not state["scenes"]:
                    state["scenes"].append({"id": "SC-01", "title": "Cảnh 1", "intent": ""})
                take_shot = project.default_shot(
                    project.next_shot_id(state), state["scenes"][-1]["id"], Path(name).stem, take["seconds"],
                )
                take_shot["selected"] = take["id"]
                state["shots"].append(take_shot)
            take_shot["takes"].append(take)
            return
        asset_id = project.make_id()
        asset = {"id": asset_id, "name": name, "role": role}
        if role == brand.ROLE:
            # The brand logo keeps its transparency (PNG) and is composited at export; models never redraw it.
            asset.update(kind="image", path=f"assets/images/{asset_id}.png")
            try:
                details = brand.save_logo(raw, project.local(directory, asset["path"]))
            except brand.BrandError as exc:
                raise WorkshopError(str(exc)) from exc
            asset.update(transparent=details["transparent"], colours=details["colours"])
        elif extension in IMAGE:
            asset.update(kind="image", path=f"assets/images/{asset_id}.jpg")
            media.save_image(raw, project.local(directory, asset["path"]))
        elif role == "script":
            try:
                if not planning.script_text(raw).strip():
                    raise WorkshopError("Kịch bản không có văn bản để đọc.")
            except (OSError, KeyError, ParseError, zipfile.BadZipFile, UnicodeError) as exc:
                raise WorkshopError("Không đọc được kịch bản. Hãy dùng DOCX hoặc TXT UTF-8.") from exc
            asset.update(kind="script", path=f"artifacts/{asset_id}{extension}")
            os.replace(raw, project.local(directory, asset["path"]))
        elif role == "subtitle":
            media.require_media()
            relative, preview = f"assets/{asset_id}.srt", f"assets/{asset_id}.vtt"
            media.to_webvtt(raw, project.local(directory, preview))
            os.replace(raw, project.local(directory, relative))
            asset.update(kind="subtitle", path=relative, preview=preview, language=subtitle_language)
        else:
            media.require_media()
            details = media.probe(raw, expect_video=False)
            sound_dir = "music" if role == "music" else "audio"
            asset.update(kind="audio", path=f"assets/{sound_dir}/{asset_id}{extension}", seconds=details["seconds"])
            os.replace(raw, project.local(directory, asset["path"]))
        state["library"].append(asset)


def create_app():
    # Load the provider secret only in the server process.
    if not os.environ.get("ELEVENLABS_API_KEY", "").strip():
        from dotenv import dotenv_values

        value = dotenv_values(Path(__file__).resolve().parent.parent / ".env").get("ELEVENLABS_API_KEY")
        if value and value.strip():
            os.environ["ELEVENLABS_API_KEY"] = value.strip()
    app = create_backlot()

    @app.exception_handler(WorkshopError)
    async def workshop_error(request: Request, exc: WorkshopError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    from workshop import auth, intake
    auth.install(app)
    intake.install(app)

    @app.middleware("http")
    async def local_writes(request: Request, call_next):
        if request.url.path.startswith("/workshop/api/") and request.method not in {"GET", "HEAD"}:
            origin = request.headers.get("origin")
            if request.headers.get("x-workshop") != "1" or (origin and origin != str(request.base_url).rstrip("/")):
                return JSONResponse({"detail": "Yêu cầu phải đến từ cửa sổ Xưởng Dựng."}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/workshop"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/workshop")
    @app.get("/workshop/p/{project_id}")
    def frontend(project_id: str | None = None):
        return FileResponse(UI / "index.html", media_type="text/html")

    @app.get("/workshop/license")
    def license_page():
        return FileResponse(REPO_ROOT / "LICENSE", media_type="text/plain")

    @app.get("/workshop/api/health")
    def health():
        return {"ok": True, "app": "xuong-dung-phim", "version": __version__}

    @app.get("/workshop/api/status")
    def status(force: bool = False, media_only: bool = False):
        if media_only:
            return {"media": media.media_ready()}
        settings = vertex.get_settings()
        return {
            "llm": llm.status(),
            "vertex": {"project": settings.get("project"), "checked": settings.get("checked")},
            "media": media.media_ready(), "models": vertex.MODELS,
        }

    @app.get("/workshop/api/settings")
    def settings():
        return vertex.get_settings()

    @app.post("/workshop/api/settings")
    def save_settings(payload: SettingsInput):
        result = vertex.configure(payload.project, payload.credential)
        from workshop.full_tools import reset_preflight
        reset_preflight()
        return result

    @app.post("/workshop/api/settings/check")
    def check_vertex():
        current = vertex.get_settings()
        vertex.VertexClient(current).probe()
        with vertex.SETTINGS_LOCK:
            if vertex.get_settings() == current:
                current["checked"] = project.now()
                project.write_json(vertex.settings_path(), current)
        return {"ok": True, "project": current["project"], "checked": current.get("checked"), "rendered": False}

    @app.get("/workshop/api/projects")
    def list_projects(trashed: bool = False):
        with jobs.LOCK:
            return project.projects(trashed=trashed)

    @app.post("/workshop/api/projects/{pid}/lifecycle/{operation}")
    def project_lifecycle(pid: str, operation: Literal["trash", "restore", "purge"]):
        with jobs.LOCK:
            if pid in jobs.ACTIVE:
                raise WorkshopError("Hãy đợi tác vụ đang chạy hoàn tất.", 409)
            project.change_lifecycle(pid, operation)
        return {"ok": True}

    @app.post("/workshop/api/projects", status_code=201)
    def create_project(payload: NewProject):
        if payload.model not in vertex.MODELS:
            raise WorkshopError("Model video không có trong danh sách.")
        with jobs.LOCK:
            _, state = project.new_project(**payload.model_dump())
        return project.public_state(state)

    @app.get("/workshop/api/projects/{pid}")
    def get_project(pid: str):
        with jobs.LOCK:
            _, state = project.load(pid)
            return project.public_state(state, running=pid in jobs.ACTIVE)

    @app.put("/workshop/api/projects/{pid}/content-plan")
    def save_content_plan(pid: str, payload: dict):
        from workshop import content_plan
        with jobs.LOCK:
            directory, state = edit_project(pid)
            if payload.get("revision") != state["revision"]:
                raise WorkshopError("Dự án đã đổi. Mở lại trước khi lưu.", 409)
            content_plan.save_draft(state, payload)
            project.save(directory, state)
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/content-plan/approve")
    def approve_content_plan(pid: str, payload: dict):
        from workshop import content_plan
        with jobs.LOCK:
            directory, state = edit_project(pid)
            content_plan.approve(state, payload.get("version"))
            project.save(directory, state)
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/upload")
    def upload(pid: str, file: UploadFile = File(...), role: str = Form(...), shot: str | None = Form(None),
               subtitle_language: Literal["vi", "en", "ja", "und"] = Form("und")):
        # Serializes imports with mutations and job scheduling so ordering cannot be lost.
        with jobs.LOCK:
            directory, state = edit_project(pid)
            try:
                add_upload(directory, state, file, role, shot, subtitle_language)
                project.save(directory, state, storyboard=True)
            finally:
                file.file.close()
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/plan", status_code=202)
    def plan(pid: str, body: PlanRequest):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            from workshop import production_policy
            production_policy.require_plan(state)
            if state.get("intake") and jobs.pending_runs(state, state["shots"], "frame") + jobs.pending_runs(state, state["shots"], "take"):
                raise WorkshopError("Hãy xử lý lượt Vertex đang chờ trước khi thay storyboard.", 409)
            if not state.get("intake") and any(shot["takes"] for shot in state["shots"]):
                raise WorkshopError("Dự án đã có footage. Bạn có thể sửa từng góc hoặc tạo dự án mới.")
            state["brief"] = body.brief
            llm.require_ready()
            job = jobs.begin(directory, state, "plan", 1, f"{llm.status()['label']} đang phân cảnh và tự kiểm prompt",
                             jobs.plan_work(directory, state))
        return {"job": job}

    @app.post("/workshop/api/projects/{pid}/approve")
    def approve(pid: str):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            if not project.active_shots(state):
                raise WorkshopError("Cần có ít nhất một góc quay trong storyboard.")
            from workshop import production_policy
            production_policy.require_plan(state, storyboard=True)
            production_policy.require_valid(state)
            state["approved"] = True
            project.save(directory, state)
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/shots", status_code=201)
    def new_shot(pid: str, payload: ShotFields):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            if not state["scenes"]:
                state["scenes"].append({"id": "SC-01", "title": "Cảnh 1", "intent": ""})
            shot = project.default_shot(project.next_shot_id(state), state["scenes"][-1]["id"],
                                       payload.title, payload.seconds)
            update_shot(state, shot, payload)
            state["shots"].append(shot)
            project.save(directory, state, storyboard=True)
            return {"project": project.public_state(state), "shot": shot["id"]}

    @app.put("/workshop/api/projects/{pid}/shots/{sid}")
    def edit_shot(pid: str, sid: str, payload: ShotFields):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            shot = project.get_shot(state, sid)
            update_shot(state, shot, payload)
            project.save(directory, state, storyboard=True)
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/shots/{sid}/action")
    def shot_action(pid: str, sid: str, payload: ShotAction):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            shot = project.get_shot(state, sid)
            action = payload.action
            if action == "select":
                if not any(take["id"] == payload.take for take in shot["takes"]):
                    raise WorkshopError("Không tìm thấy take.")
                if shot["selected"] != payload.take:
                    shot.update(selected=payload.take, trim=None)
                    shot.pop("nativeCue", None)
            elif action in {"omit", "keep"}:
                shot["omitted"] = action == "omit"
            elif action == "split":
                split_at(state, shot, payload.start)
            elif action == "transition":
                set_transition(state, shot, payload)
            elif action == "audio":
                shot["sourceVolume"] = payload.volume
            elif action == "trim":
                take = project.selected_take(shot)
                if payload.start is None and payload.end is None:
                    shot["trim"] = None
                elif not take or payload.start is None or payload.end is None or not 0 <= payload.start < payload.end <= take["seconds"]:
                    raise WorkshopError("Điểm cắt phải nằm trong thời lượng take đang dùng.")
                elif payload.end - payload.start < .2:
                    raise WorkshopError("Giữ ít nhất 0,2 giây của góc quay.")
                else:
                    shot["trim"] = [round(payload.start, 3), round(payload.end, 3)]
            else:
                index = state["shots"].index(shot)
                offset = -1 if action == "up" else 1
                other = index + offset
                if 0 <= other < len(state["shots"]):
                    state["shots"][index], state["shots"][other] = state["shots"][other], state["shots"][index]
            project.save(directory, state, storyboard=True)
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/shots/{sid}/extract-audio")
    def extract_audio(pid: str, sid: str):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            shot = project.get_shot(state, sid)
            take = project.selected_take(shot)
            prior = next((a for a in state["library"] if take and a.get("fromTake") == take["id"]), None)
            asset = prior or media.extract_sound(directory, shot)
            if not prior:
                state["library"].append(asset)
                project.save(directory, state, storyboard=True)
            return {"project": project.public_state(state), "asset": asset["id"]}

    @app.put("/workshop/api/projects/{pid}/post")
    def edit_post(pid: str, payload: dict):
        from workshop import post
        with jobs.LOCK:
            directory, state = edit_project(pid)
            post.apply(state, payload)
            project.save(directory, state, storyboard=True)
            return project.public_state(state)

    @app.put("/workshop/api/projects/{pid}/audio-mix")
    def save_mix(pid: str, payload: SoundMix):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            from workshop import post, production_policy
            mix = payload.model_dump()
            production_policy.validate_audio_mix(state, mix)
            before = post.snapshot(state)
            post.remember(state, before, {**before, "audioMix": mix})
            project.save(directory, state, storyboard=True)
            return project.public_state(state)

    @app.post("/workshop/api/projects/{pid}/quote")
    def quote_cloud(pid: str, payload: CloudRequest):
        with jobs.LOCK:
            _, state = edit_project(pid)
            selection = cloud_selection(state, payload)
            settings = vertex.get_settings()
            sends = [s for s in selection if not s["takes"]] if payload.kind == "draft" else selection
            cloud_project = vertex.validate_project(settings.get("project", "")) if sends else ""
            image_count = sum(draft_needs_frame(state, s) for s in selection) if payload.kind == "draft" else 0
            video_kind = "take" if payload.kind == "draft" else payload.kind
            from workshop import continuity
            image_shots = selection if payload.kind == "frame" else [s for s in selection if payload.kind == "draft" and draft_needs_frame(state, s)]
            cost = 0 if payload.kind == "frame" else sum(vertex.media_quote(state["model"], s["seconds"], video_kind) for s in sends)
            cost += sum(vertex.image_quote(len(continuity.references(state, s, limit=None))) for s in image_shots)
            return {
                "project": cloud_project, "automationProject": settings.get("project", "") if payload.kind == "draft" else "",
                "automation": {"version": 1, "musicUsd": 0.08, "ttsMaxCalls": 1, "postMaxCalls": 4}
                              if payload.kind == "draft" and settings.get("project") else None,
                "kind": payload.kind, "shot": payload.shot,
                "items": [{"id": s["id"], "title": s["title"], "seconds": s["seconds"],
                           "first": bool(s["first"]), "last": bool(s["last"]),
                           "existing": bool(s["takes"]), "newFrame": payload.kind == "draft" and draft_needs_frame(state, s)}
                          for s in selection],
                "baseUsd": round(cost, 4), "imageCount": image_count,
                "model": vertex.NANO if payload.kind == "frame" else state["model"],
                "imageModels": vertex.IMAGE_MODELS, "imageSize": vertex.IMAGE_SIZE,
                "pricing": vertex.PRICING, "revision": state["revision"],
            }

    @app.post("/workshop/api/projects/{pid}/generate", status_code=202)
    def generate(pid: str, payload: CloudStart):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            if payload.revision != state["revision"]:
                raise WorkshopError("Storyboard đã thay đổi. Mở lại dự toán để tiếp tục.", 409)
            if (payload.allow_token_tts or payload.audio_music_budget) and not payload.automate_audio:
                raise WorkshopError("Chọn âm thanh tự động để cấp quyền TTS hoặc ngân sách nhạc.", 422)
            if payload.allow_post_media and not payload.automate_post:
                raise WorkshopError("Chọn hậu kỳ tự động để cấp quyền phân tích media.", 422)
            if payload.kind != "draft" and (payload.automate_audio or payload.automate_post):
                raise WorkshopError("Tự động hóa âm thanh và hậu kỳ chỉ áp dụng cho bản nháp.", 422)
            shots = cloud_selection(state, payload)
            if payload.resume_finish and (payload.kind != "draft" or not (payload.automate_audio or payload.automate_post)
                    or payload.quality_review or any(not project.selected_take(shot) for shot in shots)):
                raise WorkshopError("Tiếp tục riêng âm thanh hoặc hậu kỳ cần đủ take đã chọn và quyền tương ứng.",422)
            if payload.image_target == "last" and (payload.kind != "frame" or any(not s["first"] for s in shots)):
                raise WorkshopError("Chọn ảnh khung đầu trước khi tạo khung cuối.", 422)
            settings = {**vertex.get_settings(), "quality_review": payload.quality_review,
                        "image_model": payload.image_model, "image_target": payload.image_target}
            sends = any(not s["takes"] for s in shots) if payload.kind == "draft" else True
            if sends and vertex.validate_project(settings.get("project", "")) != payload.cloud_project:
                raise WorkshopError("Dự án Google Cloud đã thay đổi. Mở lại dự toán.", 409)
            media.require_media()
            if payload.kind == "draft":
                if payload.automate_audio or payload.automate_post or payload.quality_review:
                    configured = vertex.validate_project(settings.get("project", ""))
                    if configured != payload.cloud_project:
                        raise WorkshopError("Dự án Google Cloud đã thay đổi. Mở lại dự toán để tiếp tục.", 409)
                automation = {"audio": payload.automate_audio, "musicBudget": payload.audio_music_budget,
                              "tokenTts": payload.allow_token_tts, "post": payload.automate_post,
                              "visual": payload.allow_post_media, "cloudProject": payload.cloud_project}
                if payload.resume_finish:
                    from workshop.automated_finish import run
                    def work(job_id, progress):
                        return run(directory,pid,job_id,progress,automation)
                    job = jobs.begin(directory,state,"finish",1,"Tiếp tục âm thanh hoặc hậu kỳ",work)
                else:
                    work = jobs.draft_work(directory, state, shots, settings, automation=automation)
                    job = jobs.begin(directory, state, "draft", len(shots) * 2, "Chuẩn bị bản nháp tự động", work)
            else:
                work = jobs.cloud_work(directory, state, shots, payload.kind, settings)
                job = jobs.begin(directory, state, payload.kind, len(shots), "Chuẩn bị gửi tới Vertex AI", work)
        return {"job": job}

    @app.post("/workshop/api/projects/{pid}/recover/{run_id}", status_code=202)
    def recover(pid: str, run_id: str):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            run = next((r for r in state["vertexRuns"] if r["id"] == run_id and r["state"] in jobs.PENDING), None)
            if not run or (not run["operation"] and not jobs.raw_file(directory, run).is_file()):
                raise WorkshopError("Chưa có mã Vertex hoặc tệp đã tải để lấy kết quả. Hãy kiểm tra lượt tạo trong Cloud.")
            job = jobs.begin(directory, state, "recover", 1, "Đang lấy kết quả từ mã hiện có",
                             jobs.recovery_work(directory, state, run, vertex.get_settings()))
        return {"job": job}

    @app.post("/workshop/api/projects/{pid}/export", status_code=202)
    def export(pid: str, payload: ExportRequest):
        from workshop import production_policy
        with jobs.LOCK:
            directory, state = edit_project(pid)
            production_policy.require_plan(state, storyboard=True)
            production_policy.require_valid(state)
            media.require_media()
            shots = project.active_shots(state)
            if payload.last:
                last = next((i for i, shot in enumerate(shots) if shot["id"] == payload.last), None)
                if last is None:
                    raise WorkshopError("Không tìm thấy điểm kết thúc đã chọn.")
                shots = shots[:last + 1]
            if not shots:
                raise WorkshopError("Chưa có góc quay nào để xuất.")
            missing = [s["id"] for s in shots if not project.selected_take(s)]
            if missing:
                raise WorkshopError("Hãy chọn take cho " + ", ".join(missing[:8]) + " trước khi xuất.")
            if issues := project.timeline(shots)["issues"]:
                raise WorkshopError(issues[0])
            from workshop.quality import take_status
            blocked = [shot["id"] for shot in shots if take_status(project.selected_take(shot)) == "block"]
            if blocked and not payload.internalPreview and not payload.acceptFootageQcException:
                raise WorkshopError("QC chặn " + ", ".join(blocked) +
                                    ". Đổi take, sửa footage hoặc xác nhận ngoại lệ khi xuất.", 409)
            production_policy.require_voice_track(state, shots, require_narration=not payload.internalPreview)
            chosen = {key: value for key, value in (("watermark", payload.watermark), ("endCard", payload.endCard),
                                                    ("corner", payload.corner)) if value is not None}
            if chosen:
                state["branding"] = {**brand.settings(state), **chosen}
            label = "Xem trước nội bộ · Có thể chưa hoàn thiện âm thanh" if payload.internalPreview else payload.label
            job = jobs.begin(directory, state, "export", len(shots), "Chuẩn bị ghép phim",
                             jobs.export_work(directory, state, shots, label, internal=payload.internalPreview,
                                              qc_exceptions=blocked if not payload.internalPreview else ()))
        return {"job": job}

    @app.get("/workshop/api/projects/{pid}/captions")
    def caption_setup(pid: str):
        directory, state = project.load(pid)
        return {"sources": [{k: row[k] for k in ("id", "label")} for row in captions.sources(directory, state)],
                "whisper": captions.status(), "llm": llm.status()}

    @app.post("/workshop/api/projects/{pid}/captions", status_code=202)
    def caption_export(pid: str, payload: CaptionRequest):
        with jobs.LOCK:
            directory, state = edit_project(pid)
            media.require_media()
            options = captions.sources(directory, state)
            selected = next((row for row in options if row["id"] == payload.source), None) if payload.source else (
                options[0] if options else None)
            if selected is None:
                raise WorkshopError("Hãy chọn một bản video có sẵn hoặc hoàn tất take trên dòng thời gian.")
            if not captions.status():
                raise WorkshopError("Bộ chạy faster-whisper chưa sẵn sàng trong Python của ứng dụng.", 503)
            llm.require_ready()
            shots = len(project.active_shots(state)) if selected["path"] is None else 0
            job = jobs.begin(directory, state, "captions", shots + 4, "Chuẩn bị nguồn tạo phụ đề",
                             jobs.caption_work(directory, state, selected, payload.language))
        return {"job": job}

    from workshop.full_api import register as register_openmontage
    register_openmontage(app, add_upload)
    app.mount("/workshop/static", StaticFiles(directory=UI), name="workshop-static")
    return app
