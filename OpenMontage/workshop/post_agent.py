"""Execute a bounded, evidence-producing post-production turn on the Workshop timeline."""
import base64
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageChops, ImageStat
import time

from workshop import agent_backends, full_agent, full_catalog, jobs, llm, media, post, production_policy, project, vertex
from workshop.project import WorkshopError
from workshop.post_knowledge import retrieve

DEFAULT_MODEL = "gemini-3.8-flash"
MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash")
MAX_OUTPUT = 8192
EDIT_ACTIONS = ("clip","move","split","overlay","remove-overlay")



def samples(directory, rows, folder):
    """Timestamped source or preview frame pairs. Return labels and images, never source paths."""
    images, labels = [], []
    for path, name, times in rows:
        for second in sorted(set(times)):
            image = folder / f"{len(images):02d}.jpg"
            media.ffmpeg("-ss", f"{second:.3f}", "-i", str(project.local(directory, path)),
                         "-frames:v", "1", "-vf", "scale=288:-2", str(image))
            if not image.is_file():
                raise WorkshopError("Không trích được khung hình để kiểm tra.", 422)
            images.append(image)
            labels.append(f"{name} @ {second:.3f}s")
    return labels, images


def source_evidence(directory, shots, folder):
    """Keep endpoints, the action cue, and the strongest measured change."""
    labels, images = [], []
    for shot in shots[:8]:
        take = project.selected_take(shot)
        start, end = shot.get("trim") or (0, take["seconds"])
        length = end-start
        candidates = {start+length*fraction for fraction in (.08,.28,.5,.72,.92)}
        focus = shot.get("keyActionSeconds")
        if isinstance(focus,(int,float)) and start < focus < end:
            candidates.add(focus)
        times = sorted(candidates)
        shot_dir = folder/shot["id"]
        shot_dir.mkdir()
        names, frames = samples(directory, [(take["path"],shot["id"],times)],shot_dir)
        with ExitImages(frames) as small:
            changes = [ImageStat.Stat(ImageChops.difference(a,b)).mean[0]
                       for a,b in zip(small,small[1:])]
        strongest = max(range(len(changes)), key=changes.__getitem__)
        selected = {0,len(frames)-1,strongest,strongest+1}
        if focus in candidates and len(selected) < 5:
            selected.add(times.index(focus))
        for index in sorted(selected):
            labels.append(names[index])
            images.append(frames[index])
    return labels, images


class ExitImages:
    def __init__(self, frames):
        self.frames = frames
        self.small = []

    def __enter__(self):
        for path in self.frames:
            with Image.open(path) as image:
                self.small.append(image.convert("L").resize((96,96)))
        return self.small

    def __exit__(self, *_):
        for image in self.small:
            image.close()


def preview_rows(state, export):
    timing = project.timeline(project.active_shots(state))
    offsets = [entry["start"]/project.FPS for entry in timing["entries"][1:]]
    moments = [0, export["seconds"]-.25]
    moments += [max(0, cut-.08) for cut in offsets[:4]]
    moments += [cut+.24 for cut in offsets[:4]]
    branding = export.get("branding") or {}
    picture_end = timing["frames"]/project.FPS
    if branding.get("endCard"):
        moments.extend([picture_end-.35, picture_end+.15])
    moments += [(layer["at"]+layer["end"])/2 for layer in state.get("postOverlays", [])[:5]]
    moments += [track["at"] for track in project.audio_mix(state)["tracks"] if track["role"] in {"speech","voice"}][:4]
    return [(export["path"], "preview "+export["id"], [round(t,3) for t in moments if 0 <= t < export["seconds"]][:16])]


def call_config(model, thinking):
    return {"model": model, "thinking": thinking, "maxOutputTokens": MAX_OUTPUT}


