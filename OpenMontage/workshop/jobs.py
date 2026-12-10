"""Background work and durable receipts for one production at a time per project."""

from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workshop import brand, media, planning, production_policy, project, vertex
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
        repairs = []
        def report(attempt, reason):
            repairs.append({"attempt":attempt, "reason":reason})
            progress(0, f"Tự sửa storyboard lần {attempt} / {planning.MAX_REPAIRS}")
        def retry(attempt, previous, reason):
            return planning.build_plan(directory, state, f"{job_id}-repair-{attempt}", repair=(previous, reason))
        data = planning.validate_with_repair(state, data, retry, report)
        if repairs:
            project.write_json(directory / "artifacts" / "planning" / f"{job_id}-repaired.json",
                               {"repairs":repairs,"storyboard":data})
        with LOCK:
            _, current = project.load(state["id"])
            if current.get("contentPlan") != state.get("contentPlan"):
                raise WorkshopError("Phương án Nội dung phim đã thay đổi trong lúc lập storyboard. Hãy chạy lại với bản đã duyệt.", 409)
            previous = {key: current.get(key) for key in ("scenes", "shots", "coverage", "posting",
                        "narrationCues", "storyboardContentVersion")}
            planning.materialize_plan(current, data)
            if current.get("intake") and previous["shots"]:
                archive = directory / "artifacts" / "storyboard-history" / f"{job_id}.json"
                project.write_json(archive, previous)
            project.save(directory, current, storyboard=True)
        result = "Storyboard đã tự sửa và sẵn sàng để duyệt" if repairs else "Storyboard đã sẵn sàng để duyệt"
        warnings = current.get("storyboardWarnings", [])
        return f"{result}. {warnings[0]}" if warnings else result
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


def deliver(directory: Path, state: dict, shot_id: str, run: dict, raw: Path, *, review=False) -> None:
    if run["kind"] == "take":
        take = media.import_take(directory, raw, state["aspect"], source="vertex", model=run["model"])
    else:
        ref_id = project.make_id()
        relative = f"assets/images/{ref_id}.jpg"
        media.save_image(raw, project.local(directory, relative))
        label = "Khung cuối" if run.get("imageTarget") == "last" else "Khung đầu"
        asset = {"id": ref_id, "name": f"{shot_id} · {label} · {run['model']}",
                 "model": run["model"],
                 "role": "frame", "kind": "image", "path": relative}
    from workshop import continuity, quality
    if run["kind"] == "frame":
        original = project.get_shot(state, shot_id)
        if not continuity.references(state, original):
            asset["continuityGroups"] = [key for key,row in continuity.groups(original).items()
                                         if row["kind"] != "style"]
    candidate = take if run["kind"] == "take" else asset
    if run["kind"] == "take" and not production_policy.silent_footage(state):
        from workshop.audio_review import review_speech
        expected = project.get_shot(state, shot_id).get("dialogue", "").strip()
        if expected:
            take["speechReview"] = review_speech(project.local(directory, take["path"]), expected, audio=take["audio"])
    if review:
        try:
            candidate["quality"] = quality.inspect(directory, state, candidate["path"],
                                                    project.get_shot(state, shot_id), visual=True)
        except WorkshopError as exc:
            candidate["quality"] = {"status":"unavailable","summary":str(exc),"findings":[]}
    with LOCK:
        _, current = project.load(state["id"])
        shot = project.get_shot(current, shot_id)
        if run["kind"] == "take":
            shot["takes"].append(take)
        else:
            current["library"].append(asset)
            if (asset.get("quality") or {}).get("status") != "block":
                shot[run.get("imageTarget", "first")] = asset["id"]
        entry = next(r for r in current["vertexRuns"] if r["id"] == run["id"])
        entry["state"] = "delivered"
        if "quality" in candidate:
            entry["qualityStatus"] = candidate["quality"]["status"]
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
    deliver(directory, state, run["shot"], run, raw, review=bool(run.get("qualityReview")))


