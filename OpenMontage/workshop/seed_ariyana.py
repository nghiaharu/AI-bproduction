"""Import the already delivered Vietnamese film as an editable local example."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from workshop import media, project, vertex

PID = "ngon-den-ben-song-hoai"
TITLE = "Ngọn Đèn Bên Sông Hoài"
NAMES = {
    "song-hoai": "Sông Hoài · bến phố", "hem-den": "Hẻm đèn Hội An", "xuong-dem": "Xưởng đèn đêm",
    "ong-lao": "Ông lão · chân dung", "ong-lao-truoc": "Ông lão · toàn thân", "ong-lao-turn": "Ông lão · các góc",
    "rong-a-truoc": "Bé Rồng · bản gốc, không áo Đà Nẵng", "rong-b-truoc": "Bé Rồng · áo Đà Nẵng",
    "rong-b": "Bé Rồng · áo Đà Nẵng", "cha-con": "Hai cha con · hồi ức",
    "rong-b-goc-phai": "Bé Rồng · góc phải", "rong-b-sau": "Bé Rồng · nhìn sau",
    "rong-ab": "Bé Rồng · hai biến thể trang phục", "ty-le": "Tỷ lệ Bé Rồng và ông lão",
    "p02-den": "Đạo cụ · đèn", "p03-khung": "Đạo cụ · khung tre", "p05-chao": "Đạo cụ · bát cháo",
    "p06-noi": "Đạo cụ · nồi", "p07-keo": "Đạo cụ · kéo", "p08-dien": "Đạo cụ · điện thoại",
    "nguoi-ao-mu-tat": "Nhân vật áo mù tạt", "ariyana-photo": "Ariyana · sảnh Giáng sinh",
}
REVISIONS = {
    "SH-02": {
        "extra": ("SH-02-lich.png", "Lịch bloc 24/12"),
        "opening": "Locked insert on a red-backed Vietnamese tear-off calendar hung on timber by the lantern stall. The cream page already reads “Ngày mai: 24/12 Đêm Noel” in printed Vietnamese, clearly legible.",
        "action": "A very slow centered push toward the calendar. Paper, lettering and date are fixed from the first frame to the cut. All numbers remain stable. No page turn.",
        "check": "Lịch bloc đúng kiểu Việt Nam và chữ in sẵn ở khung hình đầu. Chữ và số giữ nguyên đến hết.",
        "risk": "Chữ xuất hiện giữa clip hoặc số ngày tự đổi khi máy tiến.",
    },
    "SH-10": {
        "extra": ("SH-10-giay.png", "Tờ giấy thừa kế"),
        "opening": "Warm two-shot of the father passing folded paper in the workshop. Match cut to a top-down close insert of the same cream paper and bamboo lantern drawing.",
        "action": "The paper passes into the young artisan's hands, then cut to a static paper insert. The headline “Thừa kế nghề truyền thống” is printed on the sheet throughout the insert.",
        "check": "Đọc đủ cụm Thừa kế nghề truyền thống và thấy bản vẽ đèn tre trên cùng tờ giấy.",
        "risk": "Chữ biến dạng hoặc giấy, ngón tay và bản vẽ đổi vị trí.",
    },
    "SH-12": {
        "extra": ("SH-12-dong.png", "Cửa xưởng · khung đóng"),
        "opening": "Interior of the fixed workshop. Closed solid timber door on screen right; the bowl and spoon remain on the foreground table. Only the artisan is visible.",
        "action": "Two offscreen knocks sound against solid wood. The artisan reaches the visible latch and opens the door. Cut within the same motion to the interior reverse reveal. The neighbour stays outside with hands down and speaks only after the door is open.",
        "dialogue": "Ông chuẩn bị đến đâu rồi. Ngày mai là ngày Noel rồi nhé",
        "check": "Cửa còn đóng khi có tiếng gõ. Hàng xóm chỉ lộ sau khi cửa mở và nói đủ câu.",
        "risk": "Xuất hiện bàn tay lơ lửng hoặc người hàng xóm hiện trước khi cửa mở.",
    },
    "SH-15": {
        "extra": ("SH-15-chao.png", "Bát cháo · góc giấu bàn tay"),
        "opening": "Stable warm two-shot of the artisan and Bé Rồng in the workshop. A single cobalt porcelain bowl of porridge sits centered between them.",
        "action": "The artisan slides the bowl a few centimetres and lowers his wrist behind the table. The bowl occludes most of his hand. Bé Rồng looks up and they share a quiet smile.",
        "check": "Bát cháo giữ hình dạng, ngón tay liền mạch và chuyển động rút tay tự nhiên.",
        "risk": "Ngón tay nhân đôi hoặc nhập vào thành bát lúc buông.",
    },
}


def import_sound_sources(original: Path, directory: Path, state: dict) -> bool:
    sources = [
        ("voice-artisan", "Lời ông lão ở Ariyana", "voice", "am-thanh/Ong-lao-Ariyana.wav"),
        ("voice-neighbor", "Lời người hàng xóm · SH-12", "voice", "sua-6-canh/kiem-tra/take-12b-0-3.87.wav"),
        ("foley-door", "Tiếng gõ cửa xưởng · SH-12", "sfx", "sua-6-canh/kiem-tra/SH-12-go-cua.wav"),
    ]
    existing = {asset["id"] for asset in state["library"]}
    changed = False
    for asset_id, name, role, relative in sources:
        source = original / relative
        if asset_id in existing or not source.is_file():
            continue
        dest = f"assets/audio/{asset_id}.wav"
        details = media.probe(source, expect_video=False)
        shutil.copy2(source, directory / dest)
        state["library"].append({
            "id": asset_id, "name": name, "role": role, "path": dest,
            "kind": "audio", "seconds": details["seconds"],
        })
        changed = True
    return changed


def import_demo(original: Path) -> None:
    revisions = original / "sua-6-canh"
    source = project.read_json(revisions / "ke-hoach" / "Da-sua.json")
    manifest = project.read_json(revisions / "studio-media.json")
    directory = project.folder(PID)
    if (directory / "workshop.json").exists():
        _, state = project.load(PID)
        if state["shots"]:
            if import_sound_sources(original, directory, state):
                project.save(directory, state, storyboard=True)
            print("Ariyana is already present.")
            return
    else:
        directory, state = project.new_project(
            TITLE, "Phim ngắn hoạt hình 3D ở Hội An. Giữ ngoại hình Bé Rồng, ông lão, địa lý xưởng đèn và đạo cụ xuyên suốt.",
            "16:9", 251, vertex.OMNI, "ai", project_id=PID,
        )
    state.update(
        demo=True, approved=True,
        bible="Bé Rồng có hai thiết kế trang phục đã duyệt. Bản gốc không mặc áo Đà Nẵng; bản có áo dùng khi kịch bản yêu cầu. "
              "Ông lão giữ dáng người, tóc và áo. Xưởng đèn giữ cửa sổ giữa, bếp trái, cửa gỗ và bàn cháo như ảnh tham chiếu. "
              "Giữ hình dáng đèn, giấy, lịch và bát theo từng đạo cụ gốc.",
    )
    state["scenes"] = [{"id": s["id"], "title": s["title"], "intent": s["purpose"]} for s in source["scenes"]]
    lookup = {}
    for key, (relative, _) in source["refs"].items():
        src = original / relative
        role = "location" if key in {"R", "L", "W", "Ariyana"} or src.stem == "ariyana-photo" else ("prop" if src.stem.startswith("p0") else "character")
        ref = "ref-" + key.lower()
        destination = f"assets/images/{ref}.jpg"
        media.save_image(src, directory / destination)
        state["library"].append({
            "id": ref, "name": NAMES.get(src.stem, src.stem), "role": role, "kind": "image", "path": destination,
        })
        lookup[key] = ref
    for index, item in enumerate(source["shots"], 1):
        sid = item["id"]
        revision = REVISIONS.get(sid, {})
        labels = [lookup[r] for r in item.get("refs", []) if r in lookup][:3]
        shot = project.default_shot(sid, item["scene"], item["title"], item["seconds"])
        if revision:
            filename, label = revision["extra"]
            ref = "revised-" + sid.lower()
            dest = f"assets/images/{ref}.jpg"
            media.save_image(revisions / "refs" / filename, directory / dest)
            state["library"].append({"id": ref, "name": label, "role": "frame", "kind": "image", "path": dest})
            labels = [ref] + labels[:2]
            if sid in {"SH-02", "SH-12", "SH-15"}:
                shot["first"] = ref
        shot.update(
            picture=item["picture"], opening=revision.get("opening", item["still"]),
            action=revision.get("action", item["motion"]), sound=item.get("sound", ""),
            dialogue=revision.get("dialogue", ""), check=revision.get("check", item["check"]),
            avoid=item.get("revision", "") if not revision else "", risk=revision.get("risk", item["risk"]),
            references=labels,
        )
        relative = f"assets/video/{sid}.mp4"
        shutil.copy2(revisions / manifest["shots"][sid], directory / relative)
        preview = f"assets/images/{sid}-poster.jpg"
        media.make_poster(directory / relative, directory / preview, float(item["seconds"]))
        take = {
            "id": f"{sid.lower()}-ariyana", "path": relative, "poster": preview,
            "seconds": item["seconds"], "width": 1280, "height": 720, "fps": 24,
            "audio": True, "created": project.now(), "source": "ariyana", "model": None,
        }
        shot.update(takes=[take], selected=take["id"])
        state["shots"].append(shot)
        if index % 7 == 0:
            print(f"Imported {index}/{len(source['shots'])} shots", flush=True)
    deliveries = [
        ("ban-chinh", "Bản chính", "Ngon Den Ben Song Hoai - Ban chinh 3m44.mp4", "Phu-de-3m44.srt", 224),
        ("ariyana", "Bản có hậu truyện Ariyana", "Ngon Den Ben Song Hoai - Hau truyen Ariyana 4m11.mp4", "Phu-de-Ariyana-4m11.srt", 251),
    ]
    for key, label, filename, srt_name, seconds in deliveries:
        path = f"renders/{key}.mp4"
        srt = f"assets/{key}.srt"
        vtt = f"assets/{key}.vtt"
        poster = f"assets/images/{key}-poster.jpg"
        shutil.copy2(revisions / "giao-phim" / filename, directory / path)
        shutil.copy2(revisions / "giao-phim" / srt_name, directory / srt)
        media.to_webvtt(directory / srt, directory / vtt)
        media.ffmpeg("-ss", "202.08", "-i", str(directory / path), "-vf", "scale=1280:-2",
                     "-frames:v", "1", "-q:v", "2", str(directory / poster))
        state["exports"].append({
            "id": key, "label": label, "path": path, "poster": poster, "seconds": seconds,
            "frames": seconds * 24, "subtitle": vtt, "srt": srt, "created": project.now(), "baseRevision": 1,
        })
    subtitle = state["exports"][-1]
    state["library"].append({
        "id": "sub-ariyana", "name": "Phụ đề bản có hậu truyện Ariyana.srt", "role": "subtitle",
        "kind": "subtitle", "path": subtitle["srt"], "preview": subtitle["subtitle"],
    })
    import_sound_sources(original, directory, state)
    project.save(directory, state, storyboard=True)
    print(f"Ariyana: {len(state['shots'])} shots, {len(state['exports'])} verified source releases.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    import_demo(parser.parse_args().source)
