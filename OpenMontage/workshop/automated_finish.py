"""Run the authorized finishing steps after the draft has been rendered."""
from workshop import full_tools, jobs, music, post, post_agent, production_policy, project, vertex
from workshop.full_api import prepare_narration
from workshop.narration import place as place_voice
from workshop.project import WorkshopError


def run(directory, pid, job_id, progress, policy):
    def update(stage, status, **details):
        with jobs.LOCK:
            _, state = project.load(pid)
            state.setdefault("automatedFinish", {})[stage] = {"status": status, **details}
            project.save(directory, state)

    def apply_audio(stage, receipt, place):
        progress(0, f"Đang hoàn thiện âm thanh · {stage}")
        keys = set(receipt["inputs"]) - {"output_path"}
        prior = next((old for old in full_tools.history(directory)
                      if old["name"] == receipt["name"] and old["status"] == "done"
                      and all(old["inputs"].get(k) == receipt["inputs"][k] for k in keys)), None)
        update(stage, "running", receipt=(prior or receipt)["id"])
        result = prior or full_tools.run(directory, receipt["id"], confirmed=True)
        if result["status"] != "done":
            raise WorkshopError(result.get("error") or (result.get("result") or {}).get("error")
                                or "Công cụ âm thanh không trả về tệp.", 409)
        with jobs.LOCK:
            _, state = project.load(pid)
            place(directory, state, result)
            project.save(directory, state)
        update(stage, "placed", receipt=result["id"])

    def configured():
        if vertex.get_settings().get("project") != policy["cloudProject"]:
            raise WorkshopError("Kết nối Google Cloud đã đổi kể từ khi xác nhận.", 409)

    _, state = project.load(pid)
    if policy["audio"]:
        if music.requested(state) and not music.has_music(state):
            try:
                configured()
                receipt = music.prepare(directory, state)
                price = receipt.get("estimatedUsd")
                if price is None or price > policy["musicBudget"]:
                    raise WorkshopError("Chi phí Lyria vượt mức đã cấp.", 409)
                apply_audio("music", receipt, music.place)
            except WorkshopError as exc:
                update("music", "attention", error=str(exc))
        _, state = project.load(pid)
        shots = project.active_shots(state)
        native = production_policy.native_voice_windows(state, shots)
        needs_voice = not (state.get("contentPlan") or {}).get("voiceMode") == "none" and any(
            (shot.get("dialogue") or "").strip() and shot["id"] not in native for shot in shots)
        has_speech = any(t["role"] in {"speech","voice"} and t["volume"] for t in project.audio_mix(state)["tracks"])
        if needs_voice and not has_speech:
            try:
                configured()
                receipt = prepare_narration(directory, state)
                if not policy["tokenTts"]:
                    update("voice", "prepared", receipt=receipt["id"])
                else:
                    apply_audio("voice", receipt, place_voice)
            except WorkshopError as exc:
                _, latest = project.load(pid)
                prior = (latest.get("automatedFinish") or {}).get("voice") or {}
                update("voice", "attention", receipt=prior.get("receipt"), error=str(exc))

    _, state = project.load(pid)
    try:
        production_policy.require_voice_track(state)
    except WorkshopError as exc:
        update("audioQc", "attention", error=str(exc))
    else:
        update("audioQc", "passed")

    if policy["audio"]:
        _, state = project.load(pid)
        if not any(row.get("postId") == post.identity(state) for row in state["exports"]):
            try:
                ready = (state.get("automatedFinish") or {}).get("audioQc", {}).get("status") == "passed"
                label = "Preview nội bộ · Đã phối âm" if ready else "Preview nội bộ · Chưa hoàn thiện âm thanh"
                jobs.export_work(directory, state, project.active_shots(state),
                                 label, internal=True)(job_id, progress)
            except WorkshopError as exc:
                update("audioRender", "attention", error=str(exc))
            else:
                update("audioRender", "preview")

    if policy["post"]:
        _, state = project.load(pid)
        prior = (state.get("postAgentLast") or {}).get("export")
        current = post.identity(state)
        if (state.get("postAgentLast") or {}).get("qc") != "needs-review" and any(
                row["id"] == prior and row.get("postId") == current for row in state["exports"]):
            update("post", "reused", export=prior)
        else:
            try:
                configured()
                update("post", "running")
                settings = state.get("postAgent") or {}
                work = post_agent.work_for(directory, state,
                    "Biên tập từ mục tiêu, đối tượng, nhánh sản xuất, Storyline và định hướng hậu kỳ đã duyệt. "
                    "Chọn cách dựng theo bằng chứng từ media được phép và nhịp hiện tại. "
                    "Bảo toàn các đoạn lời đã đồng bộ, tiếng gốc, lớp nhạc và ý đồ của từng beat.",
                    settings.get("model") or post_agent.DEFAULT_MODEL, settings.get("thinking") or "MEDIUM",
                    policy["visual"], False, fallback=False, request_limit=4)
                summary = work(job_id, progress)
            except WorkshopError as exc:
                update("post", "attention", error=str(exc))
            else:
                _, rendered = project.load(pid)
                qc = (rendered.get("postAgentLast") or {}).get("qc")
                update("post", "attention" if qc == "needs-review" else "preview",
                       summary=summary, qc=qc,
                       **({"error":"Preview hậu kỳ còn vấn đề quan trọng. Xem nhận xét QC trong Hậu kỳ."}
                          if qc == "needs-review" else {}))
    _, latest = project.load(pid)
    finish = latest.get("automatedFinish", {})
    if policy["audio"] and any(finish.get(stage, {}).get("status") == "attention" for stage in ("audioQc","audioRender")) or (
            policy["post"] and finish.get("post", {}).get("status") == "attention"):
        pending = [finish.get(stage, {}).get("error") for stage in ("voice","music","audioQc","audioRender","post")]
        raise WorkshopError("Đã giữ preview nội bộ. " + " ".join(dict.fromkeys(msg for msg in pending if msg)),422)
    return "Đã xử lý các bước được cấp quyền · Xem bản dựng nội bộ"
