"""Resolve continuity references and peer takes from the approved storyboard."""
from hashlib import sha256
from workshop import project
from workshop.project import WorkshopError


def groups(shot):
    return {row["id"]: row for row in shot.get("visualContinuity", [])}


def references(state, shot, *, include_canon=True, limit=3):
    ids = list(shot.get("references", []))
    keys = groups(shot)
    for peer in project.active_shots(state):
        if keys.keys() & groups(peer).keys():
            ids.extend(peer.get("references", []))
    if include_canon:
        ids.extend(asset["id"] for asset in state["library"]
                   if set(asset.get("continuityGroups", [])) & keys.keys()
                   and (asset.get("quality") or {}).get("status") != "block")
    result = []
    for ident in dict.fromkeys(ids):
        asset = project.image_ref(state, ident)
        if asset and asset.get("role") != "logo" and (asset.get("quality") or {}).get("status") != "block":
            result.append(asset)
    return result[:limit]


def description(shot):
    return "\n".join(f"{row['kind']} {key}: preserve {row['fixed']}; intentional variation: {row['variation']}"
                     for key,row in groups(shot).items())


def needs_anchor(state, shot):
    if shot.get("first"):
        return False
    identity = any(row["kind"] != "style" for row in groups(shot).values())
    return bool(identity or shot.get("references") or references(state, shot))


def peers(state, shot):
    seq = project.active_shots(state)
    here = next((i for i,row in enumerate(seq) if row["id"] == shot.get("id")), 0)
    candidates = []
    for i, row in enumerate(seq):
        if row["id"] == shot.get("id"):
            continue
        shared = bool(groups(shot).keys() & groups(row).keys() or
                      set(shot.get("references", [])) & set(row.get("references", [])))
        if not shared:
            # Legacy storyboards have no group IDs. Use adjacent takes as evidence only;
            # QC must verify the approved story requires the same subject.
            if groups(shot) or abs(i-here) != 1:
                continue
        take = project.selected_take(row)
        if not take:
            continue
        candidates.append((not shared, abs(i-here), row, take))
    candidates.sort(key=lambda row: row[:2])
    return [(row, take) for _,_,row,take in candidates[:2]]


def input_assets(directory, state, shot, kind, model, omni, *, image_target="first"):
    from workshop import brand

    def resolve(ident, role):
        asset = project.image_ref(state, ident)
        if not asset or asset.get("role") == brand.ROLE:
            if ident:
                raise WorkshopError(f"{shot['id']}: không tìm thấy ảnh hợp lệ cho {role}.",422)
            return None
        if (asset.get("quality") or {}).get("status") == "block":
            raise WorkshopError(f"{shot['id']}: ảnh {role} chưa qua QC.",422)
        return asset

    refs = references(state, shot, limit=None if kind == "frame" else 3)
    first = resolve(shot.get("first"), "first_frame")
    last = resolve(shot.get("last"), "last_frame")
    if last and not first:
        raise WorkshopError(f"{shot['id']}: cần khung đầu khi dùng khung cuối.",422)
    if kind != "frame" and needs_anchor(state, shot):
        raise WorkshopError(f"{shot['id']}: tạo hoặc chọn ảnh khung đầu trước khi tạo video.", 422)
    if kind == "frame" and shot.get("references") and not refs:
        raise WorkshopError(f"{shot['id']}: không có ảnh tham chiếu hợp lệ để tạo khung hình.", 422)
    assets = (
        [(asset, "environment_reference" if asset.get("role") == "location" else "subject_reference")
         for asset in refs] if kind == "frame" else
        [(asset, role) for asset,role in ((first,"first_frame"),(last,"last_frame")) if asset]
    )
    if kind == "frame" and image_target == "last":
        if not first:
            raise WorkshopError(f"{shot['id']}: chọn ảnh khung đầu trước khi tạo khung cuối.", 422)
        assets = [(first, "first_frame")] + [(asset, role) for asset, role in assets if asset['id'] != first['id']]
    manifest = []
    for asset,role in assets:
        path = project.local(directory, asset["path"])
        if not path.is_file():
            raise WorkshopError(f"{shot['id']}: thiếu tệp ảnh {asset['id']}.",422)
        manifest.append({"id":asset["id"],"role":role,"assetRole":asset.get("role"),
                         "sha256":sha256(path.read_bytes()).hexdigest()})
    paths = [project.local(directory,asset["path"]) for asset,_ in assets]
    mode = ("image_generation" if kind == "frame" else
            "first_last_frames" if last else "image_to_video" if first else "text_to_video")
    return mode, manifest, paths


def take_review_key(state, shot, take):
    from json import dumps
    related = [candidate["id"] for _,candidate in peers(state,shot)]
    refs = [asset["id"] for asset in references(state,shot)]
    return sha256(dumps([take["id"],shot.get("trim"),related,refs,groups(shot),
                         shot.get("continuity"),state.get("storyboardContentVersion")],
                         sort_keys=True).encode()).hexdigest()
