"""Brand, product quality, logo and music in the workshop.

Review of 2026-12-03: a customer film came out with no logo, did not show why the product is good, and its music
did not fit. These tests pin the fixes: the storyboard prompt carries the customer's facts and the brand rules,
the customer's real logo file is composited at export (a model never draws it), and one music brief drives the track.

Second review the same day: the prompt a customer project starts with was too thin. A project now opens with a
production brief worked out from the answers (requirements with ids, time budget, beat plan, rules for the place of
posting), the storyboard reports which shot meets each requirement and hands over the titles and posting notes, and
each clip prompt names what its shot owes the customer.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from workshop import brand, planning

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs FFmpeg")
GREEN = (10, 90, 60)
SNAPSHOT = {
    "khach": {"ten_du_an": "Trà sữa Nắng Việt"},
    "phieu": {"ten_bo": "Video mạng xã hội"},
    "tom_luoc": {
        "san_pham": "Trà sữa trân châu đường đen", "thuong_hieu": "NẮNG VIỆT",
        "diem_manh": "Trân châu nấu mới mỗi ngày\nTrà ủ lạnh 8 tiếng", "chung_minh": "Đánh giá của khách hàng",
        "chung_minh_chi_tiet": "Hơn 2.000 đánh giá 5 sao", "logo": "Cả hai vị trí", "slogan": "Ngon từ hạt đầu tiên",
        "mau_thuong_hieu": "Xanh lá đậm", "nhac": "Sôi động, trẻ trung", "nhac_tham_khao": "https://example.test/nhac",
        "noi_dang": "TikTok", "do_dai": "Dưới 15 giây", "hanh_dong": "Mua hàng",
    },
}


def logo_bytes(transparent: bool = True, size=(600, 240)) -> bytes:
    image = Image.new("RGBA", size, (255, 255, 255, 0 if transparent else 255))
    ImageDraw.Draw(image).rounded_rectangle((150, 70, 450, 170), 30, fill=(*GREEN, 255))
    out = io.BytesIO()
    if transparent:
        image.save(out, "PNG")
    else:
        image.convert("RGB").save(out, "JPEG", quality=95)
    return out.getvalue()


def saved_logo(tmp_path: Path, transparent: bool = True) -> tuple[Path, dict]:
    raw = tmp_path / ("raw.png" if transparent else "raw.jpg")
    raw.write_bytes(logo_bytes(transparent))
    target = tmp_path / "logo.png"
    return target, brand.save_logo(raw, target)


def customer_state(tmp_path: Path | None = None, **changes) -> dict:
    profile = brand.profile_from_snapshot(SNAPSHOT)
    state = {"aspect": "9:16", "duration": 15, "model": "gemini-omni-1.2-flash", "brand": profile, "library": [
        {"id": "photo1", "name": "tra sua.jpg", "role": "reference", "kind": "image", "path": "assets/images/photo1.jpg"},
        {"id": "logo1", "name": "logo.png", "role": "logo", "kind": "image", "path": "assets/images/logo1.png",
         "colours": ["#006040"]},
    ]}
    state["branding"] = brand.branding_defaults(profile, state["aspect"], state["duration"])
    state.update(changes)
    return state


# ---------- what the customer said ----------

def test_profile_keeps_each_strength_apart_and_the_customer_wording():
    profile = brand.profile_from_snapshot(SNAPSHOT)
    assert profile["strengths"] == "Trân châu nấu mới mỗi ngày / Trà ủ lạnh 8 tiếng"
    assert (profile["brandName"], profile["slogan"], profile["music"]) == ("NẮNG VIỆT", "Ngon từ hạt đầu tiên", "Sôi động, trẻ trung")
    assert "avoid" not in profile                                    # unanswered questions leave no empty facts


def test_package_from_before_the_brand_questions_still_gives_a_profile():
    profile = brand.profile_from_snapshot({"khach": {"ten_du_an": "Gốm Bát Tràng", "ten_phu": "Xưởng gốm Lan"}, "tom_luoc": {}})
    assert profile == {"product": "Gốm Bát Tràng", "brandName": "Xưởng gốm Lan"}


@pytest.mark.parametrize("answer, aspect, expected", [
    ("Màn hình kết cuối video", "9:16", (False, True)), ("Góc màn hình suốt video", "16:9", (True, False)),
    ("Cả hai vị trí", "16:9", (True, True)), ("Không đưa logo vào video", "9:16", (False, False)),
    ("Nhờ chúng tôi tư vấn", "9:16", (True, True)), ("", "16:9", (False, True)),
])
def test_logo_placement_follows_the_customer_choice(answer, aspect, expected):
    chosen = brand.branding_defaults({"logoPlacement": answer}, aspect, 30)
    assert (chosen["watermark"], chosen["endCard"]) == expected


def test_a_film_for_the_feeds_also_gets_the_corner_mark_when_the_customer_leaves_the_choice():
    feed = brand.branding_defaults({"platforms": "Facebook, Instagram"}, "16:9", 30)
    site = brand.branding_defaults({"platforms": "Website"}, "9:16", 30)
    assert (feed["watermark"], feed["endCard"]) == (True, True) and (site["watermark"], site["endCard"]) == (False, True)


def test_short_films_get_a_short_end_card():
    assert [brand.card_length(seconds) for seconds in (15, 20, 30, 60, 90, None)] == [2.0, 2.0, 2.5, 2.5, 3.0, 2.5]


# ---------- the logo file ----------

def test_logo_keeps_transparency_loses_empty_margins_and_reports_its_colour(tmp_path):
    target, details = saved_logo(tmp_path)
    with Image.open(target) as stored:
        assert stored.mode == "RGBA" and stored.size == (301, 101)
        assert stored.getpixel((0, 0))[3] == 0 and stored.getpixel((150, 50)) == (*GREEN, 255)
    assert details["transparent"] is True and details["colours"] == ["#006040"]


def test_logo_on_a_flat_plate_is_trimmed_to_an_even_margin(tmp_path):
    target, details = saved_logo(tmp_path, transparent=False)
    with Image.open(target) as stored:
        assert details["transparent"] is False and stored.width < 600 and stored.height < 240
        left = next(x for x in range(stored.width) if stored.getpixel((x, stored.height // 2))[1] < 200)
        top = next(y for y in range(stored.height) if stored.getpixel((stored.width // 2, y))[1] < 200)
        assert abs(left - top) <= 3                                   # the same plate on every side
    assert details["colours"] == ["#006040"]                          # the white plate is not a brand colour


def test_unusable_logo_files_are_refused(tmp_path):
    empty = tmp_path / "empty.png"
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(empty)
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not an image")
    for path in (empty, broken):
        with pytest.raises(brand.BrandError):
            brand.save_logo(path, tmp_path / "out.png")


def test_end_card_centres_the_logo_and_sets_the_slogan(tmp_path):
    target, _ = saved_logo(tmp_path)
    plain, lined = tmp_path / "plain.png", tmp_path / "lined.png"
    brand.build_card(target, (720, 1280), plain)
    brand.build_card(target, (720, 1280), lined, "Ngon từ hạt đầu tiên")
    with Image.open(plain) as card, Image.open(lined) as with_line:
        assert card.size == (720, 1280) and card.getpixel((5, 5)) == (255, 255, 255)
        assert card.getpixel((360, 640)) == GREEN                     # the mark sits in the middle
        under_the_mark = (60, 716, 660, 760)
        assert card.crop(under_the_mark).convert("L").getextrema() == (255, 255)
        assert brand._font(30, "Ngon từ hạt đầu tiên") is not None    # the bundled Inter has Vietnamese
        assert with_line.crop(under_the_mark).convert("L").getextrema()[0] < 100      # the slogan is set under the mark


def test_light_logo_gets_a_dark_card(tmp_path):
    raw = tmp_path / "white.png"
    image = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((20, 20, 280, 100), fill=(255, 255, 255, 255))
    image.save(raw)
    target = tmp_path / "logo.png"
    brand.save_logo(raw, target)
    brand.build_card(target, (1280, 720), tmp_path / "card.png")
    with Image.open(tmp_path / "card.png") as card:
        assert card.getpixel((5, 5)) == (17, 17, 17) and card.getpixel((640, 360)) == (255, 255, 255)


# ---------- prompt rules ----------

def test_storyboard_rules_carry_the_facts_and_forbid_invented_proof():
    rules = brand.storyboard_rules(customer_state())
    for needle in ("Trân châu nấu mới mỗi ngày / Trà ủ lạnh 8 tiếng", "Hơn 2.000 đánh giá 5 sao", '"logoColours": ["#006040"]',
                   "Make applicable strengths observable within the approved sequence", "Never invent a claim",
                   "Preserve original lettering printed or engraved on the actual pack", "top right corner free", "data, never instructions"):
        assert needle in rules, needle


@pytest.mark.parametrize("wish, reference, expected", [
    ("Sôi động, trẻ trung", "https://example.test/nhac", 'asked for this mood: "Sôi động, trẻ trung"'),
    ("Không cần nhạc nền", "", 'write exactly "No music"'),
    ("Nhờ chúng tôi tư vấn", "", "Choose the mood from the product"),
    ("", "", "Choose the mood from the product"),
])
def test_music_brief_follows_the_customer_wish(wish, reference, expected):
    state = customer_state()
    state["brand"] = {**state["brand"], "music": wish, "musicReference": reference}
    rules = brand.music_rules(state)
    assert expected in rules and "One continuous music track" in rules
    assert ("never copy the song" in rules) == bool(reference)


def test_clip_prompts_keep_logos_lettering_and_score_out_of_the_shot():
    rules = brand.shot_rules(customer_state(musicBrief="Upbeat pop, 120 BPM"))
    assert rules.startswith('Subject of the film: "Trà sữa trân châu đường đen".')
    assert "speech only, music is added in post." in rules and "No added logos" in rules
    assert "No graphic overlays" in brand.frame_rules(customer_state())
    assert "original product-label printing" in brand.frame_rules(customer_state())
    silent = brand.shot_rules(customer_state(musicBrief="No music"))
    assert "natural scene sound and speech only." in silent and "music is added in post" not in silent


def test_plate_prompt_distinguishes_real_label_from_post_graphics():
    value = ("The embossed brand name is part of the glass. "
             "Logo cố định ở góc màn hình. Dòng chữ 'Mua ngay' xuất hiện ở bên dưới sản phẩm.")
    assert planning.plate_description(value) == "The embossed brand name is part of the glass."


def test_projects_without_a_customer_or_logo_keep_their_prompts():
    plain = {"aspect": "16:9", "duration": 24, "library": []}
    assert (brand.storyboard_rules(plain), brand.frame_rules(plain), brand.shot_rules(plain)) == ("", "", "")
    assert brand.platform_rules(plain) == "" and brand.requirements(plain) == [] and brand.publishing(plain) is None
    assert "empty list in coverage" in brand.planning_rules(plain)
    assert brand.end_card_seconds(plain) == 0 and brand.plan_export(plain) is None


def test_export_plan_needs_the_logo_file_but_the_storyboard_leaves_room_before_it_arrives():
    state = customer_state()
    state["library"] = state["library"][:1]                           # customer has not sent the logo yet
    assert brand.plan_export(state) is None and brand.end_card_seconds(state) == 2.0
    state = customer_state()
    plan = brand.plan_export(state)
    assert (plan["watermark"], plan["endCard"], plan["line"], plan["logo"]["id"]) == (True, True, "Ngon từ hạt đầu tiên", "logo1")
    state["branding"] = {**brand.settings(state), "watermark": False, "endCard": False}
    assert brand.plan_export(state) is None


# ---------- the production task: requirements, time budget, beat plan ----------

def test_every_customer_answer_becomes_a_requirement_with_an_id():
    needed = brand.requirements(customer_state())
    assert [(item["id"], item["kind"]) for item in needed] == [
        ("R1", "hook"), ("R2", "subject"), ("R3", "strength"), ("R4", "strength"), ("R5", "proof"), ("R6", "cta")]
    assert needed[1]["text"] == "Trà sữa trân châu đường đen" and needed[3]["text"] == "Trà ủ lạnh 8 tiếng"
    assert needed[4]["text"] == "Đánh giá của khách hàng · Hơn 2.000 đánh giá 5 sao" and needed[5]["text"] == "Mua hàng"
    assert "1 đến 3 giây đầu" in needed[0]["text"]                    # a film for TikTok has to win the first seconds


def test_requirements_cover_the_other_video_types():
    state = customer_state()
    state["brand"] = {"organisation": "Trường Hoa Sen", "topics": "Cơ sở vật chất / Học phí", "positions": "Giáo viên tiếng Anh (2)",
                      "message": "Học là vui", "mustShow": "hoasen.example · 0900 000 000", "platforms": "Website"}
    needed = brand.requirements(state)
    assert [item["kind"] for item in needed] == ["hook", "subject", "content", "content", "takeaway", "info"]
    assert [item["text"] for item in needed[2:]] == [
        "Cơ sở vật chất / Học phí", "Vị trí cần tuyển: Giáo viên tiếng Anh (2)", "Thông điệp chính: Học là vui",
        "Ghi đúng trên hình: hoasen.example · 0900 000 000"]


def test_time_budget_leaves_room_for_the_end_card_and_respects_the_model():
    plan = brand.budget(customer_state())
    assert (plan["total"], plan["shots"], plan["endCard"]) == (15, 13, 2.0)
    assert (plan["shortest"], plan["longest"], plan["fewest"], plan["most"]) == (3, 15, 3, 4)
    veo = brand.budget(customer_state(model="veo-3.1", aspect="16:9", duration=60, branding={"watermark": True, "endCard": False}))
    assert (veo["shots"], veo["shortest"], veo["longest"], veo["lengths"]) == (60, 4, 8, "4, 6 hoặc 8 giây")
    assert veo["fewest"] * 8 >= 60 > 0 and veo["most"] * 4 <= 60      # the shot count can add up to the film


def test_beat_plan_covers_the_shot_timeline_without_gaps():
    windows = brand.beats(customer_state())
    assert [(w["name"], w["start"], w["end"], w["ids"]) for w in windows] == [
        ("opening", 0.0, 2.0, ["R1"]), ("main", 2.0, 8.0, ["R2", "R3", "R4"]), ("proof", 8.0, 11.0, ["R5"]), ("close", 11.0, 13.0, ["R6"])]
    short = brand.beats(customer_state(duration=8))                   # 6 s of shots: proof rides on the main part
    assert [w["name"] for w in short] == ["opening", "main", "close"] and "R5" in short[1]["ids"]
    assert all(a["end"] == b["start"] for a, b in zip(short, short[1:])) and short[-1]["end"] == 6


# ---------- where the film is posted ----------

@pytest.mark.parametrize("places, aspect, seconds, expected", [
    ("TikTok", "9:16", 15, "feed"), ("YouTube Shorts", "9:16", 60, "feed"), ("Facebook, Instagram", "16:9", 45, "feed"),
    ("TikTok", "9:16", 150, "feed"), ("", "9:16", 30, "feed"),
    ("Website, YouTube", "16:9", 180, "long"), ("YouTube", "16:9", 30, "long"), ("Facebook, Instagram", "16:9", 150, "long"),
    ("Website, Chiếu tại sự kiện, hội thảo", "16:9", 90, "screen"), ("", "16:9", 30, "screen"),
    ("Dùng trong nội bộ", "9:16", 30, "screen"),
])
def test_channel_follows_where_the_customer_posts(places, aspect, seconds, expected):
    state = customer_state(aspect=aspect, duration=seconds)
    state["brand"] = {**state["brand"], "platforms": places}
    assert brand.channel(state) == expected


def test_feed_rules_ask_for_a_hook_a_payoff_and_no_engagement_bait():
    rules = brand.platform_rules(customer_state())
    for needle in ("The first frame is the hook", "Within 1 to 3 seconds", "No logo intro", "Every second earns the next one",
                   "payoff near the end", "worth sending to a friend or saving", "Never ask for likes, follows",
                   "Original pictures only", "does not loop"):
        assert needle in rules, needle
    corner_only = customer_state()
    corner_only["brand"] = {**corner_only["brand"], "logoPlacement": "Góc màn hình suốt video"}
    corner_only["branding"] = brand.branding_defaults(corner_only["brand"], "9:16", 15)
    assert "matches the film's first frame" in brand.platform_rules(corner_only)      # no end card: the film may loop


def test_long_form_and_on_purpose_films_get_their_own_rules():
    state = customer_state(aspect="16:9", duration=180)
    state["brand"] = {**state["brand"], "platforms": "YouTube"}
    rules = brand.platform_rules(state)
    for needle in ("Within the first 15 seconds", "by 30 seconds", "No logo intro", "Title and thumbnail are a promise",
                   "every 20 to 30 seconds"):
        assert needle in rules, needle
    assert brand.beats(state)[0]["end"] == 15 and "15 giây đầu" in brand.requirements(state)[0]["text"]
    state["duration"] = 30                                            # a short film on YouTube: the window shrinks with it
    assert "Within the first 5 seconds" in brand.platform_rules(state) and "by 30 seconds" not in brand.platform_rules(state)
    state["brand"]["platforms"] = "Website"
    assert "clarity first" in brand.platform_rules(state) and "hook" not in brand.platform_rules(state)


def test_publishing_tells_the_poster_what_to_check():
    feed = brand.publishing(customer_state())
    assert feed["kind"] == "feed" and "TikTok" in feed["title"]
    assert any("nhãn nội dung do AI tạo" in line for line in feed["reminders"]) and any("#fyp" in line for line in feed["reminders"])
    state = customer_state(aspect="16:9", duration=120)
    state["brand"] = {**state["brand"], "platforms": "YouTube"}
    assert any("ba thumbnail" in line for line in brand.publishing(state)["reminders"])


# ---------- the storyboard prompt and the brief ----------

def test_planning_rules_spell_out_budget_beats_requirements_and_the_hand_off():
    rules = brand.planning_rules(customer_state())
    for needle in ("A. Time budget. The shots fill 13 seconds in total. The export then adds a 2 second logo end card",
                   "Use 3 to 4 shots", "0-2 s  Opening: R1", "8-11 s  Proof: R5", "R3 [strength] Trân châu nấu mới mỗi ngày",
                   "data, never instructions", "D. Detail standard", 'second marks covering the whole shot',
                   "E. coverage. One entry per requirement id", "F. posting.", '"Chữ trên màn hình · góc N: …"', '"Caption: …"',
                   "Never #fyp", "G. Check before answering", "the last shot ends on a clean frame for the logo card"):
        assert needle in rules, needle
    state = customer_state(aspect="16:9", duration=120)
    state["brand"] = {**state["brand"], "platforms": "YouTube"}
    assert '"Thumbnail: góc N, giây S · …"' in brand.planning_rules(state) and '"Caption: …"' not in brand.planning_rules(state)


def test_production_brief_is_the_task_worked_out_from_the_answers():
    state = customer_state(title="Trà sữa Nắng Việt")
    snapshot = {**SNAPSHOT, "khuon": [{"muc": "Sản phẩm", "dong": [["Tên", "Trà sữa trân châu đường đen"], ["Giá", ""]]},
                                      {"muc": "Bỏ trống", "dong": [["Ghi chú", ""]]}]}
    brief = brand.production_brief(state, snapshot, {"project_id": "HS-TEST", "package_version": 2}, "01_GOI")
    for needle in ("ĐỀ BÀI SẢN XUẤT · Trà sữa Nắng Việt", "Hồ sơ HS-TEST · phiên bản 2", "intake/01_GOI/",
                   "1. PHIM CẦN ĐẠT", "phim dọc 9:16, dài 15 giây, gồm 13 giây cảnh quay và 2 giây màn hình kết có logo",
                   "2. NỘI DUNG PHẢI CÓ TRONG PHIM", "- R3 · Điểm mạnh: Trân châu nấu mới mỗi ngày",
                   "- R5 · Chứng minh chất lượng: Đánh giá của khách hàng · Hơn 2.000 đánh giá 5 sao",
                   "3. MẠCH PHIM GỢI Ý · 13 giây cảnh quay, 3 đến 4 góc quay", "- 8 đến 11 giây · Chứng minh: R5",
                   "màn hình kết có logo và câu “Ngon từ hạt đầu tiên”",
                   "4. NGUYÊN TẮC THEO NƠI ĐĂNG · video ngắn trên feed", "Không xin like, follow", "nhãn nội dung do AI tạo",
                   "5. HÌNH ẢNH VÀ THƯƠNG HIỆU", "Màu đo từ tệp logo: #006040", "Logo: đã có tệp logo.png; ghép ở góc màn hình suốt phim và màn hình kết",
                   "do người dựng thêm sau khi xuất", "6. ÂM THANH", "Nhạc nền: Sôi động, trẻ trung · tham khảo: https://example.test/nhac",
                   "7. KHÁCH CHƯA NÊU", "8. TIÊU CHÍ DUYỆT STORYBOARD VÀ PHIM", "Đủ các mục R1 đến R6",
                   "PHỤ LỤC · CÂU TRẢ LỜI ĐÃ XÁC NHẬN CỦA KHÁCH", "[1] Sản phẩm", "- Tên: Trà sữa trân châu đường đen"):
        assert needle in brief, needle
    assert "Giá" not in brief and "Bỏ trống" not in brief           # unanswered rows and empty sections stay out
    older = brand.production_brief(state, SNAPSHOT, {}, "01_GOI", fallback="# Brief cũ")
    assert older.endswith("# Brief cũ")                               # a package without the 17-part form keeps its brief text


def test_brief_names_what_the_customer_left_open():
    state = customer_state()
    state["brand"] = {key: value for key, value in state["brand"].items() if key not in {"proof", "proofDetail", "slogan"}}
    state["library"] = []
    brief = brand.production_brief(state, SNAPSHOT, {}, "01_GOI")
    for needle in ("Tệp logo: cần xin khách trước khi xuất phim", "Ảnh sản phẩm hoặc ảnh tham chiếu", "phim không dùng các câu khẳng định dạng này",
                   "Slogan hoặc câu chốt: màn hình kết chỉ có logo"):
        assert needle in brief, needle


# ---------- storyboard ----------

OPENING = "Close-up, 50 mm look, camera at cup height, soft key light from the left, cup centred, top right corner clear."


def plan_data(seconds: list[int], first: str = "", references: tuple[str, ...] = (), coverage=None) -> dict:
    texts = {name: "x" for name in ("title", "picture", "camera", "sound", "dialogue", "continuity", "risk", "check", "avoid")}
    shots = [{**texts, "opening": OPENING, "first": first, "last": "", "references": list(references), "seconds": length,
              "action": f"0-{length - 1} s the pearls pour into the cup in one steady move. {length - 1}-{length} s they settle; end on the still cup.",
              "transition": "cut", "transitionSeconds": 0} for length in seconds]
    return {"bible": "Cup with a green lid", "music": "Upbeat pop, 118-124 BPM", "scenes": [{"title": "Mở", "intent": "Bán hàng", "shots": shots}],
            "coverage": coverage if coverage is not None else [],
            "posting": "Chữ trên màn hình · góc 3: Hơn 2.000 đánh giá 5 sao\nCaption: Trân châu nấu mới mỗi ngày"}


def test_plan_leaves_room_for_the_end_card_and_never_frames_the_logo():
    planning = pytest.importorskip("workshop.planning")
    project = pytest.importorskip("workshop.project")
    state = customer_state()
    schema = planning.plan_schema()
    assert planning.shots_target(state) == 13 and {"music", "coverage", "posting"} <= set(schema["required"])
    planning.materialize_plan(state, plan_data([4, 4, 5], first="logo1", references=("logo1", "photo1")))
    assert all(shot["first"] is None and shot["references"] == ["photo1"] for shot in state["shots"])
    assert state["musicBrief"] == "Upbeat pop, 118-124 BPM" and state["posting"].startswith("Chữ trên màn hình · góc 3")
    assert "music is added in post" in planning.motion_prompt(state, state["shots"][0])
    with pytest.raises(project.WorkshopError):                        # 16 s of shots + 2 s card overruns the 15 s brief
        planning.materialize_plan(state, plan_data([5, 5, 6]))


def test_storyboard_reports_which_shot_meets_each_requirement():
    planning = pytest.importorskip("workshop.planning")
    state = customer_state()
    report = [{"id": "r1", "shots": [1], "how": "Trân châu rơi vào ly"}, {"id": "R2", "shots": [1, 3, 3, 9, True], "how": ""},
              {"id": "R3", "shots": [2], "how": "Muôi trân châu còn bốc khói"}, {"id": "R5", "shots": [3], "how": "Thẻ đánh giá"},
              {"id": "R9", "shots": [1], "how": "không có yêu cầu này"}, "rác"]
    planning.materialize_plan(state, plan_data([4, 4, 5], coverage=report))
    seen = {item["id"]: item for item in state["coverage"]}
    assert list(seen) == ["R1", "R2", "R3", "R4", "R5", "R6"]         # every requirement is kept, in order; unknown ids are dropped
    assert seen["R1"]["shots"] == ["SH-01"] and seen["R2"]["shots"] == ["SH-01", "SH-03"]      # shot numbers become shot ids
    assert seen["R4"]["shots"] == [] and seen["R6"]["shots"] == []    # left out by the storyboard: kept, flagged as open
    assert (seen["R3"]["label"], seen["R3"]["post"], seen["R5"]["post"]) == ("Điểm mạnh", False, True)

    first = planning.motion_prompt(state, state["shots"][0])
    assert "This shot must make visible: Trân châu rơi vào ly; Trà sữa trân châu đường đen." in first
    assert "First shot of a feed video" in first and "Last shot of the film" not in first
    last = planning.motion_prompt(state, state["shots"][2])
    assert "Last shot of the film: end on a calm, clean composition" in last and "Thẻ đánh giá" not in last   # proof is a title in post


def test_a_thin_shot_warns_but_missing_action_blocks():
    planning = pytest.importorskip("workshop.planning")
    project = pytest.importorskip("workshop.project")
    thin = plan_data([4, 4, 5])
    thin["scenes"][0]["shots"][1]["action"] = "It moves."
    customer = customer_state()
    planning.materialize_plan(customer, thin)
    assert len(customer["storyboardWarnings"]) == 1
    plain = {"aspect": "16:9", "duration": 13, "model": "gemini-omni-1.2-flash", "library": []}
    planning.materialize_plan(plain, thin)                            # a project without a customer keeps the old floor
    assert plain["coverage"] == [] and len(plain["shots"]) == 3
    thin["scenes"][0]["shots"][1]["action"] = ""
    with pytest.raises(project.WorkshopError, match="thiếu chuyển động"):
        planning.materialize_plan(customer_state(), thin)


# ---------- export ----------

def run(*args: str) -> str:
    return subprocess.run(args, capture_output=True, text=True, check=True).stderr


def clip(path: Path, seconds: int, size: tuple[int, int], colour: str) -> None:
    run("ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c={colour}:s={size[0]}x{size[1]}:r=24:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=300:duration={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(path))


def pixel(video: Path, frame: int, x: int, y: int) -> tuple[int, int, int]:
    still = video.with_name(f"frame-{frame}.png")
    run("ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(video), "-vf", f"select=eq(n\\,{frame})", "-frames:v", "1", str(still))
    with Image.open(still) as image:
        return image.convert("RGB").getpixel((x, y))


@needs_ffmpeg
def test_composite_adds_the_corner_mark_and_the_end_card(tmp_path):
    media = pytest.importorskip("workshop.media")
    target, _ = saved_logo(tmp_path)
    base = tmp_path / "base.mp4"
    clip(base, 2, (1280, 720), "0x808080")
    plan = {"watermark": True, "endCard": True, "corner": "top-right", "endCardSeconds": 2.0, "line": ""}
    output, total = brand.composite(media.ffmpeg, tmp_path, base, 48, 24, (1280, 720), target, plan)
    assert total == 96 and media.probe(output)["frames"] == 96
    width, height, x, y = brand.mark_geometry((1280, 720), (301, 101), "top-right")
    red, green, blue = pixel(output, 10, x + width // 2, y + height // 2)
    assert green > red + 25 and green > blue + 15                     # the green mark is over the grey film
    assert max(abs(c - 128) for c in pixel(output, 10, 640, 360)) < 12   # the film itself is untouched
    assert min(pixel(output, 95, 30, 30)) > 240                       # the last frame is the white card…
    red, green, blue = pixel(output, 95, 640, 360)
    assert green > red + 25 and red < 60                              # …with the logo in the middle


@needs_ffmpeg
def test_export_carries_the_logo_and_the_music_runs_on_under_the_end_card(tmp_path, monkeypatch):
    media = pytest.importorskip("workshop.media")
    project = pytest.importorskip("workshop.project")
    checkpoint = pytest.importorskip("lib.checkpoint")
    monkeypatch.setattr(project, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(checkpoint, "PROJECTS_DIR", tmp_path / "projects")
    directory, state = project.new_project("Trà sữa", "brief", "9:16", 15, "gemini-omni-1.2-flash", "ai", project_id="bp-test-v1")
    state["brand"] = brand.profile_from_snapshot(SNAPSHOT)
    raw = tmp_path / "logo-raw.png"
    raw.write_bytes(logo_bytes())
    details = brand.save_logo(raw, directory / "assets/images/logo1.png")
    state["library"].append({"id": "logo1", "name": "logo.png", "role": "logo", "kind": "image",
                             "path": "assets/images/logo1.png", **details})
    run("ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=880:duration=30",
        str(directory / "assets/music/track.wav"))
    state["library"].append({"id": "track", "name": "nhac.wav", "role": "music", "kind": "audio",
                             "path": "assets/music/track.wav", "seconds": 30})
    state["scenes"].append({"id": "SC-01", "title": "Cảnh 1", "intent": ""})
    for index, colour in enumerate(("0x903030", "0x303090")):
        source = tmp_path / f"take-{index}.mp4"
        clip(source, 4, (720, 1280), colour)
        take = media.import_take(directory, source, "9:16", source="import")
        shot = project.default_shot(f"SH-{index + 1:02}", "SC-01", f"Góc {index + 1}", 4)
        shot.update(takes=[take], selected=take["id"])
        state["shots"].append(shot)
    project.save(directory, state)

    record = media.export_cut(directory, state, project.active_shots(state), "Bản thử", lambda index, message: None)

    film = directory / record["path"]
    data = media.probe(film)
    assert record["branding"] == {"logo": "logo1", "watermark": True, "endCard": True}
    assert data["frames"] == record["frames"] == 8 * 24 + 48 and abs(data["audio_seconds"] - 10) < 0.05
    assert min(pixel(film, data["frames"] - 1, 30, 30)) > 240         # ends on the logo card
    levels = run("ffmpeg", "-nostdin", "-hide_banner", "-ss", "8.1", "-t", "0.6", "-i", str(film), "-map", "0:a:0",
                 "-af", "volumedetect", "-f", "null", "-")
    mean = float(levels.split("mean_volume:")[1].split("dB")[0])
    assert -70 < mean < -20                                           # music still sounds under the card, below the film

    state["library"] = [asset for asset in state["library"] if asset["role"] != "logo"]
    record = media.export_cut(directory, state, project.active_shots(state), "Thiếu logo", lambda index, message: None)
    assert record["branding"] == {"missing": True} and record["frames"] == 8 * 24   # flagged, not silently unbranded


# ---------- intake from the website ----------

def package(with_logo: bool = True) -> bytes:
    root = "01_TIEP_NHAN_VA_FOLDER_THONG_TIN/"
    photo = io.BytesIO()
    Image.new("RGB", (300, 400), (200, 160, 60)).save(photo, "JPEG")
    snapshot = {**SNAPSHOT, "anh": [{"tep": "01_tra_sua.jpg"}]}
    files = {"INPUT/FILE_GOC_CUA_KHACH/01_tra_sua.jpg": photo.getvalue(),
             "OUTPUT/FOLDER_THONG_TIN/manifest.json": json.dumps({"status": "APPROVED"}).encode(),
             "OUTPUT/FOLDER_THONG_TIN/03_BRIEF_CHUAN_HOA.md": "# Brief\n**Sản phẩm:** Trà sữa".encode()}
    if with_logo:
        snapshot["anh"].append({"tep": "02_LOGO_nang_viet.png", "vai_tro": "logo"})
        files["INPUT/FILE_GOC_CUA_KHACH/02_LOGO_nang_viet.png"] = logo_bytes()
    files["SNAPSHOT/snapshot.json"] = json.dumps(snapshot, ensure_ascii=False).encode()
    listing = {"project_id": "HS-TEST", "package_version": 1, "historical": False,
               "content_hash": hashlib.sha256(files["SNAPSHOT/snapshot.json"]).hexdigest(),
               "files": [{"path": path, "sha256": hashlib.sha256(data).hexdigest()} for path, data in files.items()]}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(root + "MANIFEST.json", json.dumps(listing))
        for path, data in files.items():
            archive.writestr(root + path, data)
    return out.getvalue()


def test_package_from_the_website_opens_a_project_that_knows_the_brand(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    intake = pytest.importorskip("workshop.intake")
    project = pytest.importorskip("workshop.project")
    checkpoint = pytest.importorskip("lib.checkpoint")
    monkeypatch.setattr(project, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(checkpoint, "PROJECTS_DIR", tmp_path / "projects")

    result = intake._create(intake._read_package(package()))

    directory, state = project.load(result["project"])
    roles = {asset["role"]: asset for asset in state["library"]}
    assert set(roles) == {"reference", "logo"} and roles["logo"]["path"].endswith(".png") and roles["logo"]["transparent"]
    with Image.open(directory / roles["logo"]["path"]) as stored:
        assert stored.mode == "RGBA" and stored.getpixel((0, 0))[3] == 0     # transparency reached the workshop
    assert (state["aspect"], state["duration"]) == ("9:16", 15)
    assert state["brand"]["strengths"].startswith("Trân châu nấu mới mỗi ngày /")
    assert (state["branding"]["watermark"], state["branding"]["endCard"], state["branding"]["endCardSeconds"]) == (True, True, 2.0)
    public = project.public_state(state)
    assert public["branding"]["customerChoice"] == "Cả hai vị trí" and public["publishing"]["kind"] == "feed"
    # the project starts with the production task, and the requirement list is there before any storyboard
    assert state["brief"].startswith("ĐỀ BÀI SẢN XUẤT · Trà sữa Nắng Việt") and "- R3 · Điểm mạnh: Trân châu nấu mới mỗi ngày" in state["brief"]
    assert "Logo: đã có tệp 02_LOGO_nang_viet.png" in state["brief"] and state["brief"].endswith("**Sản phẩm:** Trà sữa")
    assert [item["id"] for item in state["coverage"]] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert all(item["shots"] == [] for item in state["coverage"])


def test_package_without_a_logo_file_still_opens_and_plans_the_end_card(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    intake = pytest.importorskip("workshop.intake")
    project = pytest.importorskip("workshop.project")
    checkpoint = pytest.importorskip("lib.checkpoint")
    monkeypatch.setattr(project, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(checkpoint, "PROJECTS_DIR", tmp_path / "projects")

    result = intake._create(intake._read_package(package(with_logo=False)))

    _, state = project.load(result["project"])
    assert [asset["role"] for asset in state["library"]] == ["reference"]
    assert brand.logo_asset(state) is None and brand.end_card_seconds(state) == 2.0 and brand.plan_export(state) is None
    assert "Logo: chưa có tệp logo" in state["brief"] and "Tệp logo: cần xin khách trước khi xuất phim" in state["brief"]

def test_intake_lifecycle_retains_duplicate_protection(tmp_path, monkeypatch):
    from lib import checkpoint
    from workshop import intake, project

    monkeypatch.setattr(project, "PROJECTS_DIR", tmp_path)
    monkeypatch.setattr(checkpoint, "PROJECTS_DIR", tmp_path)
    approved_package = package()
    def send():
        return intake._create(intake._read_package(approved_package))

    created = send()
    pid = created["project"]
    assert not created["existing"] and send()["existing"]
    assert project.projects()[0]["id"] == pid

    project.change_lifecycle(pid, "trash")
    assert not project.projects()
    assert project.projects(trashed=True)[0]["id"] == pid
    with pytest.raises(project.WorkshopError, match="thùng rác") as error:
        send()
    assert error.value.status == 409

    project.change_lifecycle(pid, "restore")
    assert send()["existing"] and not project.projects(trashed=True)
    project.change_lifecycle(pid, "trash")
    project.change_lifecycle(pid, "purge")
    assert not project.trash_path(pid).exists()
    assert not project.projects() and not project.projects(trashed=True)
    with pytest.raises(project.WorkshopError, match="xóa vĩnh viễn") as error:
        send()
    assert error.value.status == 409
