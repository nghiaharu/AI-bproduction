"""Inventory the original OpenMontage knowledge and pipeline files in place."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from lib.paths import REPO_ROOT
from lib.pipeline_loader import list_pipelines, load_pipeline_readonly
from workshop.project import WorkshopError

SKILL_ROOTS = ("skills", ".agents/skills", ".claude/skills")
SOURCE_ROOTS = ("skills", ".agents/skills", ".claude/skills", "pipeline_defs", "schemas", "styles", "docs")
ROOT_GUIDES = {"AGENT_GUIDE.md", "PROJECT_CONTEXT.md", "PROMPT_GALLERY.md", "README.md"}
TEXT_EXTENSIONS = {".md", ".txt", ".json", ".yaml", ".yml", ".py", ".ts", ".js", ".mjs", ".sh", ".html", ".css", ".svg"}


def source_file(reference: str, *, text: bool = True) -> Path:
    relative = reference.replace("\\", "/")
    if relative not in ROOT_GUIDES and not any(relative.startswith(prefix + "/") for prefix in SOURCE_ROOTS):
        raise WorkshopError("Đường dẫn không thuộc tài liệu hoặc nguồn skill OpenMontage.", 404)
    target = (REPO_ROOT / relative).resolve()
    if not target.is_relative_to(REPO_ROOT) or not target.is_file():
        raise WorkshopError("Không tìm thấy tệp OpenMontage.", 404)
    if text and target.suffix.lower() not in TEXT_EXTENSIONS:
        raise WorkshopError("Tệp dùng qua thư mục mã nguồn.", 400)
    return target


def title_for(text: str, default: str) -> str:
    section = re.search(r"(?m)^# +(.+?)\s*$", text)
    if section:
        return section[1][:160]
    frontmatter = re.match(r"(?s)^---\n(.*?)\n---", text)
    name = re.search(r"(?m)^name:\s*([^#\n]+)", frontmatter[1]) if frontmatter else None
    return name[1].strip("\"' ") if name else default


@lru_cache(maxsize=1)
def skills() -> tuple[dict, ...]:
    result = []
    for index, root in enumerate(SKILL_ROOTS):
        base = REPO_ROOT / root
        for path in sorted(base.rglob("*.md" if index == 0 else "SKILL.md")):
            relative = path.relative_to(REPO_ROOT).as_posix()
            group = path.relative_to(base).parts[0] if index == 0 else root.split("/")[0]
            default = path.stem if index == 0 else path.parent.name
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            result.append({
                "path": relative, "title": title_for(text, default), "name": default,
                "category": group, "layer": 2 if index == 0 else 3,
            })
    return tuple(result)


def guide(reference: str, offset: int = 0, maximum: int = 75_000) -> dict:
    source = source_file(reference)
    text = source.read_text(encoding="utf-8-sig", errors="replace")
    limit = min(maximum, 100_000)
    end = min(len(text), offset + limit)
    companions = []
    if source.name == "SKILL.md":
        companions = [
            p.relative_to(REPO_ROOT).as_posix()
            for p in sorted(source.parent.rglob("*"))
            if p.is_file() and p != source and p.suffix.lower() in TEXT_EXTENSIONS
        ][:120]
    return {
        "path": source.relative_to(REPO_ROOT).as_posix(), "title": title_for(text, source.stem),
        "text": text[offset:end], "next": end if end < len(text) else None, "files": companions,
    }


def stage_guide(skill: str) -> str:
    return skill + ".md" if skill.startswith("skills/") else f"skills/{skill}.md"


def pipeline(name: str) -> dict:
    if name not in list_pipelines():
        raise WorkshopError("Không tìm thấy pipeline OpenMontage.", 404)
    manifest = load_pipeline_readonly(name)
    stages = [{
        **stage, "guide": stage_guide(stage["skill"]) if stage.get("skill") else None,
    } for stage in manifest.get("stages", [])]
    return {**manifest, "stages": stages, "source": f"pipeline_defs/{name}.yaml"}


@lru_cache(maxsize=1)
def pipelines() -> tuple[dict, ...]:
    return tuple({
        "name": data["name"], "description": data.get("description", "").strip(),
        "category": data.get("category"), "stageCount": len(data["stages"]),
        "referenceInput": data.get("reference_input", {}).get("supported", False),
        "stability": data.get("stability"),
    } for name in sorted(list_pipelines()) for data in [pipeline(name)])


def existing_guides(names: list[str]) -> list[str]:
    return [f".agents/skills/{name}/SKILL.md" for name in names
            if (REPO_ROOT / f".agents/skills/{name}/SKILL.md").is_file()]
