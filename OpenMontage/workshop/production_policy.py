"""Order constraints shared by planning, approval, and generation."""
import re
import unicodedata

from workshop.project import FPS, WorkshopError, active_shots, audio_mix, selected_take, timeline


def normalize(value):
    return "".join(c for c in unicodedata.normalize("NFD", str(value or "").casefold())
                   if not unicodedata.combining(c)).replace("đ", "d")


PEOPLE = (
    re.compile(r"\b(?:cô gái|phụ nữ|người mẫu|cổ tay|bàn tay|ngón tay|gương mặt|đôi mắt|nụ cười|"
               r"bóng hình|bóng dáng|bóng lưng|bóng người|quý cô|bộ phận cơ thể)\b"),
    re.compile(r"\b(?:woman|women|man|men|girl|boy|person|people|model posing|wrist|fingers?|hands?|"
               r"(?:human|female|male) silhouettes?|human figures?|body parts?)\b"),
)
CLAIMS = (
    ("Chứng nhận, bảo hành hoặc xác thực thiếu căn cứ", (
        re.compile(r"\b(?:tem kiểm định|tem chứng nhận|nhãn phụ|kiểm định quốc tế|chính hãng|"
                   r"chứng nhận|bảo hành|nguyên seal|tem chống giả|nhập khẩu chính ngạch)\b"),
        re.compile(r"\b(?:factory.sealed|unopened seal|certifi\w*|quality stamp|authenticity seal|"
                   r"warrant\w*|authenticity|100\s*%)"),
    ), ("description", "mustShow", "keepWording", "proofDetail")),
    ("Thành phần hoặc xuất xứ thiếu căn cứ", (
        re.compile(r"\b(?:thành phần|nguyên liệu|xuất xứ|nguồn gốc|sản xuất tại|nhập khẩu từ|"
                   r"đẳng cấp pháp|hương liệu từ|tinh chất từ|chiết xuất từ|hòa quyện của)\b"),
        re.compile(r"\b(?:made in|ingredients?|originating|extracted from|country of origin|imported from)\b"),
    ), ("description", "mustShow", "keepWording", "proofDetail")),
    ("Thời lượng hiệu quả thiếu căn cứ", (
        re.compile(r"\b(?:cấp ẩm|dưỡng ẩm|giữ ẩm|hiệu quả|bền màu).{0,85}\b(?:suốt cả ngày|cả ngày dài|24\s*(?:giờ|h))\b"),
        re.compile(r"\b(?:moisturi[sz]\w*|hydrati\w*|lasts?).{0,55}\b(?:all day|24.hours?)\b"),
    ), ("description", "mustShow", "keepWording", "proofDetail")),
    ("Ưu đãi hoặc nơi mua thiếu căn cứ", (
        re.compile(r"\b(?:ưu đãi|khuyến mãi|khuyến mại|giảm giá|mua\b.{0,24}\btại|địa điểm mua)\b"),
        re.compile(r"\b(?:discount|shop at|buy at)\b"),
    ), ("description", "mustShow", "keepWording", "proofDetail", "callToAction")),
)
_CLAUSE = re.compile(
    r"[;!?\n]|\.(?=\s|$)|\b(?:nhưng|tuy nhiên|thế nhưng|song lại|but|however|yet|whereas)\b|"
    r",\s*(?=(?:sau đó|đồng thời|rồi|then|followed by)\b)"
)
_NEGATIVE = re.compile(
    r"\b(?:không(?!(?:\s+)(?:chỉ|những|gian)\b)|tránh|cấm|loại bỏ|"
    r"no(?!\.|\s+\d|\s+(?:less|more|only)\b)|without|never|avoid|exclude|do not|don't)\b"
)
# An explicit new action can end a negative list even within a comma-delimited sentence.
_NEW_ACTION = re.compile(
    r"(?:,|\b(?:và|rồi|and|then)\b)\s*(?:hãy\s+)?"
    r"(?:dùng|hiển thị|thêm|quay|đặt|cho thấy|use|show|add|include|display|feature)\b"
)


def asserted_clauses(patterns, value):
    text = unicodedata.normalize("NFC", str(value or "")).casefold()
    for clause in _CLAUSE.split(text):
        for pattern in patterns:
            for match in pattern.finditer(clause):
                prefix = clause[:match.start()]
                if not _NEGATIVE.search(_NEW_ACTION.split(prefix)[-1]):
                    yield clause.strip(" ,.")
                    break
            else:
                continue
            break