def cloud_work(directory: Path, state: dict, shots: list[dict], kind: str, settings: dict):
    def work(job_id, progress):
        del job_id
        client = vertex.VertexClient(settings)
        for index, shot in enumerate(shots):
            shot_id = shot["id"]
            run_id = project.make_id()
            model = settings.get("image_model", vertex.NANO) if kind == "frame" else state["model"]
            image_target = settings.get("image_target", "first")
            run = {"id": run_id, "kind": kind, "shot": shot_id, "model": model,
                   "project": client.project, "created": project.now(), "state": "sending", "operation": None,
                   "qualityReview": bool(settings.get("quality_review"))}

            from workshop import continuity
            mode, inputs, photos = continuity.input_assets(directory,state,shot,kind,model,vertex.OMNI,
                                                            image_target=image_target)
            if kind == "frame":
                run.update(imageTarget=image_target, imageSize=vertex.IMAGE_SIZE, location="global")
            sent = {item["id"] for item in inputs}
            run.update(generationMode=mode, referenceInputs=inputs,
                       unsentReferenceIds=[asset["id"] for asset in continuity.references(state,shot)
                                           if asset["id"] not in sent])
            role_paths = {item["role"]:path for item,path in zip(inputs,photos)}
            first, last = role_paths.get("first_frame"), role_paths.get("last_frame")
            record(directory, state["id"], run_id, **{k: v for k, v in run.items() if k != "id"})
            progress(index, f"Gửi {shot_id} · {model}")
            try:
                if kind == "frame":
                    prompt = planning.frame_prompt(state, shot, target=image_target)
                    if inputs:
                        prompt += "\nReference order: " + ", ".join(
                            f"{i+1}: {item['role']} ({item['assetRole']})" for i,item in enumerate(inputs))
                    data = client.frame(prompt, state["aspect"], photos, model=model)
                    save_raw(raw_file(directory, run), data)
                    record(directory, state["id"], run_id, state="downloaded")
                else:
                    prompt = planning.motion_prompt(state, shot)
                    if mode == "reference_to_video":
                        prompt += "\nReference order: " + ", ".join(f"{i+1}: {item['role']} ({item['assetRole']})"
                                                                      for i,item in enumerate(inputs))
                    previous = next((take for take in reversed(shot["takes"])
                                     if any((take.get(key) or {}).get("findings") for key in ("quality","continuityReview"))), None)
                    if previous:
                        findings = [row for key in ("continuityReview","quality")
                                    for row in (previous.get(key) or {}).get("findings",[])]
                        corrections = [row["fix"] for row in findings if row["criterion"] in {"identity","person","graphics","physics","craft"}]
                        if corrections:
                            prompt += "\nQC corrections for this shot; preserve approved story and constraints: " + " ".join(corrections)[:1600]
                    operation = client.start_video(model, prompt, int(shot["seconds"]), state["aspect"], first, last,
                                                   f"{shot_id}-{run_id}", references=photos if mode == "reference_to_video" else ())
                    run["operation"] = operation
                    record(directory, state["id"], run_id, state="accepted", operation=operation)
            except vertex.ProviderError as exc:
                status = "unknown" if exc.uncertain else "failed"
                record(directory, state["id"], run_id, state=status, error=str(exc))
                raise
            finish_run(directory, state, client, run, progress, index)
            if kind == "frame" and run.get("qualityReview"):
                _, current = project.load(state["id"])
                if any(row["id"] == run_id and row.get("qualityStatus") == "block" for row in current["vertexRuns"]):
                    raise WorkshopError(f"{shot_id}: ảnh neo bị QC chặn. Ảnh và nhận xét còn trong Thư viện.", 422)
        return "Ảnh đầu đã cập nhật" if kind == "frame" else "Clip đã sẵn sàng để xem và chọn take"
    return work


def recovery_work(directory: Path, state: dict, run: dict, settings: dict):
    def work(job_id, progress):
        settings["project"] = run["project"]
        if raw_file(directory, run).exists():
            progress(0, f"Kiểm tra lại tệp · {run['shot']}")
            deliver(directory, state, run["shot"], run, raw_file(directory, run), review=bool(run.get("qualityReview")))
        else:
            client = vertex.VertexClient(settings)
            finish_run(directory, state, client, run, progress, 0)
        return "Đã lấy kết quả từ lượt Vertex đã gửi"
    return work


