"""Background work and durable receipts for one production at a time per project."""

from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workshop import brand, media, planning, project, vertex
from workshop.project import WorkshopError

LOCK = threading.RLock()
EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="workshop")
ACTIVE: set[str] = set()
LOG = logging.getLogger("workshop")


def require_idle(project_id: str) -> None:
    if project_id in ACTIVE:
        raise WorkshopError("Dự án đang có tác vụ. Hãy chờ tác vụ hoàn tất.", 409)


def begin(directory: Path, state: dict, kind: str, total: int, detail: str, work) -> str:
    with LOCK:
        project_id = state["id"]
        require_idle(project_id)
        job_id = project.make_id()
        state["job"] = {
            "id": job_id, "kind": kind, "state": "running", "done": 0, "total": max(total, 1),
            "detail": detail, "error": None, "created": project.now(),
        }
        project.save(directory, state)
        ACTIVE.add(project_id)

    def progress(index: int, message: str) -> None:
        with LOCK:
            _, current = project.load(project_id)
            current["job"].update(done=index, detail=message)
            project.save(directory, current)

    def runner() -> None:
        try:
            message = work(job_id, progress)
            error = None
        except WorkshopError as exc:
            message, error = "Tác vụ cần xử lý thêm", str(exc)
        except Exception:
            LOG.exception("Background task %s failed", job_id)
            message, error = "Tác vụ gặp lỗi", "Xem nhật ký ứng dụng để biết chi tiết."
        finally:
            with LOCK:
                try:
                    _, current = project.load(project_id)
                    current["job"].update(
                        state="error" if error else "done", detail=message, error=error,
                        done=current["job"]["done"] if error else current["job"]["total"],
                    )
                    project.save(directory, current)
                finally:
                    ACTIVE.discard(project_id)

    EXECUTOR.submit(runner)
    return job_id


def plan_work(directory: Path, state: dict):
    def work(job_id, progress):
        data = planning.build_plan(directory, state, job_id)
        with LOCK:
            _, current = project.load(state["id"])
            planning.materialize_plan(current, data)
            project.save(directory, current, storyboard=True)
        return "Storyboard đã sẵn sàng để duyệt"
    return work


PENDING = {"sending", "unknown", "accepted", "downloaded"}


def pending_runs(state: dict, shots: list[dict], kind: str) -> list[dict]:
    shot_ids = {shot["id"] for shot in shots}
    return [run for run in state["vertexRuns"] if run["state"] in PENDING
            and run["shot"] in shot_ids and run["kind"] == kind]


def record(directory: Path, project_id: str, run_id: str, **updates) -> None:
    with LOCK:
        _, current = project.load(project_id)
        run = next((r for r in current["vertexRuns"] if r["id"] == run_id), None)
        if run:
            run.update(updates)
        else:
            current["vertexRuns"].append({"id": run_id, **updates})
        project.save(directory, current)


def deliver(directory: Path, state: dict, shot_id: str, run: dict, raw: Path) -> None:
    if run["kind"] == "take":
        take = media.import_take(directory, raw, state["aspect"], source="vertex", model=run["model"])
    else:
        ref_id = project.make_id()
        relative = f"assets/images/{ref_id}.jpg"
        media.save_image(raw, project.local(directory, relative))
        asset = {"id": ref_id, "name": f"{shot_id} · Khung đầu Nano Banana 2.1",
                 "role": "frame", "kind": "image", "path": relative}
    with LOCK:
        _, current = project.load(state["id"])
        shot = project.get_shot(current, shot_id)
        if run["kind"] == "take":
            shot["takes"].append(take)
        else:
            current["library"].append(asset)
            shot["first"] = asset["id"]
        entry = next(r for r in current["vertexRuns"] if r["id"] == run["id"])
        entry["state"] = "delivered"
        project.save(directory, current, storyboard=True)


def raw_file(directory: Path, run: dict) -> Path:
    suffix = "mp4" if run["kind"] == "take" else "img"
    return directory / "artifacts" / "vertex" / f"{run['id']}.{suffix}"