def positive_match(patterns, value):
    return next(asserted_clauses(patterns, value), None) is not None


def unsupported_claim(state, patterns, sources, value):
    profile = state.get("brand") or {}
    evidence = [normalize(profile.get(key)) for key in sources]
    for assertion in asserted_clauses(patterns, value):
        assertion = re.sub(r"^chữ trên màn hình\s*·\s*góc\s*\d+\s*:\s*", "", assertion)
        if assertion and not any(normalize(assertion) in source for source in evidence):
            return True
    return False


def has_unsupported_claim(state, value):
    return any(unsupported_claim(state, patterns, sources, value)
               for _, patterns, sources in CLAIMS)


def order_rules(state):
    profile = state.get("brand") or {}
    return ("chi co san pham" in normalize(profile.get("style")), profile.get("proofDetail") or "")


def voice_over(state):
    return bool(state.get("intake") and (state.get("contentPlan") or {}).get("voiceMode") == "voiceover")


def silent_footage(state):
    return voice_over(state) or (state.get("contentPlan") or {}).get("voiceMode") == "none"


def violations(state, shots, posting=""):
    product_only, _ = order_rules(state)
    issues = []

    for shot in shots:
        if shot.get("omitted"):
            continue
        label = shot.get("id") or shot.get("title") or "Góc quay"
        picture = "\n".join(str(shot.get(k) or "") for k in ("title", "picture", "opening", "action", "camera", "continuity"))
        if product_only and positive_match(PEOPLE, picture):
            issues.append(f"{label}: hồ sơ yêu cầu chỉ có sản phẩm, nhưng mô tả có người hoặc bộ phận cơ thể.")
        if any(has_unsupported_claim(state, shot.get(k)) for k in ("title", "picture", "opening", "action", "sound", "dialogue", "continuity")):
            issues.append(f"{label}: chi tiết bao bì hoặc claim chưa có căn cứ trong hồ sơ.")
    if has_unsupported_claim(state, posting):
        issues.append("Chữ ghép hoặc nội dung đăng chứa claim chưa có căn cứ trong hồ sơ.")
    return issues


def require_plan(state, *, storyboard=False):
    if not state.get("intake"):
        return
    plan = state.get("contentPlan") or {}
    if plan.get("status") != "approved" or not plan.get("branch"):
        raise WorkshopError("Order Web cần phương án Nội dung phim có nhánh Phase 2 và đã duyệt.", 409)
    if storyboard and state.get("storyboardContentVersion") != plan["version"]:
        raise WorkshopError("Storyboard chưa khớp phiên bản Nội dung phim đã duyệt. Hãy lập lại storyboard.", 409)


def require_valid(state, shots=None, posting=None):
    if not state.get("intake"):
        return
    problems = violations(state, active_shots(state) if shots is None else shots,
                          state.get("posting", "") if posting is None else posting)
    if problems:
        raise WorkshopError(" ".join(problems[:4]), 422)


def require_spoken_timing(state, shot):
    if silent_footage(state):
        return
    count = len(re.findall(r"[^\W_]+", shot.get("dialogue") or ""))
    if count and count / 3.5 + .35 > shot["seconds"]:
        raise WorkshopError(f"{shot['id']}: thoại trực tiếp quá dài cho {shot['seconds']} giây. Rút ngắn hoặc tăng thời lượng.", 422)


def audio_track_end(track, asset, seconds):
    source_end = track.get("outPoint")
    if track.get("loop") and source_end is None and not track.get("inPoint"):
        return seconds
    end = asset.get("seconds", 0) if source_end is None else source_end
    return min(seconds, track["at"] + max(0, end - track.get("inPoint", 0)))


