"""Place approved narration cues from a verified provider recording."""
from copy import deepcopy
from difflib import SequenceMatcher
import re

from workshop import full_tools, media, production_policy, project
from workshop.audio_review import speech_model
from workshop.project import WorkshopError


def words(text):
    return re.findall(r"\w+", production_policy.normalize(text))


def align(path, lines):
    segments, _ = speech_model().transcribe(str(path), language="vi", word_timestamps=True,
                                            beam_size=5, vad_filter=True)
    spoken = [(word, float(time.start), float(time.end))
              for segment in segments for time in segment.words or [] for word in words(time.word)]
    expected = [item for line in lines for item in words(line)]
    matches = SequenceMatcher(None, expected, [x[0] for x in spoken], autojunk=False)
    anchors = {block.a+i: block.b+i for block in matches.get_matching_blocks() for i in range(block.size)}
    positions = []
    offset = 0
    for line in lines:
        count = len(words(line))
        matched = [(i,anchors[i]) for i in range(offset, offset+count) if i in anchors]
        if len(matched) < max(1, count * .5):
            raise WorkshopError("Không xác minh đủ lời trong bản thu. Kiểm tra bản nhận dạng trước khi ghép.", 422)
        first,last = matched[0],matched[-1]
        positions.append((first[1],last[1],first[0]-offset,offset+count-1-last[0],round(len(matched)/count,2)))
        offset += count

    starts = [row[0] for row in positions]
    ends = [row[1] for row in positions]
    while starts[0] > 0 and spoken[starts[0]][1]-spoken[starts[0]-1][2] < .35:
        starts[0] -= 1
    while ends[-1]+1 < len(spoken) and spoken[ends[-1]+1][1]-spoken[ends[-1]][2] < .35:
        ends[-1] += 1
    for i, (previous, following) in enumerate(zip(positions,positions[1:])):
        left,right = previous[1],following[0]
        if right-left <= 1:
            continue
        trailing, leading = previous[3], following[2]
        # Give unmatched spoken words one owner. Prefer the inferred word boundary,
        # breaking ties at a pause rather than assigning a word to both cues.
        split = min(range(left,right),key=lambda j: (
            abs(j-left-trailing)+abs(right-j-1-leading),
            spoken[j][2]-spoken[j+1][1],
        ))
        ends[i],starts[i+1] = split,split+1

    intervals = [[max(0,spoken[a][1]-.04), spoken[b][2]+.07] for a,b in zip(starts,ends)]
    for i, (end,start) in enumerate(zip(ends,starts[1:])):
        last_word, next_word = spoken[end][2], spoken[start][1]
        if last_word > next_word+.04:
            raise WorkshopError("Mốc từ giữa hai đoạn lời bị chồng, cần kiểm tra bản thu.",422)
        if intervals[i][1] > intervals[i+1][0]:
            boundary = (last_word+next_word)/2
            intervals[i][1] = intervals[i+1][0] = boundary
    return [(round(a,3),round(b,3),row[4]) for (a,b),row in zip(intervals,positions)]


def resync(state, before):
    plan = state.get("audioPlan") or {}
    cues = (plan.get("narration") or {}).get("cues", [])
    if not cues:
        return
    before_entries = {e["id"]: e for e in project.timeline([s for s in before["shots"] if not s["omitted"]])["entries"]}
    timing = project.timeline(project.active_shots(state))
    entries = {e["id"]: e for e in timing["entries"]}
    tracks = {t["id"]: t for t in project.audio_mix(state)["tracks"]}
    warnings = []
    for cue in cues:
        track = tracks.get(cue["track"])
        old, new = before_entries.get(cue["shot"]), entries.get(cue["shot"])
        if not track or not old:
            continue
        if not new:
            warnings.append(cue["shot"])
            continue
        if new["start"] != old["start"]:
            track["at"] = round(max(0, track["at"] + (new["start"]-old["start"])/project.FPS),3)
        cue["at"] = track["at"]
        if track["at"] + track["outPoint"] - track["inPoint"] > timing["frames"]/project.FPS:
            warnings.append(cue["shot"])
    plan["needsReview"] = warnings


