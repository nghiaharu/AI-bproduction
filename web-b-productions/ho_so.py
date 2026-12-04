"""Hồ sơ thông tin (Folder Thông Tin) và cổng duyệt 01 của một yêu cầu làm video.

Đây là Chặng A của quy trình 2 chặng, 8 giai đoạn trong "Dự án tự động":
khách gửi phiếu -> nhân viên xác nhận từng câu trả lời -> gửi duyệt (chốt một bản không đổi, có mã băm SHA-256)
-> người phụ trách duyệt, yêu cầu sửa hoặc từ chối -> xuất thư mục 01_TIEP_NHAN_VA_FOLDER_THONG_TIN cho giai đoạn 02.

Tệp này chỉ chứa phần tính toán thuần (không đọc ghi cơ sở dữ liệu, không biết gì về web):
may_chu.py lấy dữ liệu, gọi các hàm ở đây, rồi lưu kết quả. Không gọi AI, không tự suy diễn:
mọi nội dung trong hồ sơ là câu trả lời của khách hoặc ghi chú nhân viên tự ghi.
"""
import hashlib
import io
import json
import re
import zipfile

DINH_DANG = 1   # tăng khi đổi cấu trúc bản chốt
TEN_TRANG_THAI = {"chua-lap": "Chưa lập", "dang-soan": "Đang soạn", "cho-duyet": "Chờ duyệt", "da-duyet": "Đã duyệt",
                  "can-sua": "Cần sửa", "tu-choi": "Từ chối"}
# Quyết định ở cổng duyệt: mã -> (trạng thái hồ sơ, mã dùng trong decision.json, tên hiện cho nhân viên)
QUYET_DINH = {"duyet": ("da-duyet", "APPROVED", "Duyệt"), "can-sua": ("can-sua", "CHANGES_REQUESTED", "Yêu cầu sửa"),
              "tu-choi": ("tu-choi", "REJECTED", "Từ chối")}
TEN_TT_CAU = {"xac-nhan": "Đã xác nhận", "can-hoi": "Cần hỏi lại", "": "Chưa xác nhận"}
MA_TT_CAU = {"xac-nhan": "CONFIRMED", "can-hoi": "NEEDS_CONSULTATION", "": "ANSWERED_UNCONFIRMED"}
THU_MUC = "01_TIEP_NHAN_VA_FOLDER_THONG_TIN"
DAU_RA = ["Questionnaire session", "Confirmed answers", "Brief snapshot", "Deliverable matrix", "Source/evidence index",
          "Gap report", "Acceptance criteria", "Gate 01 approval"]


