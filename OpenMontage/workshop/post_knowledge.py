"""Retrieve relevant excerpts from the existing editorial library."""
import math
import os
from pathlib import Path
import re
from collections import Counter

from workshop.production_policy import normalize

TERMS = {
    "editing": "nhịp dựng điểm cắt pacing hook chuyển cảnh continuity".split(),
    "type": "chữ typography title caption cta hierarchy".split(),
    "art": "màu color bố cục framing contrast brand".split(),
    "motion": "motion animation transition chuyển động compositing".split(),
    "sound": "sound voiceover dialogue audio nhạc thoại ducking".split(),
    "qc": "qc lỗi review chất lượng continuity".split(),
}


def tokens(text):
    return set(re.findall(r"\w{2,}", normalize(text)))


def retrieve(query, *, limit=6):
    configured = os.environ.get("WORKSHOP_PHASE2_ROOT")
    if not configured:
        return []
    root = Path(configured).resolve()
    paths = sorted({*root.glob("knowledge/disciplines/*.md"), *root.glob("production/*/*.md"),
                    *root.glob(".agents/skills/*post*/SKILL.md"), root/"production/playbooks.md",
                    root/"knowledge/reference-review.md"})
    professional = root/".cache/pvpp-beta/professional-video-post-production"
    paths.extend([professional/"SKILL.md", professional/"CAPABILITIES.md",
                  professional/"production-library/README.md", *sorted(professional.glob("references/*.md"))])
    search = tokens(query)
    topics = {topic for topic, terms in TERMS.items() if search & set().union(*(tokens(t) for t in terms))}
    sections = []
    for source in paths:
        if not source.is_file() or not source.resolve().is_relative_to(root):
            continue
        for section in re.split(r"(?m)(?=^#{1,5} )", source.read_text(encoding="utf-8")):
            if len(section.strip()) < 100:
                continue
            title = section.splitlines()[0][:120]
            body = tokens(section[:3500])
            heading = tokens(title) | tokens(source.stem)
            sections.append((source, title, section, body, heading))
    frequency = Counter(term for _,_,_,body,_ in sections for term in search & body)
    scored = []
    for source,title,section,body,heading in sections:
        score = sum(math.log1p(len(sections)/(1+frequency[term])) for term in search & body)
        score += 2 * len(search & heading) + (3 if source.stem in topics else 0)
        if score > 0:
            scored.append((score,source,title,section))
    result = []
    per_file = Counter()
    for _, source,title,section in sorted(scored,key=lambda row:-row[0]):
        if per_file[source] == 2:
            continue
        per_file[source] += 1
        result.append({"path":f"Phase2/{source.relative_to(root).as_posix()}",
                       "section":title,"text":section[:1600]})
        if len(result)==limit:
            break
    return result
