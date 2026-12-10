"""Shared, reversible editing of the existing Workshop timeline."""

from copy import deepcopy
from hashlib import sha256
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from workshop import production_policy, project
from workshop.project import WorkshopError


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Finish(Input):
    speed: float = Field(default=1, ge=.5, le=2)
    scale: float = Field(default=1, ge=.5, le=2)
    x: float = Field(default=0, ge=-40, le=40)
    y: float = Field(default=0, ge=-40, le=40)
    brightness: float = Field(default=0, ge=-.2, le=.2)
    contrast: float = Field(default=1, ge=.5, le=1.5)
    saturation: float = Field(default=1, ge=0, le=2)
    effect: Literal["none", "vignette", "mono"] = "none"


class Keyframe(Input):
    at: float = Field(ge=0, le=3600)
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    easing: Literal["linear", "ease-in-out"] = "ease-in-out"


class NativeCue(Input):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    offset: float = Field(default=0, ge=-10, le=10)
    fadeIn: float = Field(default=0, ge=0, le=5)
    fadeOut: float = Field(default=0, ge=0, le=5)


class CompositionStyle(Input):
    align: Literal["left", "center", "right"] = "left"
    x: float = Field(default=50, ge=15, le=85)
    y: float = Field(default=70, ge=15, le=85)
    width: float = Field(default=76, ge=35, le=90)
    titleSize: float = Field(default=7, ge=3, le=14)
    bodySize: float = Field(default=3.6, ge=2, le=8)
    gap: float = Field(default=2, ge=0, le=8)
    weight: Literal[400, 500, 600, 700, 800] = 700
    font: Literal["sans", "serif", "mono"] = "sans"
    entrance: Literal["none", "fade", "rise", "reveal"] = "rise"
    duration: float = Field(default=.5, ge=.15, le=2)
    stagger: float = Field(default=.14, ge=0, le=1)
    easing: Literal["linear", "ease-out", "ease-in-out"] = "ease-out"
    backdrop: Literal["none", "scrim", "panel"] = "scrim"


class Composition(Input):
    module: Literal["professional-title", "editorial-stagger", "text-reveal-stagger", "custom-remotion", "custom-hyperframes"]
    style: CompositionStyle | None = None
    subtitle: str = Field(default="", max_length=100)
    transparent: bool = False


class Overlay(Input):
    id: str = Field(min_length=1, max_length=48)
    kind: Literal["text", "cta", "logo", "composition"]
    composition: Composition | None = None
    text: str = Field(default="", max_length=150)
    asset: str | None = None
    at: float = Field(ge=0)
    end: float = Field(gt=0)
    x: float = Field(default=50, ge=0, le=100)
    y: float = Field(default=80, ge=0, le=100)
    size: int = Field(default=6, ge=2, le=30)
    font: Literal["sans", "serif"] = "sans"
    treatment: Literal["default", "clean", "panel"] = "default"
    color: str = Field(default="#ffffff", pattern=r"^#[0-9A-Fa-f]{6}$")
    mask: Literal["none", "rounded"] = "none"
    fadeIn: float = Field(default=0, ge=0, le=5)
    fadeOut: float = Field(default=0, ge=0, le=5)
    keyframes: list[Keyframe] = Field(default_factory=list, max_length=6)


class Operation(Input):
    action: Literal["clip", "move", "split", "overlay", "remove-overlay", "mix"]
    id: str | None = None
    before: str | None = None
    start: float | None = None
    end: float | None = None
    finish: Finish | None = None
    volume: int | None = Field(default=None, ge=0, le=100)
    transition: str | None = None
    overlap: float = Field(default=.5, ge=0, le=3)
    overlay: Overlay | None = None
    mix: dict | None = None
    native: NativeCue | None = None


class Edit(Input):
    revision: int
    edits: list[Operation] = Field(default_factory=list, max_length=40)
    undo: bool = False
    redo: bool = False