def save_raw(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.partial")
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def finish_run(directory: Path, state: dict, client: vertex.VertexClient, run: dict, progress, index: int) -> None:
    raw = raw_file(directory, run)
    if not raw.exists():
        progress(index, f"Chờ Vertex AI · {run['shot']}")
        try:
            payload = client.wait_video(run["model"], run["operation"])
        except vertex.ProviderError as exc:
            if exc.terminal:
                record(directory, state["id"], run["id"], state="failed", error=str(exc))
            raise
        save_raw(raw, payload)
        record(directory, state["id"], run["id"], state="downloaded")
    progress(index, f"Kiểm tra tệp nhận về · {run['shot']}")
    deliver(directory, state, run["shot"], run, raw)


def cloud_work(directory: Path, state: dict, shots: list[dict], kind: str, settings: dict):
    def work(job_id, progress):
        del job_id
        client = vertex.VertexClient(settings)
        for index, shot in enumerate(shots):
            shot_id = shot["id"]
            run_id = project.make_id()
            model = vertex.NANO if kind == "frame" else state["model"]
            run = {"id": run_id, "kind": kind, "shot": shot_id, "model": model,
                   "project": client.project, "created": project.now(), "state": "sending", "operation": None}

            def resolve(image_id: str | None) -> Path | None:
                asset = project.image_ref(state, image_id)
                if asset and asset.get("role") == brand.ROLE:    # the logo is composited at export, never given to the model
                    return None
                return project.local(directory, asset["path"]) if asset else None

            first, last = resolve(shot["first"]), resolve(shot["last"])
            photos = [p for item in shot["references"] if (p := resolve(item))]
            record(directory, state["id"], run_id, **{k: v for k, v in run.items() if k != "id"})
            progress(index, f"Gửi {shot_id} · {model}")
            try:
                if kind == "frame":
                    direction = f"Create exactly one cinematic opening frame, {state['aspect']}, with no labels or margins."
                    prompt = "\n".join([direction, state["bible"], shot["picture"], shot["opening"], shot["continuity"],
                                        shot["avoid"], *filter(None, [brand.frame_rules(state)])])
                    data = client.frame(prompt, state["aspect"], photos)
                    save_raw(raw_file(directory, run), data)
                    record(directory, state["id"], run_id, state="downloaded")
                else:
                    operation = client.start_video(model, planning.motion_prompt(state, shot), int(shot["seconds"]),
                                                   state["aspect"], first, last, f"{shot_id}-{run_id}")
                    run["operation"] = operation
                    record(directory, state["id"], run_id, state="accepted", operation=operation)
            except vertex.ProviderError as exc:
                status = "unknown" if exc.uncertain else "failed"
                record(directory, state["id"], run_id, state=status, error=str(exc))
                raise
            finish_run(directory, state, client, run, progress, index)
        return "Ảnh đầu đã cập nhật" if kind == "frame" else "Clip đã sẵn sàng để xem và chọn take"
    return work


def recovery_work(directory: Path, state: dict, run: dict, settings: dict):
    def work(job_id, progress):
        settings["project"] = run["project"]
        if raw_file(directory, run).exists():
            progress(0, f"Kiểm tra lại tệp · {run['shot']}")
            deliver(directory, state, run["shot"], run, raw_file(directory, run))
        else:
            client = vertex.VertexClient(settings)
            finish_run(directory, state, client, run, progress, 0)
        return "Đã lấy kết quả từ lượt Vertex đã gửi"
    return work


def draft_work(directory: Path, state: dict, shots: list[dict], settings: dict):
    """Create missing frames and cuts, select unreviewed takes, then export a labeled draft."""
    def work(job_id, progress):
        for index, original in enumerate(shots):
            _, current = project.load(state["id"])
            shot = project.get_shot(current, original["id"])

            def shot_progress(_step, message):
                progress(index, message)

            if not shot["takes"]:
                if shot["references"] and not shot["first"]:
                    cloud_work(directory, current, [shot], "frame", settings)(job_id, shot_progress)
                    _, current = project.load(state["id"])
                    shot = project.get_shot(current, original["id"])
                cloud_work(directory, current, [shot], "take", settings)(job_id, shot_progress)
            with LOCK:
                _, current = project.load(state["id"])
                shot = project.get_shot(current, original["id"])
                if not shot["selected"]:
                    shot["selected"] = shot["takes"][-1]["id"]
                    project.save(directory, current, storyboard=True)

        _, current = project.load(state["id"])
        active = project.active_shots(current)
        def render_progress(index, message):
            progress(len(shots) + index, message)

        export_work(directory, current, active, "Bản nháp tự động")(job_id, render_progress)
        return "Bản nháp MP4 đã xuất và sẵn sàng để duyệt"
    return work


def export_work(directory: Path, state: dict, shots: list[dict], label: str):
    def work(job_id, progress):
        result = media.export_cut(directory, state, shots, label, progress)
        with LOCK:
            _, current = project.load(state["id"])
            current["exports"].append(result)
            project.save(directory, current)
        return "Bản MP4 đã xuất và vượt qua kiểm tra giải mã"
    return work


FILM_FORMATS = {".mp4", ".mov", ".webm"}
BROWSER_CODECS = {"h264", "vp8", "vp9", "av1"}


def adopt_renders(directory: Path, project_id: str, run: dict) -> list[dict]:
    """List the films a finished tool run left in renders/ under Bản xuất, so they play in the full-film viewer.

    A film rendered again to the same path updates its entry. Returns each film's measured size and whether
    it is in the project's frame.
    """
    films = []
    for relative in run.get("files", []):
        if not relative.startswith("renders/") or Path(relative).suffix.lower() not in FILM_FORMATS:
            continue
        _, current = project.load(project_id)
        known = next((item["id"] for item in current["exports"] if item["path"] == relative), None)
        export_id = known or project.make_id()
        poster = f"assets/images/export-{export_id}.jpg"
        try:
            source = project.local(directory, relative)
            data = media.probe(source)
            if data["codec"] not in BROWSER_CODECS or not data["width"] or not data["height"]:
                continue
            still = project.local(directory, poster)
            still.parent.mkdir(parents=True, exist_ok=True)
            media.make_poster(source, still, data["seconds"], width=1000)
        except WorkshopError:
            continue
        with LOCK:
            _, current = project.load(project_id)
            width, height = media.dimensions(current["aspect"])
            fits = abs(data["width"] / data["height"] - width / height) < .02
            label = f"Agent · {Path(relative).stem}"[:120]
            if not fits:
                label += f" · lệch khung {data['width']}×{data['height']}"
            entry = {
                "id": export_id, "label": label, "path": relative, "poster": poster,
                "seconds": data["seconds"], "frames": data["frames"], "width": data["width"], "height": data["height"],
                "subtitle": None, "srt": None, "subtitleLanguage": None, "created": project.now(),
                "baseRevision": current["revision"], "source": "agent", "run": run["id"],
            }
            listed = next((item for item in current["exports"] if item["path"] == relative), None)
            if listed:
                listed.clear()
                listed.update(entry)
            else:
                current["exports"].append(entry)
            project.save(directory, current)
        films.append({"path": relative, "label": label, "width": data["width"], "height": data["height"],
                      "seconds": data["seconds"], "matchesProjectFrame": fits})
    return films


def caption_work(directory: Path, state: dict, source: dict, language: str):
    from workshop import captions

    def work(job_id, progress):
        result = captions.export(directory, state, source, language, job_id, progress)
        with LOCK:
            _, current = project.load(state["id"])
            current["exports"].append(result)
            project.save(directory, current)
        return f"Đã xuất video phụ đề {captions.LANGUAGES[language]} và tệp SRT"
    return work