def segment(state, track_id):
    shot_list = project.active_shots(state)
    production_policy.require_plan(state, storyboard=True)
    track = next((t for t in project.audio_mix(state)["tracks"] if t["id"] == track_id and t["role"] == "speech"), None)
    plan = state.get("audioPlan") or {}
    narration = plan.get("narration") or {}
    cue = next((c for c in narration.get("cues", []) if c["track"] == track_id), None)
    shot = next((s for s in shot_list if cue and s["id"] == cue["shot"]), None)
    if not track or not cue or not shot or cue["text"] != (shot.get("dialogue") or "").strip():
        raise WorkshopError("Đoạn lời không còn khớp cảnh hoặc câu đã duyệt.", 409)
    return narration, cue, track


def prepare_segment(directory, state, track_id):
    plan, cue, _ = segment(state, track_id)
    original = full_tools.receipt(directory, plan["receipt"])
    params = {key: original["inputs"][key] for key in ("style", "voice_id", "model_id") if key in original["inputs"]}
    for receipt in full_tools.history(directory):
        inputs = receipt["inputs"]
        if receipt["name"] == "gemini_tts" and receipt["status"] == "prepared" and (
            inputs.get("output_path", "").startswith(f"artifacts/voice-segment-{track_id}-")
            and inputs.get("text") == cue["text"]
        ):
            return receipt
    return full_tools.prepare(directory, "gemini_tts", {**params,"text":cue["text"],
        "output_path":f"artifacts/voice-segment-{track_id}-{project.make_id()}.wav"})


def replace_segment(directory, state, receipt):
    from shutil import copyfile
    from workshop import post

    relative = receipt["inputs"]["output_path"]
    identity = re.fullmatch(r"artifacts/voice-segment-([0-9a-f]+)-[0-9a-f]{12}\.wav", relative)
    if receipt["status"] != "done" or not identity or relative not in receipt.get("files", []):
        raise WorkshopError("Lượt tạo lại đoạn lời chưa có WAV hợp lệ.", 409)
    before = post.snapshot(state)
    current = {**state, **deepcopy(before), "library":list(state["library"])}
    _, cue, track = segment(current, identity[1])
    if receipt["inputs"].get("text") != cue["text"]:
        raise WorkshopError("Lời thu không còn khớp câu đã duyệt.", 409)
    source = project.local(directory, relative)
    duration = media.probe(source, expect_video=False)["seconds"]
    start, end, score = align(source, [cue["text"]])[0]
    end = min(duration,end)
    asset_id = project.make_id()
    path = f"assets/audio/{asset_id}.wav"
    current["library"].append({"id":asset_id,"kind":"audio","role":"voice","name":f"Lời dẫn · {cue['shot']}",
                               "seconds":duration,"path":path})
    track.update(asset=asset_id,inPoint=start,outPoint=end,loop=False)
    cue.update(sourceIn=start,sourceOut=end,wordMatch=score,segmentReceipt=receipt["id"])
    active = project.active_shots(current)
    if track["at"]+end-start > project.timeline(active)["frames"]/project.FPS:
        raise WorkshopError("Đoạn lời thay thế dài hơn phần phim còn lại.", 422)
    production_policy.validate_audio_mix(current,current["audioMix"])
    production_policy.require_voice_track(current,active,require_narration=False)
    copyfile(source, project.local(directory,path))
    state["library"] = current["library"]
    post.remember(state,before,post.snapshot(current))