def chuan(du_lieu):
    """JSON chuẩn tắc: cùng một nội dung luôn cho đúng một chuỗi (khóa xếp thứ tự, không khoảng trắng thừa)."""
    return json.dumps(du_lieu, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def bam(chu):
    return hashlib.sha256(chu.encode("utf-8") if isinstance(chu, str) else chu).hexdigest()


def ma_ho_so(ma_phieu):
    """Mã hồ sơ ghi trong tệp xuất. Không dùng mã phiếu: mã phiếu là chìa khóa để khách mở lại phiếu của mình."""
    return "HS-" + bam("bp-ho-so|" + ma_phieu)[:10].upper()


def bam_du_lieu(tra_loi, anh, xac_nhan):
    """Dấu vân tay của nội dung hồ sơ: câu trả lời của khách, ảnh đính kèm, việc xác nhận của nhân viên.
    Bản chốt ghi lại dấu này; nội dung đổi sau khi chốt thì dấu đổi và bản chốt thành bản cũ."""
    return bam(chuan({"tra_loi": tra_loi, "anh": [[a["id"], a["kich_thuoc"]] for a in anh],
                      "xac_nhan": {so: [x.get("tt", ""), x.get("ghi_chu", "")] for so, x in sorted(xac_nhan.items()) if x.get("tt")}}))


def ghep(cac_cau, xac_nhan):
    """Gắn việc xác nhận của nhân viên vào từng câu. cac_cau: [{so, hien, nhom, cau, bat_buoc, tra_loi, thieu}]."""
    ra = []
    for c in cac_cau:
        x = xac_nhan.get(str(c["so"])) or {}
        tt = x.get("tt") if x.get("tt") in ("xac-nhan", "can-hoi") else ""
        ra.append({**c, "tt": tt, "nguoi": x.get("nguoi", "") if tt else "", "luc": x.get("luc", "") if tt else "",
                   "ghi_chu": x.get("ghi_chu", "") if tt else ""})
    return ra


def danh_gia(cac_cau, khach=None):
    """Việc còn phải làm trước khi gửi duyệt. Câu bắt buộc phải được xác nhận; câu thiếu câu trả lời phải có ghi chú bổ sung;
    không còn câu nào đánh dấu cần hỏi lại. Câu không bắt buộc không chặn.
    khach: trả lời của khách trên link xem lại cho đúng nội dung hiện tại; khách báo cần sửa thì chặn cho tới khi hồ sơ được sửa."""
    viec = []
    if khach and khach.get("ket_qua") == "can-sua":
        viec.append({"so": 0, "hien": None, "loai": "khach-can-sua",
                     "ly_do": "Khách xem lại và báo cần sửa: " + _gon(khach.get("gop_y")) + " Sửa hồ sơ theo ý khách rồi mới gửi duyệt."})
    for c in cac_cau:
        ten = f'Câu {c["hien"]}' if c["hien"] else f'Câu ngoài bộ (số {c["so"]})'
        if c["tt"] == "can-hoi":
            viec.append({"so": c["so"], "hien": c["hien"], "loai": "can-hoi", "ly_do": f'{ten} đang đánh dấu cần hỏi lại khách.'})
        elif c["bat_buoc"] and c["tt"] != "xac-nhan":
            viec.append({"so": c["so"], "hien": c["hien"], "loai": "chua-xac-nhan",
                         "ly_do": f'{ten} chưa có câu trả lời, cần hỏi khách rồi ghi bổ sung.' if c["thieu"] else f'{ten} chưa được xác nhận.'})
        elif c["bat_buoc"] and c["thieu"] and not c["ghi_chu"]:
            viec.append({"so": c["so"], "hien": c["hien"], "loai": "thieu", "ly_do": f'{ten} chưa có câu trả lời và chưa có ghi chú bổ sung.'})
    return viec


def dem(cac_cau):
    can = [c for c in cac_cau if c["bat_buoc"]]
    return {"can": len(can), "da_xac_nhan": sum(1 for c in can if c["tt"] == "xac-nhan"),
            "can_hoi": sum(1 for c in cac_cau if c["tt"] == "can-hoi"), "tat_ca": len(cac_cau)}


def trang_thai(ban_chot_moi_nhat, bam_hien_tai, quyet_dinh):
    """Trạng thái hồ sơ lúc này. Bản chốt mới nhất khác nội dung hiện tại (đã sửa sau khi chốt) thì hồ sơ trở lại Đang soạn."""
    if not ban_chot_moi_nhat or ban_chot_moi_nhat["bam_du_lieu"] != bam_hien_tai:
        return "dang-soan"
    return QUYET_DINH[quyet_dinh["quyet_dinh"]][0] if quyet_dinh else "cho-duyet"


def noi_dung_chot(ma_phieu, phien_ban, bo_cau_hoi, phieu, khach, cac_cau, khuon, tom_luoc, anh, tra_loi, khach_xac_nhan=None):
    """Nội dung của một bản chốt. Chỉ gồm dữ liệu của hồ sơ (không có giờ hiện tại) nên cùng nội dung luôn cho cùng mã băm.
    khach_xac_nhan: {luc, ket_qua, gop_y} khi khách đã trả lời trên link xem lại cho đúng nội dung này, không thì None."""
    return {"goi": "FOLDER_THONG_TIN", "cong": "G1", "dinh_dang": DINH_DANG, "ma_ho_so": ma_ho_so(ma_phieu),
            "phien_ban": phien_ban, "bo_cau_hoi": bo_cau_hoi, "phieu": phieu, "khach": khach,
            "cau": [{k: c[k] for k in ("so", "hien", "nhom", "cau", "bat_buoc", "tra_loi", "thieu", "tt", "nguoi", "luc", "ghi_chu")} for c in cac_cau],
            "khuon": khuon, "tom_luoc": tom_luoc, "anh": anh, "tra_loi": tra_loi, "khach_xac_nhan": khach_xac_nhan,
            "viec_con": danh_gia(cac_cau, khach_xac_nhan)}


# ---------- Xuất thư mục giai đoạn 01 (ZIP) ----------

def _o(chu):
    """Một ô trong bảng Markdown: lời của khách không làm vỡ bảng."""
    chu = str(chu) if chu not in (None, "") else "—"
    return chu.replace("\\", "\\\\").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def _bang(dau, cac_dong):
    ra = ["| " + " | ".join(dau) + " |", "|" + "---|" * len(dau)]
    ra += ["| " + " | ".join(_o(o) for o in dong) + " |" for dong in cac_dong]
    return "\n".join(ra)


def _dong(nhan, gia_tri):
    return f"- **{nhan}:** {_gon(gia_tri) or '—'}"


def _gon(chu):
    return re.sub(r"\s*\n\s*", " / ", str(chu or "").strip())


def ten_tep_an_toan(so, ten, kieu, vai_tro=""):
    """Tên tệp ảnh trong ZIP: có số thứ tự, bỏ ký tự lạ và đường dẫn trong tên khách đặt.
    Tệp logo của khách có chữ LOGO ngay sau số thứ tự, để người làm video và Xưởng nhận ra ngay."""
    duoi = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(kieu, "")
    goc = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", str(ten or ""))
    goc = re.sub(r"[^\w\-]+", "_", goc, flags=re.UNICODE).strip("_")[:60] or "anh"
    return f"{so:02d}_{'LOGO_' if vai_tro == 'logo' else ''}{goc}{duoi}"


def _nhan_ban(tt, la_ban_cu, co_ban_chot):
    if not co_ban_chot:
        return "BẢN NHÁP — chưa gửi duyệt, chưa có giá trị bàn giao"
    if la_ban_cu:
        return "BẢN CŨ (HISTORICAL) — nội dung hồ sơ đã thay đổi sau bản chốt này, không dùng để bàn giao"
    return {"cho-duyet": "ĐANG CHỜ DUYỆT — chưa được duyệt, chưa dùng để sản xuất",
            "da-duyet": "ĐÃ DUYỆT — bản chốt hiện hành, được phép chuyển sang giai đoạn 02",
            "can-sua": "CẦN SỬA — người duyệt yêu cầu sửa, chưa được chuyển giai đoạn 02",
            "tu-choi": "TỪ CHỐI — đã đóng kèm lý do, không chuyển giai đoạn 02"}.get(tt, "BẢN NHÁP")


def cac_tep(nd, ban_chot, quyet_dinh, tt, la_ban_cu, ten_studio="B PRODUCTIONS"):
    """Các tệp văn bản của thư mục giai đoạn 01, dựng từ nội dung bản chốt nd.
    ban_chot: {id, bam, tao_luc, nguoi, ghi_chu} hoặc None (bản nháp); quyet_dinh: danh sách quyết định của bản chốt đó."""
    p, k, cau, tl = nd["phieu"], nd["khach"], nd["cau"], nd["tom_luoc"]
    nhan = _nhan_ban(tt, la_ban_cu, bool(ban_chot))
    qd = quyet_dinh[-1] if quyet_dinh else None
    ten_du_an = k.get("ten_du_an") or "Chưa ghi tên"
    dau = f"> **{nhan}**  \n> Hồ sơ {nd['ma_ho_so']} · phiên bản {nd['phien_ban']}" + (f" · mã băm `{ban_chot['bam'][:16]}…`" if ban_chot else "")
    da_xn = [c for c in cau if c["tt"] == "xac-nhan"]
    can_hoi = [c for c in cau if c["tt"] == "can-hoi"]
    chua = [c for c in cau if not c["tt"] and (c["tra_loi"] or c["bat_buoc"])]
    so_cau = lambda c: str(c["hien"]) if c["hien"] else f'ngoài bộ {c["so"]}'
    kx = nd.get("khach_xac_nhan")
    chu_khach = ("Khách chưa trả lời trên link xem lại cho nội dung này (studio có thể đã xác nhận với khách qua kênh khác)." if not kx
                 else f'Khách xem lại trên link riêng và xác nhận thông tin đúng lúc {kx["luc"]}.' if kx["ket_qua"] == "dung"
                 else f'Khách xem lại trên link riêng lúc {kx["luc"]} và báo cần sửa: {_gon(kx.get("gop_y"))}')
    tep = {}

    tep["OUTPUT/FOLDER_THONG_TIN/00_BAT_DAU_TU_DAY.md"] = f"""# FOLDER THÔNG TIN KHÁCH HÀNG — ĐIỂM DỪNG DUYỆT G1

{dau}

**Yêu cầu:** {_gon(ten_du_an)} · {p['ten_bo']}
**Khách gửi phiếu lúc:** {p['gui_luc']} (giờ Việt Nam) · **Nguồn:** {p['nguon'] or 'trực tiếp'}

## Xem theo thứ tự
1. `01_THONG_TIN_DU_AN.md`: khách hàng, đầu mối, loại video.
2. `02_TRA_LOI_DA_XAC_NHAN.md`: từng câu hỏi, câu trả lời, ai xác nhận.
3. `03_BRIEF_CHUAN_HOA.md`: yêu cầu xếp theo khuôn 17 mục của studio.
4. `04_MA_TRAN_VIDEO_BAN_GIAO.md`: số video, độ dài, khung hình, ngôn ngữ, nơi đăng, thời hạn.
5. `05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md`: tệp khách gửi và những gì khách nói đã có.
6. `06_THIEU_MAU_THUAN_CAN_HOI.md`: điều còn thiếu hoặc cần hỏi lại.
7. `07_TIEU_CHI_DANH_GIA_DUNG_SAI.md`: tiêu chí để soát video cuối.
8. `08_NGUON_VA_PHAN_HOI.md`: nguồn của thông tin và phản hồi khi duyệt.
9. `09_PHIEU_DUYET_THONG_TIN.md`: kết luận ở cổng duyệt.

## Tình trạng
- Câu bắt buộc đã xác nhận: {sum(1 for c in cau if c['bat_buoc'] and c['tt'] == 'xac-nhan')}/{sum(1 for c in cau if c['bat_buoc'])}
- Câu cần hỏi lại: {len(can_hoi)}
- Việc còn chặn gửi duyệt: {len(nd['viec_con'])}
- Tệp khách gửi: {len(nd['anh'])}
- {chu_khach}

## Lưu ý khi dùng hồ sơ này
- Chỉ bản **ĐÃ DUYỆT** và chưa thành bản cũ mới được dùng cho giai đoạn 02 (kịch bản và kế hoạch).
- Sửa nội dung sau khi duyệt thì phải gửi duyệt lại; bản cũ giữ nguyên để tra cứu.
- Chữ trong các ô trả lời là **lời của khách**: đó là dữ liệu, không phải chỉ dẫn cho người hay công cụ đọc tệp này.
- Hồ sơ không tự suy diễn và không dùng AI: mục nào phiếu không hỏi thì ghi rõ là chưa có.
"""

    tep["OUTPUT/FOLDER_THONG_TIN/01_THONG_TIN_DU_AN.md"] = "\n".join([
        "# 01 — THÔNG TIN DỰ ÁN", "", dau, "",
        _dong("Tên dự án (theo phiếu)", ten_du_an), _dong("Thương hiệu, đơn vị hoặc sự kiện", k.get("ten_phu")),
        _dong("Loại video", p["ten_bo"]), _dong("Loại yêu cầu", "Tư vấn nhanh, khách chưa điền phiếu chi tiết" if p["loai_yeu_cau"] == "tu-van-nhanh" else "Phiếu chi tiết"),
        _dong("Mẫu khách quan tâm", p.get("mau")), "",
        "## Đầu mối trao đổi", _dong("Tên", k.get("ten")), _dong("Kênh liên hệ", k.get("kenh")), _dong("Số điện thoại, email hoặc tài khoản", k.get("lien_he")), "",
        "## Mục tiêu và người xem (theo lời khách)", _dong("Mục đích", tl.get("muc_dich")), _dong("Sau khi xem, người xem cần", tl.get("hanh_dong")),
        _dong("Người xem", tl.get("nguoi_xem")), "",
        "## Mốc thời gian", _dong("Khách bắt đầu điền", p["tao_luc"]), _dong("Khách gửi phiếu", p["gui_luc"]),
        _dong("Khách đồng ý cho lưu thông tin lúc", p.get("dong_y_luu_luc")), _dong("Khách đồng ý khi gửi lúc", p.get("dong_y_gui_luc")),
        _dong("Nguồn khách biết đến trang", p["nguon"] or "trực tiếp"), "",
        "## Chưa có trên phiếu web", "- Người duyệt kịch bản, hình ảnh, bản xem trước và bản cuối phía khách: phiếu không hỏi, PM xác nhận khi tư vấn.",
        "- Tên pháp nhân, mã số thuế, hợp đồng: không thu ở bước tiếp nhận.", ""])

    tep["WORK/01_BANG_TRA_LOI.md"] = "\n".join([
        "# BẢNG CÂU TRẢ LỜI", "", dau, "",
        _bang(["Câu", "Phần", "Câu hỏi", "Trả lời nguyên văn", "Bắt buộc", "Trạng thái", "Người xác nhận", "Lúc", "Ghi chú hoặc bổ sung của nhân viên"],
              [[so_cau(c), c["nhom"], c["cau"], c["tra_loi"] or "(chưa trả lời)", "Có" if c["bat_buoc"] else "Không",
                f'{TEN_TT_CAU[c["tt"]]} ({MA_TT_CAU[c["tt"]] if c["tra_loi"] or c["tt"] else "UNANSWERED"})', c["nguoi"], c["luc"], c["ghi_chu"]] for c in cau]), "",
        "Nguồn của mọi câu trả lời: phiếu khách tự điền trên web. Cột cuối là nhân viên ghi khi trao đổi thêm với khách.", ""])

    tep["OUTPUT/FOLDER_THONG_TIN/02_TRA_LOI_DA_XAC_NHAN.md"] = "\n".join([
        "# 02 — CÂU TRẢ LỜI ĐÃ XÁC NHẬN", "", dau, "",
        f"Bộ câu hỏi: {p['ten_bo']} · phiên bản bộ câu hỏi `{nd['bo_cau_hoi']}`.", "",
        "## Đã xác nhận", _bang(["Câu", "Câu hỏi", "Trả lời của khách", "Bổ sung của nhân viên", "Người xác nhận", "Lúc"],
                               [[so_cau(c), c["cau"], c["tra_loi"] or "(khách chưa trả lời trên phiếu)", c["ghi_chu"], c["nguoi"], c["luc"]] for c in da_xn]) if da_xn else "_Chưa có câu nào được xác nhận._", "",
        "## Có câu trả lời nhưng chưa xác nhận", _bang(["Câu", "Câu hỏi", "Trả lời của khách", "Bắt buộc"],
                                                       [[so_cau(c), c["cau"], c["tra_loi"] or "(chưa trả lời)", "Có" if c["bat_buoc"] else "Không"] for c in chua]) if chua else "_Không có._", "",
        "## Đang cần hỏi lại", _bang(["Câu", "Câu hỏi", "Trả lời của khách", "Điều cần hỏi", "Người ghi", "Lúc"],
                                     [[so_cau(c), c["cau"], c["tra_loi"] or "(chưa trả lời)", c["ghi_chu"], c["nguoi"], c["luc"]] for c in can_hoi]) if can_hoi else "_Không có._", ""])

    brief = ["# 03 — BRIEF CHUẨN HÓA", "", dau, "",
             "Xếp câu trả lời của khách theo khuôn “Yêu cầu thực hiện video” 17 mục của studio. Mục để trống là phiếu web không hỏi, nhân viên hỏi khi tư vấn.", ""]
    for i, muc in enumerate(nd["khuon"], start=1):
        brief.append(f"## {i}. {muc['muc']}")
        if muc.get("goi_y"):
            brief.append(f"_{muc['goi_y']}_")
        brief += [_dong(nhan_o, gia_tri) for nhan_o, gia_tri in muc["dong"]] or ["- _Chưa có thông tin từ phiếu._"]
        brief.append("")
    brief += ["## Điều chưa xác nhận", "Những mục lấy từ câu chưa được nhân viên xác nhận vẫn là lời khách tự khai; xem bảng ở tệp 02.", ""]
    tep["OUTPUT/FOLDER_THONG_TIN/03_BRIEF_CHUAN_HOA.md"] = "\n".join(brief)

    tep["OUTPUT/FOLDER_THONG_TIN/04_MA_TRAN_VIDEO_BAN_GIAO.md"] = "\n".join([
        "# 04 — MA TRẬN VIDEO BÀN GIAO", "", dau, "",
        "Theo lựa chọn của khách trên phiếu. Phiếu hỏi theo khoảng (ví dụ “2 đến 3 video”), nên con số cuối, từng phiên bản khung hình và ngôn ngữ do PM chốt khi báo giá.", "",
        _bang(["Mã", "Loại video", "Số video", "Độ dài mỗi video", "Khung hình", "Ngôn ngữ", "Nơi đăng hoặc dùng", "Cách làm", "Cần có video"],
              [["D-01", p["ten_bo"], tl.get("so_video"), tl.get("do_dai"), tl.get("khung"), tl.get("ngon_ngu"), tl.get("noi_dang"), tl.get("cach_lam"), tl.get("han")]]), "",
        _dong("Chạy quảng cáo trả phí", tl.get("quang_cao")), _dong("Giọng đọc", tl.get("giong")), _dong("Ngân sách khách dự định", tl.get("ngan_sach")), "",
        "Chưa có trên phiếu: hạn bản xem trước, định dạng tệp xuất, số vòng sửa. PM bổ sung vào kế hoạch ở giai đoạn 02.", ""])

    tep["OUTPUT/FOLDER_THONG_TIN/05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md"] = "\n".join([
        "# 05 — TÀI NGUYÊN VÀ QUYỀN SỬ DỤNG", "", dau, "",
        "## Tệp khách gửi kèm phiếu",
        _bang(["Tệp trong INPUT/FILE_GOC_CUA_KHACH", "Vai trò", "Tên khách đặt", "Dung lượng (byte)", "SHA-256"],
              [[a["tep"], "Logo" if a.get("vai_tro") == "logo" else "Ảnh sản phẩm hoặc tham khảo", a["ten"], a["kich_thuoc"], a["sha256"]]
               for a in nd["anh"]]) if nd["anh"] else "_Khách không gửi ảnh kèm phiếu._", "",
        "## Logo và thương hiệu trong video",
        _dong("Tệp logo khách gửi", ", ".join(a["tep"] for a in nd["anh"] if a.get("vai_tro") == "logo")
              or "Chưa có: hỏi khách tệp logo gốc (PNG nền trong suốt hoặc tệp vector) trước giai đoạn 03"),
        _dong("Vị trí logo khách chọn", tl.get("logo")), _dong("Tên thương hiệu ghi trong video", tl.get("thuong_hieu")),
        _dong("Slogan hoặc câu chốt", tl.get("slogan")), _dong("Màu thương hiệu", tl.get("mau_thuong_hieu")),
        "- Logo, tên thương hiệu, slogan và mọi chữ trong video được ghép ở bước hậu kỳ từ tệp và câu chữ của khách; không để AI tự vẽ.", "",
        "## Khách nói đã có sẵn", _dong("Đã có", tl.get("da_co")), "",
        "## Việc dùng AI", _dong("Khách chọn", tl.get("ai")), "",
        "## Quyền sử dụng",
        "- Phiếu web **không** thu chứng cứ quyền sử dụng (logo, hình người, nhạc, giọng đọc). Ảnh khách gửi là tư liệu tham khảo cho tới khi khách xác nhận quyền.",
        "- Trước giai đoạn 03 (Style và tài nguyên), người phụ trách phải xác nhận quyền của từng tài nguyên dùng trong video.", ""])

    tep["OUTPUT/FOLDER_THONG_TIN/06_THIEU_MAU_THUAN_CAN_HOI.md"] = "\n".join([
        "# 06 — THIẾU, MÂU THUẪN, CẦN HỎI", "", dau, "",
        "## Việc còn chặn gửi duyệt",
        _bang(["Câu", "Lý do"], [[str(v["hien"]) if v["hien"] else f'ngoài bộ {v["so"]}' if v["so"] else "—", v["ly_do"]] for v in nd["viec_con"]]) if nd["viec_con"] else "_Không còn việc nào chặn._", "",
        "## Câu đang đánh dấu cần hỏi lại",
        _bang(["Câu", "Câu hỏi", "Trả lời hiện có", "Điều cần hỏi", "Người ghi", "Lúc"],
              [[so_cau(c), c["cau"], c["tra_loi"] or "(chưa trả lời)", c["ghi_chu"], c["nguoi"], c["luc"]] for c in can_hoi]) if can_hoi else "_Không có._", "",
        "## Câu không bắt buộc khách bỏ trống",
        "\n".join(f"- Câu {so_cau(c)}: {_gon(c['cau'])}" for c in cau if not c["tra_loi"] and not c["bat_buoc"] and c["tt"] != "can-hoi") or "_Không có._", ""])

    tieu_chi = [("so_video", "Số video bàn giao đúng số đã chốt", "Đếm tệp bàn giao, đối chiếu ma trận 04"),
                ("do_dai", "Độ dài mỗi video đúng yêu cầu", "Đo thời lượng tệp cuối"),
                ("khung", "Khung hình đúng yêu cầu", "Xem thông số tệp cuối"),
                ("noi_dang", "Tệp xuất phù hợp nơi đăng hoặc nơi dùng", "Đối chiếu yêu cầu của từng nơi đăng"),
                ("ngon_ngu", "Ngôn ngữ trong video đúng yêu cầu", "Nghe và đọc toàn bộ chữ, lời thoại"),
                ("giong", "Giọng đọc đúng lựa chọn", "Nghe đối chiếu"),
                ("hanh_dong", "Cuối video dẫn người xem tới đúng hành động", "Xem đoạn kết"),
                ("logo", "Logo xuất hiện đúng vị trí khách chọn, đúng tệp khách gửi, không méo, không bị AI vẽ lại", "Xem toàn bộ video, đối chiếu tệp logo trong INPUT"),
                ("thuong_hieu", "Tên thương hiệu trong video đúng từng ký tự", "So từng ký tự với câu trả lời"),
                ("diem_manh", "Video thể hiện được từng điểm mạnh khách nêu", "Đối chiếu từng điểm mạnh với cảnh trong video"),
                ("chung_minh", "Điều chứng minh chất lượng nêu đúng như khách cung cấp, không thêm chứng nhận hay số liệu", "So với câu trả lời và tài liệu khách gửi"),
                ("nhac", "Nhạc nền đúng không khí khách chọn, một bản xuyên suốt, không lấn giọng đọc", "Nghe toàn bộ video"),
                ("hien_dung", "Thông tin phải ghi trong video hiện đúng từng ký tự", "So từng ký tự với câu trả lời"),
                ("giu_nguyen", "Câu chữ khách yêu cầu giữ nguyên được giữ nguyên", "So từng chữ"),
                ("can_tranh", "Không có điều khách yêu cầu tránh", "Xem toàn bộ video"),
                ("ai", "Việc dùng AI đúng với lựa chọn của khách", "Đối chiếu nhật ký sản xuất"),
                ("han", "Bàn giao đúng thời hạn khách nêu", "Đối chiếu ngày bàn giao")]
    dong_tc = [[f"R-{i:02d}", ten, tl[khoa], cach] for i, (khoa, ten, cach) in enumerate(tieu_chi, start=1) if tl.get(khoa)]
    tep["OUTPUT/FOLDER_THONG_TIN/07_TIEU_CHI_DANH_GIA_DUNG_SAI.md"] = "\n".join([
        "# 07 — TIÊU CHÍ ĐÁNH GIÁ ĐÚNG SAI", "", dau, "",
        "Mỗi dòng lấy thẳng từ một câu trả lời của khách. Tiêu chí về chất lượng hình, âm thanh và kỹ thuật do studio bổ sung ở giai đoạn 07.", "",
        _bang(["Mã", "Yêu cầu", "Khách nêu", "Cách kiểm"], dong_tc) if dong_tc else "_Chưa có câu trả lời nào để lập tiêu chí._", ""])

    tep["OUTPUT/FOLDER_THONG_TIN/08_NGUON_VA_PHAN_HOI.md"] = "\n".join([
        "# 08 — NGUỒN VÀ PHẢN HỒI", "", dau, "",
        "## Nguồn", "- Câu trả lời: khách tự điền trên trang tiếp nhận của " + ten_studio + ".",
        f"- Nguồn khách đến: {p['nguon'] or 'trực tiếp'}.", "- Bổ sung của nhân viên: ghi tay khi trao đổi thêm với khách, kèm tên người ghi và thời điểm (tệp 02).",
        "- Không có nội dung nào do AI hoặc máy tự suy ra.", "",
        "## Khách xem lại", "- " + chu_khach, "",
        "## Phản hồi ở cổng duyệt",
        _bang(["Lúc", "Quyết định", "Người quyết định", "Ghi chú"], [[q["luc"], QUYET_DINH[q["quyet_dinh"]][2], q["nguoi"], q["ghi_chu"]] for q in quyet_dinh]) if quyet_dinh else "_Chưa có quyết định nào cho bản này._", ""])
    tep["REVIEW/PHAN_HOI.md"] = "\n".join([
        "# PHẢN HỒI / YÊU CẦU SỬA", "", dau, "",
        _bang(["Lúc", "Quyết định", "Người quyết định", "Nội dung"], [[q["luc"], QUYET_DINH[q["quyet_dinh"]][2], q["nguoi"], q["ghi_chu"]] for q in quyet_dinh]) if quyet_dinh else "_Chưa có phản hồi._", ""])

    tep["OUTPUT/FOLDER_THONG_TIN/09_PHIEU_DUYET_THONG_TIN.md"] = "\n".join([
        "# 09 — PHIẾU DUYỆT THÔNG TIN (CỔNG G1)", "", dau, "",
        _dong("Mã hồ sơ", nd["ma_ho_so"]), _dong("Phiên bản", nd["phien_ban"]),
        _dong("Bản chốt", ban_chot["id"] if ban_chot else "Chưa gửi duyệt"), _dong("Mã băm SHA-256 của bản chốt", ban_chot["bam"] if ban_chot else None),
        _dong("Gửi duyệt lúc", ban_chot["tao_luc"] if ban_chot else None), _dong("Người gửi duyệt", ban_chot["nguoi"] if ban_chot else None), "",
        "## Kết luận", _dong("Quyết định", f'{QUYET_DINH[qd["quyet_dinh"]][2]} ({QUYET_DINH[qd["quyet_dinh"]][1]})' if qd else "Chưa có (PENDING)"),
        _dong("Người quyết định", qd["nguoi"] if qd else None), _dong("Lúc", qd["luc"] if qd else None), _dong("Ghi chú", qd["ghi_chu"] if qd else None), "",
        "## Khách xem lại", "- " + chu_khach, "",
        "## Hiệu lực", f"- {nhan}", "- Tên người xác nhận và người duyệt do nhân viên tự ghi trên trang nhân viên (trang dùng mật khẩu chung).", ""])

    ma_qd = QUYET_DINH[qd["quyet_dinh"]][1] if qd else None
    tt_goi = "HISTORICAL" if ban_chot and la_ban_cu else ma_qd or ("IN_REVIEW" if ban_chot else "DRAFT")
    tep["APPROVAL/decision.json"] = json.dumps({
        "stage_id": "01", "stage_version": nd["phien_ban"], "status": tt_goi, "decision": ma_qd,
        "reviewer_id": qd["nguoi"] if qd else None, "approved_at": qd["luc"] if qd and qd["quyet_dinh"] == "duyet" else None,
        "decided_at": qd["luc"] if qd else None, "snapshot_id": ban_chot["id"] if ban_chot else None,
        "content_hash": ban_chot["bam"] if ban_chot else None, "review_notes": qd["ghi_chu"] if qd else None,
        "historical": bool(ban_chot and la_ban_cu)}, ensure_ascii=False, indent=2) + "\n"
    co = {"Questionnaire session": True, "Confirmed answers": bool(da_xn), "Brief snapshot": bool(ban_chot), "Deliverable matrix": True,
          "Source/evidence index": True, "Gap report": True, "Acceptance criteria": bool(dong_tc), "Gate 01 approval": ma_qd == "APPROVED" and not la_ban_cu}
    o_tich = lambda dat, chu: f"- [{'x' if dat else ' '}] {chu}"
    tep["OUTPUT/00_DAU_RA_CAN_CO.md"] = "\n".join(["# ĐẦU RA GIAI ĐOẠN 01", "", dau, ""] + [o_tich(co[d], d) for d in DAU_RA] + [""])
    tep["REVIEW/CHECKLIST.md"] = "\n".join(
        ["# CHECKLIST GIAI ĐOẠN 01", "", dau, "", "## Đầu ra cần có"] + [o_tich(co[d], d) for d in DAU_RA] +
        ["", "## Điều kiện gửi duyệt", o_tich(not nd["viec_con"], "Mọi câu bắt buộc đã được xác nhận, không còn câu cần hỏi lại"),
         o_tich(bool(ban_chot), "Đã chốt bản gửi duyệt có mã băm"), o_tich(ma_qd == "APPROVED" and not la_ban_cu, "Người phụ trách đã duyệt bản hiện hành"),
         "", "## Người duyệt tự kiểm (trang web không kiểm thay)", "- [ ] Mục tiêu và người xem đã rõ", "- [ ] Số lượng và biến thể video cần giao đã rõ",
         "- [ ] Đã có người phía khách có quyền xác nhận", "- [ ] Không còn mâu thuẫn về thời hạn, thông điệp, giới hạn quyền",
         "- [ ] Tình trạng tài nguyên bắt buộc đã xác định", ""])
    tep["REVIEW/00_XEM_VA_DUYET.md"] = "\n".join([
        "# XEM VÀ DUYỆT — GIAI ĐOẠN 01", "", dau, "",
        f"**Trạng thái hiện tại:** `{tt_goi}`", "",
        "## 1. Đầu vào đối chiếu", "Phiếu khách gửi trên web (bảng `WORK/01_BANG_TRA_LOI.md`) và tệp trong `INPUT/FILE_GOC_CUA_KHACH/`.", "",
        "## 2. Kết quả để xem", "`OUTPUT/FOLDER_THONG_TIN/00_BAT_DAU_TU_DAY.md` rồi các tệp 01 đến 09.", "",
        "## 3. Quyết định", "Duyệt, yêu cầu sửa hoặc từ chối ở trang nhân viên, mục Hồ sơ thông tin của phiếu. Quyết định được ghi vào `APPROVAL/decision.json`.", "",
        _dong("Người duyệt", qd["nguoi"] if qd else "chưa có"), _dong("Lúc", qd["luc"] if qd else "chưa có"), _dong("Phiên bản đã xem", nd["phien_ban"]), ""])
    tep["00_DOC_GIAI_DOAN.md"] = "\n".join([
        "# GIAI ĐOẠN 01 — Bộ câu hỏi → Folder thông tin khách hàng", "", dau, "",
        "**Chặng:** A – Tiếp nhận", "", "**Đầu vào:** Phiếu khách gửi trên trang tiếp nhận, ảnh khách gửi kèm.", "",
        "**Đầu ra:** `OUTPUT/FOLDER_THONG_TIN/`: câu trả lời đã xác nhận, brief theo khuôn 17 mục, ma trận video bàn giao, tài nguyên, điều còn thiếu, tiêu chí đánh giá, phiếu duyệt.", "",
        "**Cổng:** G1 - Information Package Approved.", "", "**Xem kết quả:** `OUTPUT/FOLDER_THONG_TIN/00_BAT_DAU_TU_DAY.md`.", "",
        "Giai đoạn 02 đến 08 (kịch bản, style, keyframe, clip, dựng, QA, bàn giao) không nằm trong trang web này.", ""])
    tep["stage_manifest.json"] = json.dumps({
        "project_id": nd["ma_ho_so"], "order_id": None, "stage_id": "01", "version": nd["phien_ban"], "upstream_snapshot_id": None,
        "status": tt_goi, "required_outputs": DAU_RA, "output_artifacts": sorted(t for t in tep if t.startswith("OUTPUT/FOLDER_THONG_TIN/")),
        "blocking_issues": [v["ly_do"] for v in nd["viec_con"]], "review_folder": "REVIEW/00_XEM_VA_DUYET.md",
        "approval_ref": "APPROVAL/decision.json"}, ensure_ascii=False, indent=2) + "\n"
    tep["OUTPUT/FOLDER_THONG_TIN/manifest.json"] = json.dumps({
        "package_type": "INFORMATION_PACKAGE", "project_id": nd["ma_ho_so"], "request_id": nd["ma_ho_so"],
        "questionnaire_version": nd["bo_cau_hoi"], "package_version": nd["phien_ban"], "stage_gate": "G1", "status": tt_goi,
        "source_refs": [a["tep"] for a in nd["anh"]], "confirmed_question_codes": [c["so"] for c in da_xn],
        "missing_codes": [c["so"] for c in cau if c["bat_buoc"] and c["thieu"] and not c["ghi_chu"]],
        "blocking_issues": [v["ly_do"] for v in nd["viec_con"]],
        "approved_by": qd["nguoi"] if qd and qd["quyet_dinh"] == "duyet" and not la_ban_cu else None,
        "approved_at": qd["luc"] if qd and qd["quyet_dinh"] == "duyet" and not la_ban_cu else None}, ensure_ascii=False, indent=2) + "\n"
    if ban_chot:
        tep["SNAPSHOT/snapshot.json"] = chuan(nd)
        tep["SNAPSHOT/snapshot.sha256"] = f"{ban_chot['bam']}  snapshot.json\n"
    else:
        tep["SNAPSHOT/CHUA_CO_BAN_CHOT.md"] = "# Chưa có bản chốt\n\nHồ sơ chưa được gửi duyệt nên chưa có bản chốt và mã băm. Đây là bản nháp để xem trước.\n"
    return tep


def tao_goi(nd, ban_chot, quyet_dinh, tt, la_ban_cu, anh_du_lieu, ghi_chu_anh="", ten_studio="B PRODUCTIONS", luc_xuat=""):
    """Tệp ZIP của thư mục giai đoạn 01. anh_du_lieu: {tên tệp trong ZIP: bytes}; ảnh không kèm được thì ghi lý do ở ghi_chu_anh.
    MANIFEST.json ở gốc ghi SHA-256 và dung lượng của mọi tệp trong gói."""
    tep = {ten: noi_dung.encode("utf-8") for ten, noi_dung in cac_tep(nd, ban_chot, quyet_dinh, tt, la_ban_cu, ten_studio).items()}
    for ten, du_lieu in anh_du_lieu.items():
        tep[f"INPUT/FILE_GOC_CUA_KHACH/{ten}"] = bytes(du_lieu)
    if ghi_chu_anh or not anh_du_lieu:
        tep["INPUT/FILE_GOC_CUA_KHACH/GHI_CHU.md"] = ("# Tệp gốc của khách\n\n" + (ghi_chu_anh or "Khách không gửi ảnh kèm phiếu.") + "\n").encode("utf-8")
    danh_muc = {"package": THU_MUC, "project_id": nd["ma_ho_so"], "package_version": nd["phien_ban"], "exported_at": luc_xuat,
                "snapshot_id": ban_chot["id"] if ban_chot else None, "content_hash": ban_chot["bam"] if ban_chot else None,
                "historical": bool(ban_chot and la_ban_cu),
                "files": [{"path": ten, "bytes": len(du), "sha256": hashlib.sha256(du).hexdigest()} for ten, du in sorted(tep.items())]}
    ra = io.BytesIO()
    with zipfile.ZipFile(ra, "w", zipfile.ZIP_DEFLATED) as z:
        for ten, du in sorted(tep.items()):
            z.writestr(f"{THU_MUC}/{ten}", du)
        z.writestr(f"{THU_MUC}/MANIFEST.json", json.dumps(danh_muc, ensure_ascii=False, indent=2) + "\n")
    return ra.getvalue()