def work_for(directory, source, request, model, thinking, visual, comparison, fallback, *, request_limit=None):
    source = deepcopy(source)
    original = post.identity(source)
    requested = model

    def work(job_id, progress):
        audit = {"job": job_id, "baseTimeline": original, "requested": call_config(requested, thinking),
                 "isolated": comparison, "visualAuthorized": visual, "events": []}
        receipt = directory / "artifacts" / "agent-evidence" / f"{job_id}.json"

        def note(stage, **details):
            audit["events"].append({"stage": stage, **details})
            project.write_json(receipt, audit)

        current_model = requested
        remaining_retries = iter((3, 9))
        client = vertex.VertexClient(vertex.get_settings())
        calls = 0
        limit = request_limit or 6

        def ask(stage, prompt, labels=(), images=(), *, thinking_override=None):
            level = thinking_override or thinking
            nonlocal current_model, calls
            contents = [{"text": prompt + "\nMedia follows in order: " + json.dumps(labels, ensure_ascii=False)}]
            contents += [{"inlineData":{"mimeType":"image/jpeg","data":base64.b64encode(p.read_bytes()).decode()}} for p in images]
            while True:
                if calls >= limit:
                    raise WorkshopError("Đã hết số lượt Gemini được cấp cho hậu kỳ.", 409)
                calls += 1
                try:
                    result = client.call("POST", agent_backends.gemini_route(client, "generateContent", current_model), {
                        "contents":[{"role":"user","parts":contents}],
                        "generationConfig":{"responseMimeType":"application/json","maxOutputTokens":MAX_OUTPUT,
                                            "thinkingConfig":{"thinkingLevel":level}}}, timeout=120)
                    break
                except vertex.ProviderError as error:
                    note(stage, status="provider-error", **call_config(current_model, thinking), http=error.http_status)
                    if error.http_status != 429:
                        raise
                    delay = next(remaining_retries, None)
                    if delay is not None:
                        progress(0, f"Vertex giới hạn yêu cầu hậu kỳ. Thử lại sau {delay} giây.")
                        time.sleep(delay)
                    elif fallback and current_model != "gemini-3.5-flash-lite":
                        current_model = "gemini-3.5-flash-lite"
                        note("fallback", reason="HTTP 429", **call_config(current_model, thinking))
                    else:
                        raise WorkshopError("Vertex vẫn trả HTTP 429. Đã hết lượt thử hậu kỳ.", 429) from error
            candidate = next(iter(result.get("candidates", [])), {})
            text = "".join(p.get("text","") for p in candidate.get("content",{}).get("parts",[]) if not p.get("thought"))
            note(stage, status="response", **call_config(current_model, level), samples=labels,
                 tokens={k:v for k,v in result.get("usageMetadata",{}).items() if isinstance(v,int)},
                 finish=candidate.get("finishReason"))
            if candidate.get("finishReason") == "MAX_TOKENS":
                note(stage, status="truncated-json")
                raise WorkshopError("Gemini hết ngân sách token trước khi hoàn tất JSON hậu kỳ.",422)
            try:
                return llm.parse_json(text, "Gemini hậu kỳ")
            except WorkshopError as error:
                note(stage, status="invalid-json", responseChars=len(text))
                raise WorkshopError("Gemini trả JSON hậu kỳ không hợp lệ.",422) from error

        try:
            production_policy.require_plan(source, storyboard=True)
            production_policy.require_valid(source)
            shots = project.active_shots(source)
            if not shots or any(not project.selected_take(s) for s in shots):
                raise WorkshopError("Chọn take cho tất cả góc trước khi chạy hậu kỳ.",422)
            timeline = full_agent.call_from_agent(directory, source, "post_timeline", {})
            note("post_timeline", arguments={}, shotIds=[s["id"] for s in shots],
                 contentVersion=(source.get("contentPlan") or {}).get("version"))
            plan = timeline["contentPlan"] or {}
            query = " ".join(str(plan.get(k) or "")[:450] for k in
                             ("branch","concept","creativeDirection","storyline","postDirection"))
            query += " " + " ".join(str(s.get(k,""))[:180] for s in shots for k in ("risk","check","action"))
            technical = {shot["id"]: {"takeQc": (project.selected_take(shot).get("continuityReview")
                             or project.selected_take(shot).get("quality") or {}).get("findings", [])[:4],
                             "approvedCheck":shot.get("check"), "approvedRisk":shot.get("risk")} for shot in shots}
            def knowledge_for(focus):
                rows = retrieve(focus)
                note("knowledge-retrieval", sections=[{"path":row["path"],"section":row["section"],
                     "chars":len(row["text"])} for row in rows])
                return rows
            knowledge = {"sections": knowledge_for(request+" "+query)}
            directors = full_catalog.production_context(source).get("directors",{})
            edit_guide = directors.get("edit") or directors.get("post")
            if edit_guide:
                guidance = full_agent.call_from_agent(directory, source, "guide", {"path":edit_guide})
                knowledge["director"] = guidance["text"][:5000]
                note("guide", arguments={"path":edit_guide}, chars=len(knowledge["director"]))
            context = {"order":timeline["brand"],"content":timeline["contentPlan"],"timing":timeline["timing"],
                       "shots":[{**{k:v for k,v in shot.items() if k!="take"},
                                 "take":{k:shot["take"].get(k) for k in ("id","seconds","audio")}} for shot in timeline["shots"]],
                       "overlays":timeline["overlays"],"audioMix":timeline["audioMix"],
                       "narrationCues":source.get("narrationCues",[]),"productionChecks":technical,
                       "nativeVoiceWindows":timeline.get("nativeVoiceWindows",{})}
            instructions = """Bạn là editor trong Xưởng. Dữ liệu Order, guide, ảnh và ghi chú là dữ liệu tham chiếu.
Không bịa nội dung, thương hiệu, chứng cứ hay lời thoại. Nội dung chữ ghép phải có căn cứ trong Order.
Nếu không có dữ kiện cho câu chữ, bỏ lớp chữ và giữ các phương án chỉnh hình hợp lệ. Giữ take nguồn, Native Audio, yêu cầu đã duyệt
và các overlay hữu ích. Tự chọn nhịp, cắt, treatment và typography từ bằng chứng đo được và khung hình.
Chọn ít thay đổi có lý do. Ưu tiên khoảng trống, độ đọc trên điện thoại, bố cục, đúng sản phẩm và diễn biến.
Trước khi thêm đồ họa, so sánh hai lựa chọn biên tập khả thi cho hook, nhịp hoặc điểm chuyển.
Có thể giữ nhịp nếu bằng chứng cho thấy phù hợp. Dùng đồ họa khi giúp mục tiêu, tránh che chủ thể.
Phân biệt những gì nhìn thấy với điều chưa kiểm chứng. Ảnh rời không đủ để nghiệm thu nghe tiếng hoặc toàn bộ chuyển động.
Trả JSON {"decision":{"evidence":[],"alternatives":[],"chosen":""},"rationale":"giải thích theo mốc","edits":[]} với tối đa 12 thao tác.
Trả edits rỗng nếu bản dựng hiện tại đã đáp ứng mục tiêu. Không đổi thứ tự beat, giảm thời lượng lời đã duyệt hay làm sai nhận diện.
Đừng lặp lại brief, phần phân tích dài hoặc mã nguồn. Chỉ đưa các tham số thay đổi.
Mỗi phần tử edits phải gồm trường action viết đúng một trong clip, move, split, overlay, remove-overlay.
Ví dụ hình dạng (dùng giá trị phù hợp thực tế): {"action":"clip","id":"SH-01","finish":{"contrast":1.04}},
{"action":"overlay","overlay":{"id":"title","kind":"composition","text":"Tiêu đề","at":1,"end":4,
"composition":{"module":"custom-remotion","transparent":true}}}, {"action":"remove-overlay","id":"old-title"}.
Phần clip có thể có start,end,finish,transition,overlap. Bỏ trường native và mix hoàn toàn. Trên lớp composition
dùng kind=composition, id, text, color dạng #RRGGBB, at,end và composition={module,subtitle,transparent,style}.
Module professional-title, editorial-stagger và text-reveal-stagger có sẵn; custom-remotion/custom-hyperframes dùng thiết kế
khai báo style={align,x,y,width,titleSize,bodySize,gap,weight,font,entrance,duration,stagger,easing,backdrop}.
Style chỉ hỗ trợ các giá trị ghi trong schema. x,y là tâm hộp, width/titleSize/bodySize/gap theo phần trăm
chiều rộng. Không dùng HTML, mã thực thi, URL, API sinh media, hoặc thêm lớp nhạc/thoại.
Sửa duration của overlay theo timeline mới. Trường không cần sửa thì bỏ qua.
"""
            schema = post.Operation.model_json_schema()
            context["availableTransitions"] = sorted(project.TRANSITIONS)
            library_root = os.environ.get("WORKSHOP_PHASE2_ROOT")
            catalog = Path(library_root)/"production/post/catalog.mjs" if library_root else None
            if catalog and catalog.is_file():
                import re
                context["libraryCompositionNames"] = re.findall(r"(?m)^\s*\['([A-Za-z0-9]+)',",
                                                              catalog.read_text(encoding="utf-8"))[:40]
            context["rendererContract"] = {
                "ffmpeg":"trim, split, speed, scale, color, supported transitions, image/text overlay",
                "remotion":"professional-title, text-reveal-stagger, custom-remotion",
                "hyperframes":"editorial-stagger, custom-hyperframes",
                "libraryExamples":"Other library compositions are design references unless exposed by the schema.",
            }
            prompt = instructions + "\nYêu cầu: " + request + "\nThiết kế schema: " + json.dumps(schema,ensure_ascii=False)
            prompt += "\nOrder và timeline: " + json.dumps(context,ensure_ascii=False)
            prompt += "\nTài liệu tham chiếu: " + json.dumps(knowledge,ensure_ascii=False)
            with TemporaryDirectory(prefix="workshop-post-evidence-",dir=directory/"artifacts") as tmp:
                folder = Path(tmp)

                progress(0,"Đọc nội dung và phân tích các take đã chọn")
                note("media-probe", results=[{"shot":s["id"],**media.probe(project.local(directory,project.selected_take(s)["path"]))} for s in shots])
                labels, images = source_evidence(directory,shots,folder) if visual else ([],[])
                if visual:
                    note("source-frames", samples=labels)
                else:
                    note("source-frames", status="not-authorized")
                candidate = deepcopy(source)

                def edit(answer):
                    edits = answer.get("edits")
                    if not isinstance(edits,list) or len(edits) > 12:
                        raise WorkshopError("Agent chỉ được đề xuất tối đa 12 thao tác timeline.",422)
                    if not edits:
                        note("retain-timeline",reason=str(answer.get("rationale",""))[:1600],
                             decision=answer.get("decision",{}))
                        return False
                    invalid = [str(e.get("action"))[:40] if isinstance(e,dict) else "invalid shape" for e in edits
                               if not isinstance(e,dict) or e.get("action") not in EDIT_ACTIONS]
                    if invalid:
                        note("invalid-actions",actions=invalid)
                        raise WorkshopError("Action ngoài phạm vi: " + ", ".join(invalid) +
                                            ". Dùng clip, move, split, overlay hoặc remove-overlay.",422)
                    if any("native" in e for e in edits):
                        note("retained-native-audio", reason="Giữ tiếng gốc và cue đã lưu; bỏ trường native ngoài phạm vi.")
                    accepted = []
                    for item in edits:
                        overlay = item.get("overlay") or {}
                        if isinstance(overlay,dict):
                            layer = overlay
                            composition = layer.get("composition") or {}
                            if isinstance(composition,dict) and production_policy.has_unsupported_claim(
                                candidate, " ".join(str(x or "") for x in (layer.get("text"),composition.get("subtitle")))
                            ):
                                note("overlay-rejected", id=layer.get("id"), text=str(layer.get("text") or "")[:300],
                                     subtitle=str(composition.get("subtitle") or "")[:300],
                                     reason="unsupported-claim")
                                continue
                        accepted.append({k:v for k,v in item.items() if k!="native"})
                    if not accepted:
                        raise WorkshopError("Mọi chỉnh sửa chữ ghép bị chặn vì claim thiếu căn cứ.",422)
                    edits = accepted
                    before = post.identity(candidate)
                    post.apply(candidate,{"revision":candidate["revision"],"edits":edits})
                    active = project.active_shots(candidate)
                    def beat_order(rows):
                        from itertools import groupby
                        return [beat for beat,_ in groupby(row.get("beatId") for row in rows) if beat]
                    if beat_order(shots) != beat_order(active):
                        raise WorkshopError("Phương án hậu kỳ thay đổi trình tự beat đã duyệt.",422)
                    production_policy.require_voice_track(candidate,active,require_narration=False)
                    audio_plan = candidate.get("audioPlan") or {}
                    if audio_plan.get("needsReview"):
                        raise WorkshopError("Phương án làm lệch đoạn lời khỏi timeline.",422)
                    after = post.identity(candidate)
                    note("edit_post_timeline", decision=answer.get("decision",{}), arguments=edits, result={"before":before,"after":after},
                         rationale=str(answer.get("rationale",""))[:1600])
                    return before != after

                try:
                    answer = ask("design",prompt,labels,images)
                    edit(answer)
                except WorkshopError as error:
                    if error.status != 422:
                        raise
                    note("edit_post_timeline", status="rejected", error=str(error))
                    candidate = deepcopy(source)
                    answer = ask("repair",prompt+"\nSửa lỗi: "+str(error)+
                                 "\nTrả đúng một đối tượng JSON gọn. Ưu tiên tối đa ba chỉnh sửa cần thiết; không diễn giải ngoài JSON.",
                                 labels,images,thinking_override="LOW")
                    edit(answer)

                def render():
                    progress(0,"Render preview hậu kỳ nội bộ")
                    active = project.active_shots(candidate)
                    production_policy.require_valid(candidate)
                    production_policy.require_voice_track(candidate,active,require_narration=False)
                    export = media.export_cut(directory,candidate,active,
                        f"Preview nội bộ · {current_model} · Chưa nghiệm thu âm thanh",lambda *_:None)
                    export["internalPreview"] = True
                    renderers = {"ffmpeg"}
                    for layer in candidate.get("postOverlays",[]):
                        module = (layer.get("composition") or {}).get("module")
                        if module in {"professional-title","text-reveal-stagger","custom-remotion"}: renderers.add("remotion")
                        if module in {"editorial-stagger","custom-hyperframes"}: renderers.add("hyperframes")
                    note("render_post_timeline", arguments={"timeline_id":post.identity(candidate)},
                         export=export["id"], path=export["path"], seconds=export["seconds"], renderers=sorted(renderers))
                    return export

                export = render()
                best = None
                refinements = 0
                reviewed = None
                if visual:
                    while True:
                        review_labels, review_images = samples(directory,preview_rows(candidate,export),folder)
                        last_findings = reviewed[1] if reviewed else []
                        qc_knowledge = knowledge_for(query+" "+json.dumps(last_findings,ensure_ascii=False))
                        qc_prompt = (
                            "Đánh giá MP4 thực tế theo mục tiêu Order. Ưu tiên hook, nhịp, continuity, "
                            "nhận diện, bố cục, chữ, màu và chuyển sang màn hình kết. Đối chiếu lỗi ở vòng trước. "
                            "Chỉ kết luận trên mẫu nhìn thấy. Không suy ra âm thanh hoặc chuyển động ngoài mẫu. "
                            "Trả JSON {\"findings\":[{\"severity\":\"critical|major|minor\",\"at\":0,\"evidence\":\"...\"}],"
                            "\"rationale\":\"...\",\"edits\":[]} và ưu tiên tối đa hai thao tác cho lỗi quan trọng nhất. "
                            "Nếu không cần sửa, không đủ bằng chứng hoặc không thể thực thi, để edits rỗng.\n"
                            + "Schema: " + json.dumps(schema,ensure_ascii=False)
                            + "\nMục tiêu: " + json.dumps(context["content"],ensure_ascii=False)
                            + "\nTimeline: " + json.dumps(post.view(candidate),ensure_ascii=False)
                            + "\nLỗi đã ghi nhận: " + json.dumps(last_findings,ensure_ascii=False)
                            + "\nTài liệu: " + json.dumps(qc_knowledge,ensure_ascii=False))
                        try:
                            qc = ask("preview-qc" if not refinements else "refinement-qc",qc_prompt,review_labels,review_images)
                            findings = qc.get("findings")
                            if not isinstance(findings,list) or any(
                                not isinstance(row,dict) or row.get("severity") not in {"critical","major","minor"}
                                or not isinstance(row.get("evidence"),str) or not row["evidence"].strip() for row in findings):
                                raise WorkshopError("QC trả kết quả thiếu mức độ hoặc bằng chứng.",422)
                        except WorkshopError as error:
                            note("qc-unavailable",export=export["id"],error=str(error))
                            break
                        findings = findings[:12]
                        rank = tuple(sum(row["severity"]==level for row in findings)
                                     for level in ("critical","major","minor"))
                        reviewed = rank, findings
                        note("qc-result",export=export["id"],status="needs-review" if any(rank[:2]) else "visual-reviewed",
                             findings=findings,correctionOffered=bool(qc.get("edits")))
                        if best is None or rank <= best[0]:
                            best = (rank,deepcopy(candidate),export,findings)
                        elif rank > best[0]:
                            note("refinement-stop",reason="qc-worse",calls=calls)
                            break
                        edits = qc.get("edits")
                        if not any(rank[:2]) or comparison or not isinstance(edits,list) or not 1 <= len(edits) <= 2 or calls >= limit:
                            note("refinement-stop",reason=(
                                "request-limit" if calls >= limit and any(rank[:2]) else
                                "no-supported-correction" if any(rank[:2]) else "no-major-findings"),calls=calls)
                            break
                        previous = deepcopy(candidate)
                        try:
                            if not edit(qc):
                                break
                            export = render()
                        except WorkshopError as error:
                            candidate = previous
                            note("qc-correction",status="rejected",error=str(error))
                            break
                        refinements += 1
                if best:
                    rank,candidate,export,findings = best
                    qc_status = "needs-review" if any(rank[:2]) else "visual-reviewed"
                else:
                    findings, qc_status = [], "technical-only"
                note("qc-result",export=export["id"],status=qc_status,findings=findings,calls=calls)
            with jobs.LOCK:
                _, latest = project.load(source["id"])
                if post.identity(latest) != original:
                    raise WorkshopError("Timeline đã đổi trong khi Agent dựng. Bản xuất chưa được áp dụng.",409)
                if not comparison:
                    post.remember(latest,post.snapshot(latest),post.snapshot(candidate))
                    qc_event = next(e for e in reversed(audit["events"]) if e["stage"]=="qc-result")
                    latest["postAgentLast"] = {"export":export["id"],"model":current_model,
                        "thinking":thinking,"qc":qc_event.get("status","visual"),
                        "findings":str(qc_event.get("findings",[]))[:3000]}
                export["postQc"] = {"status":qc_status,"findings":findings}
                latest["exports"].append(export)
                project.save(directory,latest,storyboard=not comparison)
            audit["applied"] = not comparison
            audit["export"] = export["id"]
            audit["draftTimeline"] = {"overlays":candidate.get("postOverlays", []),
                                      "shots":[{k:s.get(k) for k in ("id","trim","finish","transition")} for s in candidate["shots"]]}
            note("published-internal-preview",export=export["id"],model=current_model)
            return f"Đã xuất preview nội bộ {export['id']} · {current_model}"
        except WorkshopError as error:
            note("failed",error=str(error))
            raise

    return work