def native_voice_windows(state, shots):
    mix = audio_mix(state)
    if not mix["sourceVolume"]:
        return {}
    confirmed = set(mix.get("nativeSpeech", []))
    result = {}
    for shot, entry in zip(shots, timeline(shots)["entries"]):
        take = selected_take(shot)
        if not take or not take.get("audio") or not shot.get("sourceVolume", 100):
            continue
        review = take.get("speechReview") or {}
        verified = review.get("status") == "match" and review.get("expected") == (shot.get("dialogue") or "").strip()
        if take["id"] not in confirmed and not verified:
            continue
        trim_start, trim_end = shot.get("trim") or (0, take["seconds"])
        if take["id"] not in confirmed and (review["start"] < trim_start or review["end"] > trim_end):
            continue
        start = entry["start"] / FPS
        cue = shot.get("nativeCue")
        if cue:
            start += cue["offset"]
            end = start + cue["end"] - cue["start"]
        elif verified and take["id"] not in confirmed:
            speed = (shot.get("finish") or {}).get("speed", 1)
            end = start + (review["end"] - trim_start) / speed
            start += (review["start"] - trim_start) / speed
        else:
            end = entry["end"] / FPS
        if end > max(0, start):
            result[shot["id"]] = (max(0, start), end)
    return result


def validate_audio_mix(state, mix):
    assets = {a["id"]: a for a in state.get("library", []) if a["kind"] == "audio"}
    tracks = mix["tracks"]
    if len({item["id"] for item in tracks}) != len(tracks):
        raise WorkshopError("Mã lớp âm thanh bị lặp.", 422)
    for track in tracks:
        asset = assets.get(track["asset"])
        if not asset:
            raise WorkshopError("Có lớp âm thanh chưa trỏ tới tệp trong dự án.", 422)
        start = track.get("inPoint", 0)
        end = track.get("outPoint")
        if start or end is not None:
            if end is None:
                end = asset.get("seconds", 0)
            if track.get("loop") or not 0 <= start < end <= asset.get("seconds", 0) + .001:
                raise WorkshopError("Điểm cắt tiếng phải nằm trong tệp. Tắt lặp để dùng điểm cắt.", 422)


def require_voice_track(state, shots=None, *, require_narration=True):
    shots = active_shots(state) if shots is None else shots
    mix = audio_mix(state)
    assets = {a["id"]: a for a in state.get("library", []) if a["kind"] == "audio"}
    native = native_voice_windows(state, shots)
    timing = timeline(shots)
    seconds = timing["frames"] / FPS
    speech = []
    music = False
    for track in mix["tracks"]:
        asset = assets.get(track["asset"])
        if not asset or not track.get("volume") or track["at"] >= seconds:
            continue
        if track["role"] == "music" and not str(track.get("license") or "").strip():
            raise WorkshopError(f"Xác nhận quyền khai thác thương mại của nhạc «{asset['name']}» trong mục Âm thanh, hoặc tắt lớp nhạc này.", 409)
        if track["role"] == "music" and audio_track_end(track, asset, seconds) > track["at"]:
            music = True
        if track["role"] in {"speech", "voice"}:
            start = track["at"]
            end = audio_track_end(track, asset, seconds)
            if end <= start:
                continue
            if any(min(end, b) - max(start, a) > 1/FPS for a, b in [*native.values(), *speech]):
                raise WorkshopError("Lời thoại riêng đang chồng Native Audio có thoại hoặc một lớp lời khác. Cắt, dời lớp hoặc giảm tiếng nguồn về 0 ở đoạn thay thế.", 409)
            speech.append((start, end))
    if require_narration and state.get("intake"):
        required = {cue["shot"] for cue in state.get("narrationCues", [])}
        if not silent_footage(state):
            required.update(shot["id"] for shot in shots if (shot.get("dialogue") or "").strip())
        missing = [entry["id"] for entry in timing["entries"] if entry["id"] in required
                   and entry["id"] not in native and not any(min(end, entry["end"]/FPS)
                   - max(start, entry["start"]/FPS) > 1/FPS for start, end in speech)]
        if missing:
            raise WorkshopError("Thiếu lời đã duyệt tại " + ", ".join(missing) +
                                ". Nếu take đã có lời phù hợp, xác nhận ở Phối âm. Nếu chưa có, thêm lời riêng. Bạn vẫn có thể tạo bản nháp.", 409)
        from workshop.brand import NO_MUSIC
        preference = (state.get("brand") or {}).get("music")
        if preference and preference != NO_MUSIC and not music:
            raise WorkshopError("Thiếu nhạc nền có quyền sử dụng theo yêu cầu Order. Bạn vẫn có thể tạo bản nháp nội bộ.", 409)