def schedule_cues(expected, aligned, source_duration, total, native):
    """Use preceding silence for long lines, while retaining a link to each shot."""
    frames = project.FPS
    gap = .08
    lengths = [min(end,source_duration)-start for start,end,_ in aligned]
    if any(length <= 0 for length in lengths):
        raise WorkshopError("Không đo được thời lượng một đoạn lời.",422)
    starts = [entry["start"]/frames for _,entry,_ in expected]
    ends = [entry["end"]/frames for _,entry,_ in expected]
    placements = starts.copy()
    groups = []
    for i,(source_start,_,_) in enumerate(aligned):
        if i and abs(source_start-aligned[i-1][1]) <= .001:
            groups[-1].append(i)
        else:
            groups.append([i])
    limit = total
    for group in reversed(groups):
        source_start = aligned[group[0]][0]
        offsets = [aligned[i][0]-source_start for i in group]
        duration = offsets[-1]+lengths[group[-1]]
        earliest = max(0,*(max(starts[i]-2,starts[i]-lengths[i]+.06)-offset
                           for i,offset in zip(group,offsets)))
        latest = min(limit-duration,*(ends[i]-.06-offset for i,offset in zip(group,offsets)))
        desired = max(starts[i]-offset for i,offset in zip(group,offsets))
        at = max(earliest,min(latest,desired))
        for left,right in sorted(native.values(),reverse=True):
            if at < right and at+duration > left:
                at = left-gap-duration
        if not earliest-.001 <= at <= latest+.001:
            labels = ", ".join(expected[i][0]["id"] for i in group)
            raise WorkshopError(f"{labels}: không đủ chỗ để căn lời liền mạch. Điều chỉnh điểm đặt hoặc bản dựng.",422)
        for i,offset in zip(group,offsets):
            placements[i] = round(at+offset,3)
        limit = at-gap
    return placements


def place(directory, state, receipt):
    from shutil import copyfile

    from workshop import post

    before = post.snapshot(state)
    shot_list = project.active_shots(state)
    entries = project.timeline(shot_list)["entries"]
    native = production_policy.native_voice_windows(state, shot_list)
    expected = [(shot, entry, (shot.get("dialogue") or "").strip()) for shot, entry in zip(shot_list, entries)
                if shot["id"] not in native and (shot.get("dialogue") or "").strip()]
    lines = [line for _,_,line in expected]
    mix = deepcopy(project.audio_mix(state))
    if not lines or receipt["inputs"].get("text") != "\n".join(lines):
        raise WorkshopError("Lời trong biên nhận không còn khớp phương án thu lời trên timeline.", 409)
    if any(t["role"] in {"speech","voice"} and t.get("volume") for t in mix["tracks"]):
        raise WorkshopError("Timeline đã có lớp lời. Bản thu vẫn còn trong Lượt công cụ.", 409)
    relative = receipt["inputs"].get("output_path")
    if receipt["status"] != "done" or receipt["name"] != "gemini_tts" or relative not in receipt.get("files", []):
        raise WorkshopError("Chưa có tệp lời dẫn đã tạo.", 409)
    source = project.local(directory, relative)
    duration = media.probe(source, expect_video=False)["seconds"]
    aligned = align(source, lines)
    asset_id = project.make_id()
    path = f"assets/audio/{asset_id}.wav"
    cues = []
    placements = schedule_cues(expected,aligned,duration,entries[-1]["end"]/project.FPS,native)
    for i, ((shot, entry, line), (start, end, confidence), at) in enumerate(zip(expected,aligned,placements)):
        joins_previous = i > 0 and abs(start-aligned[i-1][1]) <= .001
        joins_next = i+1 < len(aligned) and abs(end-aligned[i+1][0]) <= .001
        end = min(end,duration)
        track_id = project.make_id()
        mix["tracks"].append({"id":track_id,"role":"speech","asset":asset_id,"at":at,"volume":100,
                              "fadeIn":0 if joins_previous else .015,"fadeOut":0 if joins_next else .04,
                              "loop":False,"inPoint":start,"outPoint":end,"license":""})
        cues.append({"shot":shot["id"],"beat":shot.get("beatId"),"track":track_id,"text":line,"at":at,
                     "sourceIn":start,"sourceOut":end,"wordMatch":confidence})
    asset = {"id":asset_id,"kind":"audio","role":"voice","name":"Lời dẫn Gemini TTS","seconds":duration,"path":path}
    state["library"].append(asset)
    production_policy.validate_audio_mix(state,mix)
    production_policy.require_voice_track({**state,"audioMix":mix},shot_list,require_narration=False)
    copyfile(source, project.local(directory,path))
    state["audioMix"] = mix
    state["audioPlan"] = {"status":"mixed","narration":{"receipt":receipt["id"],
        "model": receipt["inputs"].get("model_id","gemini-3.8-flash-tts"),"cues":cues}}
    post.remember(state, before, post.snapshot(state))
    return cues
