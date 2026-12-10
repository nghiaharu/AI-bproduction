"""Receive an approved stage-01 package (G1) from the B Productions website and open it as a workshop project.

The website posts the same ZIP its staff can download ("01_TIEP_NHAN_VA_FOLDER_THONG_TIN"), with
`Authorization: Bearer <XDP_INTAKE_TOKEN>`. Without XDP_INTAKE_TOKEN the endpoint does not exist (404).

The package is checked before anything is written: every file must match the SHA-256 listed in MANIFEST.json,
the snapshot must match its content hash, and the package must be the current APPROVED version. The whole folder is
kept in the project under intake/ so the script stage can read it; customer photos go to the library as references.
The customer's logo (marked on the website form) goes to the library with role "logo", transparency kept, and what the
customer said about brand, product strengths and music becomes state["brand"] for the storyboard prompt and the export.
The project's brief is the production task worked out from those answers (brand.production_brief): what the film must
contain item by item, the time budget and beat plan, look, sound, open points and acceptance checks.
Sending the same approved version again returns the project made the first time.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from workshop import brand, jobs, media, project, vertex
from workshop.project import WorkshopError

PATH = "/workshop/intake"
PACKAGE = "01_TIEP_NHAN_VA_FOLDER_THONG_TIN"
MAX_ZIP = 80 * 1024 ** 2
MAX_UNPACKED = 200 * 1024 ** 2
MAX_IMAGE = 25 * 1024 ** 2
IMAGE = {".jpg", ".jpeg", ".png", ".webp"}
BRIEF_FILE = "OUTPUT/FOLDER_THONG_TIN/03_BRIEF_CHUAN_HOA.md"
BRIEF_LIMIT = 22_000


def token() -> str:
    return os.environ.get("XDP_INTAKE_TOKEN", "").strip()


def authorized(request: Request) -> bool:
    expected = token()
    given = request.headers.get("authorization", "")
    return bool(expected) and given.startswith("Bearer ") and hmac.compare_digest(given[7:].strip().encode(), expected.encode())


def _read_package(raw: bytes) -> dict:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise WorkshopError("Gói hồ sơ không phải tệp ZIP hợp lệ.", 422) from exc
    with archive:
        entries = {}
        total = 0
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = PurePosixPath(info.filename)
            if name.is_absolute() or ".." in name.parts or len(name.parts) < 2 or name.parts[0] != PACKAGE:
                raise WorkshopError("Gói hồ sơ có đường dẫn lạ.", 422)
            total += info.file_size
            if total > MAX_UNPACKED:
                raise WorkshopError("Gói hồ sơ quá lớn khi giải nén.", 413)
            entries[str(PurePosixPath(*name.parts[1:]))] = archive.read(info)
    try:
        listing = json.loads(entries.pop("MANIFEST.json"))
    except (KeyError, ValueError) as exc:
        raise WorkshopError("Gói hồ sơ thiếu MANIFEST.json.", 422) from exc
    listed = {item["path"]: item for item in listing.get("files", [])}
    if set(listed) != set(entries):
        raise WorkshopError("Danh sách tệp trong gói không khớp MANIFEST.json.", 422)
    for path, data in entries.items():
        if hashlib.sha256(data).hexdigest() != listed[path]["sha256"]:
            raise WorkshopError(f"Tệp {path} không khớp mã băm trong MANIFEST.json.", 422)
    if listing.get("historical") or not listing.get("content_hash"):
        raise WorkshopError("Chỉ nhận bản chốt hiện hành đã duyệt, không nhận bản nháp hay bản cũ.", 422)
    snapshot_raw = entries.get("SNAPSHOT/snapshot.json", b"")
    if hashlib.sha256(snapshot_raw).hexdigest() != listing["content_hash"]:
        raise WorkshopError("Bản chốt trong gói không khớp mã băm.", 422)
    try:
        status = json.loads(entries["OUTPUT/FOLDER_THONG_TIN/manifest.json"]).get("status")
        snapshot = json.loads(snapshot_raw)
        brief = entries[BRIEF_FILE].decode("utf-8")
    except (KeyError, ValueError, UnicodeError) as exc:
        raise WorkshopError("Gói hồ sơ thiếu tệp cần thiết.", 422) from exc
    if status != "APPROVED":
        raise WorkshopError("Hồ sơ này chưa được duyệt ở cổng 01.", 422)
    return {"listing": listing, "entries": entries, "snapshot": snapshot, "brief": brief}


def _project_id(code: str, version: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", code.lower()).strip("-")[:40] or "ho-so"
    return f"bp-{slug}-v{int(version)}"


VERTICAL_PLACES = ("tiktok", "reels", "shorts", "story", "zalo video")


def _aspect(summary: dict) -> str:
    frame = str(summary.get("khung", "")).lower()
    if frame:
        return "9:16" if "9:16" in frame or "dọc" in frame else "16:9"
    # Product forms have no frame question: guess from where the video will be posted (vertical-first platforms).
    places = str(summary.get("noi_dang", "")).lower()
    return "9:16" if any(place in places for place in VERTICAL_PLACES) else "16:9"


def _duration(summary: dict) -> int:
    text = str(summary.get("do_dai", "")).lower()
    if match := re.search(r"(\d+)\s*(?:giây|s\b)", text):
        return max(4, min(180, int(match.group(1))))
    if match := re.search(r"(\d+)\s*phút", text):
        return max(4, min(180, int(match.group(1)) * 60))
    return 24


def _brief(package: dict, project_id: str) -> str:
    head = (f"Hồ sơ {package['listing']['project_id']} · phiên bản {package['listing']['package_version']} "
            f"· đã duyệt cổng 01 trên web B Productions.\n"
            f"Toàn bộ thư mục giai đoạn 01 nằm trong dự án: intake/{PACKAGE}/ "
            f"(câu trả lời đã xác nhận, ma trận video, điều còn thiếu, tiêu chí đúng sai).\n\n")
    text = head + package["brief"]
    return text if len(text) <= BRIEF_LIMIT else text[:BRIEF_LIMIT - 60].rstrip() + "\n\n…(xem bản đầy đủ trong intake/)"


def _create(package: dict) -> dict:
    listing, snapshot = package["listing"], package["snapshot"]
    project_id = _project_id(str(listing.get("project_id", "")), listing.get("package_version", 1))
    title = (str(snapshot.get("khach", {}).get("ten_du_an") or "").strip() or listing.get("project_id") or "Hồ sơ B Productions")[:140]
    with jobs.LOCK:
        lifecycle = project.trashed_or_deleted(project_id)
        if lifecycle == "trash":
            raise WorkshopError("Dự án đang ở thùng rác Xưởng. Hãy khôi phục trước khi gửi lại.", 409)
        if lifecycle == "deleted":
            raise WorkshopError("Dự án của phiên bản hồ sơ này đã bị xóa vĩnh viễn trong Xưởng.", 409)
        try:
            directory, state = project.load(project_id)
        except WorkshopError:
            directory = None
        if directory is not None:
            if state.get("intake", {}).get("content_hash") != listing["content_hash"]:
                raise WorkshopError("Xưởng đã có dự án cho phiên bản này nhưng nội dung khác. Hãy kiểm tra lại hồ sơ.", 409)
            return {"project": project_id, "title": state["title"], "url": f"/workshop/p/{project_id}", "existing": True}

        summary = snapshot.get("tom_luoc", {})
        directory, state = project.new_project(title=title, brief=_brief(package, project_id), aspect=_aspect(summary),
                                               duration=_duration(summary), model=vertex.OMNI, mode="ai", project_id=project_id)
        try:
            target = directory / "intake" / PACKAGE
            for path, data in package["entries"].items():
                location = project.local(directory, f"intake/{PACKAGE}/{path}")
                location.parent.mkdir(parents=True, exist_ok=True)
                location.write_bytes(data)
            (target / "MANIFEST.json").write_text(json.dumps(listing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            (directory / "assets" / "images").mkdir(parents=True, exist_ok=True)
            (directory / "artifacts").mkdir(parents=True, exist_ok=True)
            # The website marks the logo file in the snapshot; packages from before that carry no mark.
            marked = {str(item.get("tep")): item.get("vai_tro") for item in snapshot.get("anh", []) if isinstance(item, dict)}
            for path, data in sorted(package["entries"].items()):
                name = PurePosixPath(path)
                if name.parent != PurePosixPath("INPUT/FILE_GOC_CUA_KHACH") or name.suffix.lower() not in IMAGE or len(data) > MAX_IMAGE:
                    continue
                asset_id = project.make_id()
                is_logo = marked.get(name.name) == brand.ROLE
                with tempfile.TemporaryDirectory(prefix="workshop-intake-", dir=directory / "artifacts") as staging:
                    raw = Path(staging) / f"input{name.suffix.lower()}"
                    raw.write_bytes(data)
                    relative = f"assets/images/{asset_id}.{'png' if is_logo else 'jpg'}"
                    try:
                        if is_logo:      # keep the real file with its transparency: it is composited at export, never redrawn
                            details = brand.save_logo(raw, project.local(directory, relative))
                        else:
                            media.save_image(raw, project.local(directory, relative))
                    except (WorkshopError, brand.BrandError):
                        continue
                asset = {"id": asset_id, "name": name.name[:140], "role": brand.ROLE if is_logo else "reference",
                         "kind": "image", "path": relative}
                if is_logo:
                    asset.update(transparent=details["transparent"], colours=details["colours"])
                state["library"].append(asset)
            state["brand"] = brand.profile_from_snapshot(snapshot)
            state["branding"] = brand.branding_defaults(state["brand"], state["aspect"], state["duration"])
            # The requirement list is on screen from the start; the storyboard later reports the shot for each item.
            state["coverage"] = brand.read_coverage(state, [], [])
            from workshop.order_analysis import analyze_snapshot
            state["orderAnalysis"] = analyze_snapshot(snapshot)
            # The project starts with the production task worked out from the answers, not with the form itself.
            detailed = brand.production_brief(state, snapshot, listing, PACKAGE, package["brief"])
            state["brief"] = detailed if len(detailed) <= BRIEF_LIMIT else (
                detailed[:BRIEF_LIMIT - 60].rstrip() + "\n\n…(xem bản đầy đủ trong intake/)")
            state["intake"] = {"source": "B Productions", "code": listing.get("project_id"),
                               "version": listing.get("package_version"), "content_hash": listing["content_hash"],
                               "snapshot_id": listing.get("snapshot_id"), "received": project.now()}
            project.save(directory, state, storyboard=True)
        except BaseException:
            shutil.rmtree(directory, ignore_errors=True)
            raise
    return {"project": project_id, "title": title, "url": f"/workshop/p/{project_id}", "existing": False}


def install(app) -> None:
    @app.post(PATH)
    async def receive(request: Request):
        if not token():
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if not authorized(request):
            return JSONResponse({"detail": "Sai khoá nhận hồ sơ."}, status_code=401)
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > MAX_ZIP:
            return JSONResponse({"detail": "Gói hồ sơ quá lớn."}, status_code=413)
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_ZIP:
                return JSONResponse({"detail": "Gói hồ sơ quá lớn."}, status_code=413)
        package = await run_in_threadpool(_read_package, bytes(body))
        result = await run_in_threadpool(_create, package)
        return JSONResponse(result, status_code=200 if result["existing"] else 201)
