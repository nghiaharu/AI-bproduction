"""Editable, versioned creative plan shared by the editor and production agent."""

import re
from typing import Literal

from pydantic import BaseModel, Field, StringConstraints, ValidationError
from typing_extensions import Annotated

from workshop import full_catalog, production_policy
from workshop.project import WorkshopError

Copy = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Progression = Literal["Narrative", "Visual", "Emotional", "Information", "Persuasive", "Rhythmic"]


class Beat(BaseModel):
    role: Copy
    message: Copy
    picture: Copy
    sound: Copy
    connection: Copy


class ContentDraft(BaseModel):
    pipeline: str
    branch: str | None = None
    voiceMode: Literal["auto", "voiceover", "direct", "none"] = "auto"
    concept: Copy
    message: Copy
    creativeDirection: Copy
    artDirection: Copy
    storyline: Copy
    voiceoverText: str = Field(default="", max_length=4000)
    postDirection: str = Field(default="", max_length=4000)
    creativeReview: str = Field(default="", max_length=2000)
    progression: list[Progression] = Field(min_length=1, max_length=6)
    beats: list[Beat] = Field(min_length=1, max_length=24)



def order_context(state):
    answers = dict(state.get("brand") or {})
    categories = answers.pop("proof", "")
    details = answers.pop("proofDetail", "")
    return {"customerAnswers": answers, "requestedProofCategories": categories,
            "customerSuppliedProofDetail": details, "proofPending": not details,
            "requirements": [
                {**row, "source": "system" if row["kind"] == "hook" else "customer",
                 "evidencePending": row["kind"] == "proof" and not details}
                for row in state.get("coverage", [])
            ]}


def review(state, plan):
    if not state.get("intake") or not plan:
        return []
    product_only, _ = production_policy.order_rules(state)
    profile = state.get("brand") or {}
    fields = {key: plan.get(key, "") for key in (
        "concept", "message", "creativeDirection", "artDirection", "storyline", "voiceoverText", "postDirection"
    )}
    beats = plan.get("beats", [])
    for index, beat in enumerate(beats, 1):
        fields.update({f"Phân đoạn {index} · {key}": beat.get(key, "") for key in (
            "message", "picture", "sound", "connection"
        )})
    issues = []

    def check(label, locations, fails):
        affected = [key for key in locations if fails(fields[key])]
        if affected:
            issues.append({"level": "error", "message": f"{label} ({', '.join(affected)})."})

    if product_only:
        visual = [key for key in fields if key in ("concept", "creativeDirection", "artDirection",
                  "storyline", "postDirection") or key.endswith((" · picture", " · connection"))]
        check("Order chỉ có sản phẩm nhưng phương án có người hoặc bóng người", visual,
              lambda text: production_policy.positive_match(production_policy.PEOPLE, text))
    for label, patterns, sources in production_policy.CLAIMS:
        check(label, fields, lambda text: production_policy.unsupported_claim(state, patterns, sources, text))

    legacy_lines = [
        line for beat in beats
        for speech in re.split(r"(?i)(?:giọng (?:đọc|nói)|lời dẫn|voice.?over|narration)", beat.get("sound", ""))[1:]
        for line in re.findall(r"""['‘“"]([^'’”"\n]+)['’”"]""", speech)
    ]
    voice = plan.get("voiceoverText") or " ".join(legacy_lines)
    tokens = len(re.findall(r"[^\W_]+", voice))
    seconds = state.get("duration") or 0
    pace = production_policy.normalize(profile.get("voice"))
    rate = 2.5 if any(value in pace for value in ("cham", "tu ton")) else 3
    budget = int(seconds * 0.8 * rate)
    if tokens and seconds and tokens > budget:
        issues.append({"level": "error", "message": f"Lời dẫn có {tokens} tiếng/từ, vượt ngân sách {budget} cho phim {seconds} giây."})
    feature_count = sum(bool(re.fullmatch(r"(?:feature|benefit|diem manh|tinh nang)[ _-]*\d+",
                                         production_policy.normalize(beat.get("role")))) for beat in beats)
    if feature_count >= 3:
        issues.append({"level": "warning", "message": "Nhiều phân đoạn chia theo từng tính năng. Rà lại diễn biến và điểm nhấn."})
    return issues


def save_draft(state: dict, values: dict) -> dict:
    try:
        draft = ContentDraft.model_validate(values).model_dump()
    except ValidationError as error:
        field = ".".join(map(str, error.errors()[0]["loc"]))
        raise WorkshopError(f"Phương án chưa hợp lệ tại {field}.", 422) from error
    full_catalog.pipeline(draft["pipeline"])
    if state["mode"] == "native" and draft["pipeline"] != state["pipeline_type"]:
        raise WorkshopError("Dự án này đã khóa pipeline OpenMontage.", 409)
    if draft["branch"]:
        candidates = full_catalog.production_context(state)["candidates"]
        if not any(c["id"] == draft["branch"] for c in candidates):
            raise WorkshopError("Nhánh không thuộc Order hiện tại.", 422)
    previous = state.get("contentPlan") or {}
    if previous and all(previous.get(key) == value for key, value in draft.items()):
        return previous
    plan = {**draft, "version": previous.get("version", 0) + 1, "status": "draft"}
    state["contentPlan"] = plan
    return plan


def approve(state: dict, version: int) -> None:
    plan = state.get("contentPlan")
    if not plan or plan["version"] != version:
        raise WorkshopError("Phương án đã đổi. Mở lại trước khi duyệt.", 409)
    if state.get("intake") and not plan.get("branch"):
        raise WorkshopError("Chọn nhánh Phase 2 trước khi duyệt phương án.", 422)
    errors = [issue["message"] for issue in review(state, plan) if issue["level"] == "error"]
    if errors:
        raise WorkshopError(" ".join(errors), 422)
    state["contentPlan"] = {**plan, "status": "approved"}
    # OpenMontage initializes on the new project route. A quick project's existing
    # render and footage settings are independent of this creative pipeline choice.
    state["pipeline_type"] = plan["pipeline"]