def snapshot(state):
    return deepcopy({"shots": state["shots"], "audioMix": project.audio_mix(state),
                     "postOverlays": state.get("postOverlays", []), "audioPlan": state.get("audioPlan")})


def remember(state, before, after):
    if before != after:
        history = list(state.get("postUndo", []))
        state.update(after, postUndo=[*history[-7:], {"before": before, "after": after}], postRedo=[])


def identity(state):
    active = [{key: shot.get(key) for key in ("id", "selected", "trim", "finish", "transition", "sourceVolume")}
              for shot in project.active_shots(state)]
    for item, shot in zip(active, project.active_shots(state)):
        if shot.get("nativeCue"):
            item["nativeCue"] = shot["nativeCue"]
    from workshop import brand
    render = [active, project.audio_mix(state), state.get("postOverlays", []),
              state["aspect"], brand.plan_export(state),
              next((asset["id"] for asset in reversed(state["library"]) if asset["role"] == "subtitle"), None)]
    return sha256(json.dumps(render, sort_keys=True, default=str).encode()).hexdigest()[:20]


def view(state):
    history = state.get("postUndo", [])
    redo = state.get("postRedo", [])
    current = snapshot(state)
    return {"revision": state["revision"], "id": identity(state),
            "canUndo": bool(history and history[-1]["after"] == current),
            "canRedo": bool(redo and redo[-1]["before"] == current),
            "overlays": state.get("postOverlays", [])}