def draft_work(directory: Path, state: dict, shots: list[dict], settings: dict, *, automation=None):
    """Create missing frames and cuts, select unreviewed takes, then export a labeled draft."""
    def work(job_id, progress):
        auto_selected = set()
        for index, original in enumerate(shots):
            _, current = project.load(state["id"])
            shot = project.get_shot(current, original["id"])

            def shot_progress(_step, message):
                progress(index, message)

            if not shot["takes"]:
                from workshop.continuity import needs_anchor
                if needs_anchor(current, shot):
                    cloud_work(directory, current, [shot], "frame", settings)(job_id, shot_progress)
                    _, current = project.load(state["id"])
                    shot = project.get_shot(current, original["id"])
                cloud_work(directory, current, [shot], "take", settings)(job_id, shot_progress)
            with LOCK:
                _, current = project.load(state["id"])
                shot = project.get_shot(current, original["id"])
                if not shot["selected"]:
                    from workshop import quality
                    shot["selected"] = quality.choose_take(shot)["id"]
                    auto_selected.add(shot["id"])
                    project.save(directory, current, storyboard=True)

        _, current = project.load(state["id"])
        active = project.active_shots(current)
        if settings.get("quality_review"):
            from workshop import quality
            reports = quality.review_timeline(directory,current,progress)
            if reports:
                with LOCK:
                    _, current = project.load(state["id"])
                    for sid, tid, review in reports:
                        shot = project.get_shot(current,sid)
                        next(take for take in shot["takes"] if take["id"] == tid)["continuityReview"] = review
                        if sid in auto_selected and review["status"] == "block":
                            from workshop import continuity
                            alternatives = [take for take in shot["takes"] if quality.take_status(take) in {"pass","warning"}
                                            and (take.get("continuityReview") or {}).get("key")
                                            == continuity.take_review_key(current,shot,take)]
                            if alternatives:
                                shot["selected"] = quality.choose_take({**shot,"takes":alternatives})["id"]
                                shot["trim"] = None
                    project.save(directory,current)
                active = project.active_shots(current)
        from workshop import production_policy
        production_policy.require_voice_track(current, active, require_narration=False)
        from workshop import music
        if current.get("intake") and music.requested(current) and not music.has_music(current):
            try:
                receipt = music.prepare(directory, current)
            except WorkshopError as exc:
                current["bgmPreparationError"] = str(exc)
            else:
                current["bgmReceipt"] = receipt["id"]
                current.pop("bgmPreparationError", None)
            with LOCK:
                project.save(directory, current)

        if current.get("intake") and (current.get("contentPlan") or {}).get("voiceMode") != "none":
            from workshop.full_api import prepare_narration
            try:
                voice = prepare_narration(directory, current)
            except WorkshopError:
                pass  # Existing verified Native Audio, placed voice, or no usable provider.
            else:
                with LOCK:
                    _, latest = project.load(current["id"])
                    latest["voiceReceipt"] = voice["id"]
                    project.save(directory, latest)

        def render_progress(index, message):
            progress(len(shots) + index, message)

        try:
            production_policy.require_voice_track(current, active)
        except WorkshopError:
            label = "Bản nháp tự động · Chờ hoàn thiện âm thanh"
        else:
            label = "Bản nháp tự động"
        from workshop.quality import take_status
        blocked = [shot["id"] for shot in active if take_status(project.selected_take(shot) or {}) == "block"]
        if blocked:
            label += " · QC cần xử lý: " + ", ".join(blocked)
        export_work(directory, current, active, label, internal=True)(job_id, render_progress)
        if automation and (automation["audio"] or automation["post"]):
            from workshop.automated_finish import run
            return run(directory, current["id"], job_id, progress, automation)
        return f"{label} · MP4 đã xuất để xem trước"
    return work


def export_work(directory: Path, state: dict, shots: list[dict], label: str, *, internal=False, qc_exceptions=()):
    def work(job_id, progress):
        result = media.export_cut(directory, state, shots, label, progress)
        if internal:
            result["internalPreview"] = True
        if qc_exceptions:
            result["footageQcExceptions"] = list(qc_exceptions)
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