def apply(state, payload):
    try:
        request = Edit.model_validate(payload)
    except ValidationError as exc:
        problems = "; ".join(".".join(map(str, item["loc"])) + " " + item["msg"]
                             for item in exc.errors()[:4])
        raise WorkshopError(f"Tham số chỉnh hậu kỳ chưa hợp lệ ({problems}).", 422) from exc
    if request.revision != state["revision"]:
        raise WorkshopError("Bản dựng đã đổi. Hãy tải lại trước khi lưu.", 409)
    from workshop.application import SoundMix, split_at
    production_policy.require_plan(state, storyboard=True)
    if not state.get("approved") and state["mode"] == "ai":
        raise WorkshopError("Duyệt storyboard trước khi chỉnh hậu kỳ.", 409)
    before = snapshot(state)
    history = list(state.get("postUndo", []))
    redo = list(state.get("postRedo", []))
    if request.undo or request.redo:
        source, target = (history, redo) if request.undo else (redo, history)
        expected, restore = ("after", "before") if request.undo else ("before", "after")
        if request.edits or (request.undo and request.redo) or not source or {"audioPlan": None, **source[-1][expected]} != before:
            raise WorkshopError("Bản dựng đã đổi hoặc không có thao tác tương ứng.", 409)
        record = source.pop()
        target.append(record)
        state.update({"audioPlan": None, **deepcopy(record[restore])}, postUndo=history, postRedo=redo)
        return
    work = {**state, **deepcopy(before)}
    for op in request.edits:
        if op.action in {"clip", "split", "move"}:
            shot = project.get_shot(work, op.id)
            if shot["omitted"]:
                raise WorkshopError("Góc quay đã bị loại khỏi bản dựng.", 422)
            if op.action == "move":
                if op.before == op.id:
                    continue
                target = project.get_shot(work, op.before) if op.before else None
                work["shots"].remove(shot)
                index = work["shots"].index(target) if target else len(work["shots"])
                work["shots"].insert(index, shot)
            elif op.action == "split":
                split_at(work, shot, op.start)
            else:
                take = project.selected_take(shot)
                if op.start is not None or op.end is not None:
                    if not take or op.start is None or op.end is None or not 0 <= op.start <= op.end-.2 <= take["seconds"]-.2:
                        raise WorkshopError("Điểm cắt phải nằm trong take và giữ ít nhất 0,2 giây.", 422)
                    shot["trim"] = [op.start, op.end]
                if "native" in op.model_fields_set:
                    if op.native is None:
                        shot.pop("nativeCue", None)
                    elif (not take or not take.get("audio")
                          or not op.native.start < op.native.end <= take["seconds"]
                          or op.native.fadeIn + op.native.fadeOut > op.native.end-op.native.start):
                        raise WorkshopError("Điểm cắt tiếng và fade phải nằm trong take có âm thanh.", 422)
                    else:
                        shot["nativeCue"] = op.native.model_dump()
                if op.finish is not None:
                    settings = {**(shot.get("finish") or {}), **op.finish.model_dump(exclude_unset=True)}
                    shot["finish"] = Finish.model_validate(settings).model_dump()
                if op.volume is not None:
                    shot["sourceVolume"] = op.volume
                if op.transition is not None:
                    if op.transition not in project.TRANSITIONS or op.transition != "cut" and op.overlap < .125:
                        raise WorkshopError("Chuyển cảnh hoặc thời lượng không hợp lệ.", 422)
                    shot["transition"] = {"kind": op.transition, "seconds": op.overlap if op.transition != "cut" else 0}
        elif op.action == "mix":
            try:
                mix = SoundMix.model_validate(op.mix).model_dump()
            except ValidationError as exc:
                raise WorkshopError("Thông số phối âm chưa hợp lệ.", 422) from exc
            production_policy.validate_audio_mix(work, mix)
            work["audioMix"] = mix
        elif op.action == "remove-overlay":
            work["postOverlays"] = [layer for layer in work["postOverlays"] if layer["id"] != op.id]
        else:
            layer = op.overlay
            if not layer or layer.end - layer.at < .2:
                raise WorkshopError("Lớp hình cần ít nhất 0,2 giây.", 422)
            times = [key.at for key in layer.keyframes]
            if times != sorted(set(times)) or any(not 0 <= at <= layer.end-layer.at for at in times):
                raise WorkshopError("Keyframe phải tăng dần và nằm trong thời lượng lớp.", 422)
            if layer.fadeIn + layer.fadeOut > layer.end-layer.at + 0.0001:
                raise WorkshopError("Tổng fade vượt thời lượng lớp.", 422)
            if layer.kind == "logo":
                if not any(asset["id"] == layer.asset and asset["role"] == "logo" for asset in work["library"]):
                    raise WorkshopError("Hãy chọn logo thật trong thư viện.", 422)
            elif not layer.text:
                raise WorkshopError("Nhập nội dung cho lớp chữ.", 422)
            if layer.kind == "composition":
                if not layer.composition or not 1 <= layer.end-layer.at <= 15 or len(layer.text) > 80:
                    raise WorkshopError("Chọn composition, giữ từ 1 đến 15 giây và tiêu đề tối đa 80 ký tự.", 422)
                if layer.keyframes or layer.fadeIn or layer.fadeOut or layer.mask != "none":
                    raise WorkshopError("Composition toàn khung sử dụng animation của module. Bỏ keyframe, fade và mặt nạ của lớp.", 422)
            elif layer.composition:
                raise WorkshopError("Tham số composition chỉ áp dụng cho lớp composition.", 422)
            production_policy.require_valid(work, [], " ".join([layer.text, layer.composition.subtitle if layer.composition else ""]))
            previous = work["postOverlays"]
            replacement = layer.model_dump(exclude={"composition"} if not layer.composition else None)
            work["postOverlays"] = [replacement if old["id"] == layer.id else old for old in previous]
            if not any(old["id"] == layer.id for old in previous):
                work["postOverlays"].append(replacement)
    timing = project.timeline(project.active_shots(work))
    if timing["issues"]:
        raise WorkshopError(timing["issues"][0], 422)
    if len(work["postOverlays"]) > 20 or any(layer["end"] > timing["frames"] / project.FPS + .001 for layer in work["postOverlays"]):
        raise WorkshopError("Giữ tối đa 20 lớp hình và đặt chúng trong thời lượng bản dựng.", 422)
    from workshop.narration import resync

    resync(work, before)
    remember(state, before, snapshot(work))
