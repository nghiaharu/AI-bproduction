"""Web tiếp nhận yêu cầu làm video của B Productions (8 loại video, mỗi loại một bộ câu hỏi).

Một máy chủ duy nhất: phục vụ trang khách, lưu phiếu, nhận ảnh sản phẩm,
và trang nhân viên (xem phiếu, số liệu, tải Excel).

Chạy thử:  uvicorn may_chu:app --port 8000
Dữ liệu:   SQLite trong thư mục du-lieu/ (mặc định), hoặc PostgreSQL nếu đặt DATABASE_URL.
"""
import base64
import hashlib
import html
import hmac
import io
import json
import mimetypes
import os
import re
import asyncio
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
import warnings
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

import ho_so
import ma_qr
import the_qr

GOC = Path(__file__).resolve().parent

# Đọc tệp .env đặt cạnh tệp này (nếu có), không ghi đè biến môi trường đã đặt sẵn.
if (GOC / ".env").exists():
    for _dong in (GOC / ".env").read_text(encoding="utf-8-sig").splitlines():
        _ten, _dau, _gia_tri = _dong.strip().partition("=")
        if _dau and _ten and not _ten.startswith("#"):
            os.environ.setdefault(_ten.strip(), _gia_tri.strip().strip('"'))
WEB = GOC / "web"
# Python 3.12 trên Vercel không tự biết các đuôi này và trả "application/octet-stream".
for _kieu, _duoi in (("image/webp", ".webp"), ("font/woff2", ".woff2"), ("font/woff", ".woff"), ("video/mp4", ".mp4"),
                     ("video/webm", ".webm"), ("image/svg+xml", ".svg"), ("text/javascript", ".js"), ("text/css", ".css")):
    mimetypes.add_type(_kieu, _duoi)
# Bộ câu hỏi gốc trong mã. Nhân viên sửa trên trang nhân viên thì bản sửa lưu trong cơ sở dữ liệu và được dùng thay bản gốc.
BO_GOC = json.loads((GOC / "cau_hoi.json").read_text(encoding="utf-8"))
BO_GOC["phien_ban"] = "goc-" + str(BO_GOC.get("phien_ban", ""))
# Video mẫu gốc trong mã. Nhân viên thêm, sửa, ẩn video mẫu ở trang nhân viên thì danh sách mới lưu trong cơ sở dữ liệu.
# MAU gồm cả mẫu đã ẩn (để đọc phiếu cũ); khách chỉ thấy mau_dang_hien().
MAU_GOC = json.loads((GOC / "mau.json").read_text(encoding="utf-8"))
MAU, MAU_PHIEN_BAN = MAU_GOC, "goc"


def doc_danh_gia(tep=None):
    """Đánh giá thật của khách, do studio ghi vào danh_gia.json. Chỉ hiện đánh giá đủ tên, nội dung,
    số sao 1–5 và có "da_dong_y": true (khách đã đồng ý cho đăng). Tệp trống hoặc thiếu thì phần đánh giá ẩn."""
    tep = tep or GOC / "danh_gia.json"
    try:
        ds = json.loads(tep.read_text(encoding="utf-8")) if tep.is_file() else []
    except (OSError, ValueError):
        return []
    ket_qua = []
    for d in ds if isinstance(ds, list) else []:
        if not isinstance(d, dict) or d.get("da_dong_y") is not True:
            continue
        ten, noi_dung = str(d.get("ten") or "").strip(), str(d.get("noi_dung") or "").strip()
        sao = d.get("sao")
        if not ten or not noi_dung or isinstance(sao, bool) or not isinstance(sao, int) or not 1 <= sao <= 5:
            continue
        nguon = str(d.get("nguon") or "").strip()
        ket_qua.append({"ten": ten[:80], "noi_dung": noi_dung[:600], "sao": sao,
                        "doanh_nghiep": str(d.get("doanh_nghiep") or "").strip()[:120],
                        "ma_mau": str(d.get("ma_mau") or "").strip()[:12], "ngay": str(d.get("ngay") or "").strip()[:20],
                        "nguon": nguon[:300] if nguon.startswith("https://") else ""})
    return ket_qua


DANH_GIA = doc_danh_gia()
# Mọi câu của mọi bộ nằm chung một danh sách, mỗi câu một số "so" riêng (khóa câu trả lời là "<so>.<trường>").
# Mỗi loại video là một bộ câu hỏi: danh sách số câu theo thứ tự hiện. Phiếu cũ (trước khi có loại video) là bộ mặc định.
# Câu không bao giờ bị xóa khỏi kho (chỉ bỏ khỏi bộ), số câu không dùng lại, nên phiếu cũ luôn đọc được.


def nap_bo(bo):
    """Đặt bộ câu hỏi đang dùng: bản gốc, hoặc bản nhân viên đã sửa."""
    global BO_CAU_HOI, CAU, CAU_THEO_SO, LOAI, BO_MAC_DINH, CAU_CUA_BO, THU_TU_NHOM
    theo_so = {c["so"]: c for c in bo["cau_hoi"]}
    loai = {l["id"]: l for l in bo["loai"]}
    cua_bo = {ma: [theo_so[so] for so in l["cau"]] for ma, l in loai.items()}
    BO_CAU_HOI, CAU, CAU_THEO_SO, LOAI, BO_MAC_DINH, CAU_CUA_BO, THU_TU_NHOM = (
        bo, bo["cau_hoi"], theo_so, loai, bo["bo_mac_dinh"], cua_bo, [n["id"] for n in bo["nhom"]])


nap_bo(BO_GOC)

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
THU_MUC_DU_LIEU = Path(os.environ.get("DATA_DIR", GOC / "du-lieu"))
MAT_KHAU_NHAN_VIEN = os.environ.get("ADMIN_PASSWORD", "")
KHOA_BI_MAT = (os.environ.get("SECRET_KEY") or secrets.token_hex(32)).encode()
TEN_STUDIO = os.environ.get("STUDIO_NAME", "B PRODUCTIONS")
HEN_PHAN_HOI = os.environ.get("REPLY_WITHIN", "một ngày làm việc")
LINK_ZALO = os.environ.get("ZALO_LINK", "").strip()
LIEN_HE_STUDIO = os.environ.get("STUDIO_CONTACT", "").strip() or "0938248891"
_so_lien_he = re.sub(r"[\s.\-()]", "", LIEN_HE_STUDIO)
LIEN_HE_HIEN_THI = f"{_so_lien_he[:4]} {_so_lien_he[4:7]} {_so_lien_he[7:]}" if re.fullmatch(r"0\d{9}", _so_lien_he) else LIEN_HE_STUDIO
LINK_LIEN_HE = "tel:" + ("+84" + _so_lien_he[1:] if re.fullmatch(r"0\d{9}", _so_lien_he) else _so_lien_he) if re.fullmatch(r"\+?\d{7,15}", _so_lien_he) else ""
# Trên Vercel/Render, tiêu đề X-Forwarded-For do máy chủ trung gian ghi đè (khách không tự đặt được), nên tin luôn mà không cần
# đặt TRUST_PROXY; nhờ vậy giới hạn đoán mật khẩu, gửi phiếu tính theo đúng địa chỉ của từng người. Trang chạy qua HTTPS nên
# cookie đăng nhập chỉ gửi qua HTTPS.
TREN_MAY_CHU_THAT = bool(os.environ.get("VERCEL") or os.environ.get("RENDER"))
SAU_PROXY = os.environ.get("TRUST_PROXY", "").lower() in ("1", "true", "yes") or TREN_MAY_CHU_THAT
COOKIE_AN_TOAN = os.environ.get("COOKIE_SECURE", "").lower() in ("1", "true", "yes") or TREN_MAY_CHU_THAT
# Tiền tố __Host-: trình duyệt chỉ nhận cookie này khi gửi qua HTTPS, đúng tên miền (không chia cho tên miền con), path "/".
TEN_COOKIE = "__Host-nv" if COOKIE_AN_TOAN else "nv"

GIO_VN = timezone(timedelta(hours=7))
ANH_TOI_DA = 3
# Logo của khách gửi ở ô riêng (câu có "anh_vai_tro": "logo"), không tính vào ANH_TOI_DA: Xưởng cần biết đúng tệp nào là logo
# để ghép vào video ở bước hậu kỳ.
LOGO_TOI_DA = 1
VAI_TRO_ANH = ("logo",)
# Vercel nhận yêu cầu tối đa 4,5 MB nên trên Vercel giới hạn ảnh 4 MB; trang tự thu nhỏ ảnh lớn trước khi gửi.
ANH_NANG_NHAT = (4 if os.environ.get("VERCEL") else 5) * 1024 * 1024
MB_ANH = ANH_NANG_NHAT // (1024 * 1024)
KIEU_ANH = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
DAI_NHAT = {"chu": 300, "doan": 1500}
Image.MAX_IMAGE_PIXELS = 20_000_000


# ---------- Cơ sở dữ liệu ----------

LA_POSTGRES = DATABASE_URL.startswith(("postgres://", "postgresql://", "postgresql+psycopg://"))
if (os.environ.get("RENDER") or os.environ.get("VERCEL")) and not LA_POSTGRES:
    raise RuntimeError("Cần DATABASE_URL PostgreSQL (Neon) khi chạy trên Render hoặc Vercel; ổ đĩa ở đó không giữ dữ liệu.")


def ket_noi():
    if LA_POSTGRES:
        import psycopg  # chỉ cần khi chạy với PostgreSQL

        return psycopg.connect(DATABASE_URL.replace("postgresql+psycopg://", "postgresql://"))
    THU_MUC_DU_LIEU.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(THU_MUC_DU_LIEU / "du_lieu.db", timeout=15)
    con.execute("PRAGMA journal_mode=WAL")
    return con


def sql(cau, tham_so=(), lay=None):
    """Chạy một câu SQL. lay='mot' trả một dòng, 'tat' trả mọi dòng, None không trả gì."""
    if LA_POSTGRES:
        cau = cau.replace("?", "%s")
    con = ket_noi()
    try:
        cur = con.cursor()
        cur.execute(cau, tham_so)
        ket_qua = cur.fetchone() if lay == "mot" else cur.fetchall() if lay == "tat" else None
        con.commit()
        return ket_qua
    finally:
        con.close()


@contextmanager
def khoa_phieu(ma):
    """Khóa cùng một phiếu trong suốt giao dịch, kể cả khi chạy nhiều worker."""
    con = ket_noi()
    try:
        if not LA_POSTGRES:
            con.execute("BEGIN IMMEDIATE")
        cur = con.cursor()
        def chay(cau, tham_so=()):
            return cur.execute(cau.replace("?", "%s") if LA_POSTGRES else cau, tham_so)
        chay("SELECT gui_luc FROM phieu WHERE id=? AND xoa_luc IS NULL" + (" FOR UPDATE" if LA_POSTGRES else ""), (ma,))
        dong = cur.fetchone()
        yield chay, dong
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def tao_bang():
    nhi_phan = "BYTEA" if LA_POSTGRES else "BLOB"
    cau_lenh = ["""CREATE TABLE IF NOT EXISTS phieu (
        id TEXT PRIMARY KEY, tao_luc TEXT NOT NULL, sua_luc TEXT NOT NULL, gui_luc TEXT,
        nguon TEXT NOT NULL DEFAULT '', nhom_dang_dung TEXT NOT NULL DEFAULT '',
        tra_loi TEXT NOT NULL DEFAULT '{}')""",
        f"""CREATE TABLE IF NOT EXISTS anh (
        id TEXT PRIMARY KEY, phieu_id TEXT NOT NULL, ten TEXT NOT NULL, kieu TEXT NOT NULL,
        kich_thuoc INTEGER NOT NULL, du_lieu {nhi_phan} NOT NULL, tao_luc TEXT NOT NULL, vai_tro TEXT NOT NULL DEFAULT '')"""]
    # Theo dõi sự đồng ý cho phiếu mới; giữ nguyên dữ liệu phiếu cũ.
    # xoa_luc: nhân viên đã xóa phiếu (nằm trong thùng rác, khôi phục được); quá NGAY_GIU_THUNG_RAC ngày thì xóa hẳn.
    cot_moi = ("lien_he_luc", "dong_y_luu_luc", "dong_y_gui_luc", "bo", "xoa_luc")
    sau = ["CREATE INDEX IF NOT EXISTS anh_phieu_idx ON anh (phieu_id)",
           "CREATE INDEX IF NOT EXISTS phieu_tao_idx ON phieu (tao_luc, id)",
           """CREATE TABLE IF NOT EXISTS luot_xem (
        ngay TEXT NOT NULL, nguon TEXT NOT NULL, so INTEGER NOT NULL, PRIMARY KEY (ngay, nguon))""",
           # Mỗi lần nhân viên lưu bộ câu hỏi là một dòng (giữ lịch sử để khôi phục). noi_dung rỗng: dùng lại bản gốc trong mã.
           """CREATE TABLE IF NOT EXISTS bo_cau_hoi (
        id TEXT PRIMARY KEY, tao_luc TEXT NOT NULL, noi_dung TEXT NOT NULL, ghi_chu TEXT NOT NULL DEFAULT '')""",
           # Danh sách video mẫu nhân viên đã sửa (mỗi lần lưu một dòng) và ảnh bìa nhân viên tải lên (mỗi lần tải một "ban").
           """CREATE TABLE IF NOT EXISTS mau_video (
        id TEXT PRIMARY KEY, tao_luc TEXT NOT NULL, noi_dung TEXT NOT NULL, ghi_chu TEXT NOT NULL DEFAULT '')""",
           f"""CREATE TABLE IF NOT EXISTS anh_mau (
        ma TEXT NOT NULL, ban TEXT NOT NULL, co TEXT NOT NULL, du_lieu {nhi_phan} NOT NULL, tao_luc TEXT NOT NULL,
        PRIMARY KEY (ma, ban, co))""",
           # Lịch sử xử lý từng phiếu: đánh dấu, bỏ đánh dấu đã liên hệ, xóa vào thùng rác, khôi phục (ai làm, ghi chú).
           """CREATE TABLE IF NOT EXISTS lich_su_phieu (
        id TEXT PRIMARY KEY, phieu_id TEXT NOT NULL, luc TEXT NOT NULL, viec TEXT NOT NULL,
        nguoi TEXT NOT NULL DEFAULT '', ghi_chu TEXT NOT NULL DEFAULT '')""",
           "CREATE INDEX IF NOT EXISTS lich_su_phieu_idx ON lich_su_phieu (phieu_id, luc)",
           # Mỗi lần đăng nhập trang nhân viên (đúng hay sai): để chặn đoán mật khẩu trên mọi máy chủ và cho nhân viên xem
           # đăng nhập gần đây. ip_bam: mã băm địa chỉ (đếm lần sai); ip_hien: địa chỉ rút gọn để hiện.
           """CREATE TABLE IF NOT EXISTS dang_nhap (
        id TEXT PRIMARY KEY, luc TEXT NOT NULL, ip_bam TEXT NOT NULL, ip_hien TEXT NOT NULL DEFAULT '',
        thanh_cong INTEGER NOT NULL, thiet_bi TEXT NOT NULL DEFAULT '')""",
           "CREATE INDEX IF NOT EXISTS dang_nhap_luc_idx ON dang_nhap (luc)",
           # Hồ sơ thông tin của phiếu đã gửi (ho_so.py): việc xác nhận từng câu của nhân viên, số phiên bản, trạng thái ở cổng duyệt 01.
           """CREATE TABLE IF NOT EXISTS ho_so (
        phieu_id TEXT PRIMARY KEY, phien_ban INTEGER NOT NULL, trang_thai TEXT NOT NULL,
        xac_nhan TEXT NOT NULL DEFAULT '{}', sua_luc TEXT NOT NULL)""",
           # Mỗi lần gửi duyệt là một bản chốt không đổi: nội dung JSON chuẩn tắc và mã băm SHA-256 của nó.
           # bam_du_lieu: dấu vân tay của câu trả lời, ảnh, xác nhận lúc chốt; nội dung đổi sau đó thì bản chốt thành bản cũ.
           """CREATE TABLE IF NOT EXISTS ban_chot (
        id TEXT PRIMARY KEY, phieu_id TEXT NOT NULL, phien_ban INTEGER NOT NULL, bam TEXT NOT NULL, bam_du_lieu TEXT NOT NULL,
        noi_dung TEXT NOT NULL, tao_luc TEXT NOT NULL, nguoi TEXT NOT NULL DEFAULT '', ghi_chu TEXT NOT NULL DEFAULT '')""",
           "CREATE INDEX IF NOT EXISTS ban_chot_phieu_idx ON ban_chot (phieu_id, id)",
           # Quyết định ở cổng duyệt 01 cho một bản chốt: duyet, can-sua, tu-choi. Chỉ thêm, không sửa, không xóa riêng.
           """CREATE TABLE IF NOT EXISTS quyet_dinh (
        id TEXT PRIMARY KEY, phieu_id TEXT NOT NULL, ban_chot_id TEXT NOT NULL, quyet_dinh TEXT NOT NULL,
        nguoi TEXT NOT NULL DEFAULT '', ghi_chu TEXT NOT NULL DEFAULT '', luc TEXT NOT NULL)""",
           "CREATE INDEX IF NOT EXISTS quyet_dinh_phieu_idx ON quyet_dinh (phieu_id, id)",
           # Link riêng để khách xem lại thông tin studio đã ghi nhận và trả lời "đúng" hoặc "cần sửa". ma: chuỗi ngẫu nhiên trong link.
           # phien_ban, bam_du_lieu: nội dung hồ sơ lúc khách trả lời (đổi sau đó thì câu trả lời của khách không còn tính cho bản mới).
           """CREATE TABLE IF NOT EXISTS link_khach (
        id TEXT PRIMARY KEY, ma TEXT NOT NULL UNIQUE, phieu_id TEXT NOT NULL, tao_luc TEXT NOT NULL, het_han TEXT NOT NULL,
        thu_hoi_luc TEXT, nguoi TEXT NOT NULL DEFAULT '', phien_ban INTEGER, bam_du_lieu TEXT, tra_loi_luc TEXT, ket_qua TEXT, gop_y TEXT)""",
           "CREATE INDEX IF NOT EXISTS link_khach_phieu_idx ON link_khach (phieu_id, id)"]
    if LA_POSTGRES:
        # Một kết nối cho cả lượt: trên Vercel bước này chạy mỗi lần hàm khởi động lạnh.
        con = ket_noi()
        try:
            cur = con.cursor()
            for cau in (cau_lenh + [f"ALTER TABLE phieu ADD COLUMN IF NOT EXISTS {cot} TEXT" for cot in cot_moi]
                        + ["ALTER TABLE anh ADD COLUMN IF NOT EXISTS vai_tro TEXT NOT NULL DEFAULT ''"] + sau):
                cur.execute(cau)
            con.commit()
        finally:
            con.close()
        return
    for cau in cau_lenh:
        sql(cau)
    da_co = {d[1] for d in sql("PRAGMA table_info(phieu)", lay="tat")}
    for cot in cot_moi:
        if cot not in da_co:
            sql(f"ALTER TABLE phieu ADD COLUMN {cot} TEXT")
    # vai_tro: '' là ảnh sản phẩm hoặc ảnh tham khảo, 'logo' là tệp logo của khách (ảnh cũ giữ '').
    if "vai_tro" not in {d[1] for d in sql("PRAGMA table_info(anh)", lay="tat")}:
        sql("ALTER TABLE anh ADD COLUMN vai_tro TEXT NOT NULL DEFAULT ''")
    for cau in sau:
        sql(cau)


def bay_gio():
    return datetime.now(GIO_VN).strftime("%Y-%m-%d %H:%M:%S")


# ---------- Tiện ích ----------

def loi(ma, thong_bao, trang_thai=400):
    return JSONResponse({"loi": {"ma": ma, "thong_bao": thong_bao}}, status_code=trang_thai)


def dia_chi_khach(request):
    if SAU_PROXY:
        chuyen_tiep = request.headers.get("x-forwarded-for", "")
        if chuyen_tiep:
            return chuyen_tiep.split(",")[0].strip()
    return request.client.host if request.client else "?"


_dem = {}


def qua_nhieu(khoa, toi_da, trong_giay):
    """True nếu 'khoa' đã vượt 'toi_da' lần trong 'trong_giay' giây gần nhất."""
    luc = time.time()
    lan = [t for t in _dem.get(khoa, []) if luc - t < trong_giay]
    if len(lan) >= toi_da:
        _dem[khoa] = lan
        return True
    _dem[khoa] = lan + [luc]
    if len(_dem) > 5000:  # dọn bớt để không phình bộ nhớ
        for k in [k for k, v in _dem.items() if not v or luc - v[-1] > 3600]:
            _dem.pop(k, None)
    return False


def sach_nguon(gia_tri):
    return re.sub(r"[^a-z0-9_\-]", "", str(gia_tri or "").lower())[:40]


async def doc_json(request, toi_da=200_000):
    than = bytearray()
    async for phan in request.stream():
        than.extend(phan)
        if len(than) > toi_da:
            return None
    try:
        du_lieu = json.loads(than or b"{}")
    except ValueError:
        return None
    return du_lieu if isinstance(du_lieu, dict) else None


def ten_lua_chon(lc):
    return lc["ten"] if isinstance(lc, dict) else lc


# ---------- Kiểm tra câu trả lời ----------

# Số Việt Nam (0…, +84…) hoặc số nước ngoài có mã nước (+81…) cho khách Nhật và khách quốc tế.
DT = re.compile(r"^(?:(0|\+?84)\d{9,10}|\+(?!84)[1-9]\d{7,13})$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def kiem_tra_lien_he(kenh, gia_tri):
    so = re.sub(r"[\s.\-()]", "", gia_tri)
    if kenh in ("Zalo", "Điện thoại"):
        return None if DT.match(so) else "Số điện thoại chưa đúng. Quý khách hàng vui lòng nhập số Việt Nam, ví dụ 0901 234 567, hoặc số có mã nước, ví dụ +81 90 1234 5678."
    if kenh == "Email":
        return None if EMAIL.match(gia_tri) else "Địa chỉ email chưa đúng. Quý khách hàng vui lòng xem lại, ví dụ ten@gmail.com."
    return None if len(gia_tri) >= 3 else "Quý khách hàng vui lòng nhập tên hoặc link Messenger."


def bo_cua(tra_loi):
    """Loại video (bộ câu hỏi) của phiếu. Phiếu chưa chọn loại, kể cả phiếu cũ, là bộ "Sản phẩm, dịch vụ"."""
    ma = tra_loi.get("_bo") if isinstance(tra_loi, dict) else None
    return ma if ma in LOAI else BO_MAC_DINH


def dang_hien(tra_loi, cau):
    """Câu có "hien_khi" chỉ hiện khi câu điều kiện đã có lựa chọn cần
    (ví dụ: thông tin buổi quay chỉ hỏi khi khách chọn "Quay thực tế")."""
    dk = cau.get("hien_khi")
    if not dk:
        return True
    gia_tri = tra_loi.get(dk["khoa"])
    return dk["co"] in (gia_tri if isinstance(gia_tri, list) else [gia_tri])


def cau_hien(tra_loi):
    """Các câu khách thấy trong phiếu, theo loại video, kèm số thứ tự hiện trên trang (1, 2, 3…)."""
    return list(enumerate((c for c in CAU_CUA_BO[bo_cua(tra_loi)] if dang_hien(tra_loi, c)), start=1))


def lam_sach(tra_loi):
    """Chỉ giữ những khóa có trong bộ câu hỏi của loại video đã chọn, đúng kiểu, đúng lựa chọn, đúng độ dài."""
    sach = {}
    if not isinstance(tra_loi, dict):
        return sach
    if tra_loi.get("_bo") in LOAI:
        sach["_bo"] = tra_loi["_bo"]
    for cau in CAU_CUA_BO[bo_cua(tra_loi)]:
        for tr in cau["truong"]:
            khoa = f'{cau["so"]}.{tr["id"]}'
            gia_tri = tra_loi.get(khoa)
            if tr["kieu"] in ("chu", "doan"):
                if isinstance(gia_tri, str) and gia_tri.strip():
                    sach[khoa] = gia_tri.strip()[: DAI_NHAT[tr["kieu"]]]
                continue
            hop_le = {ten_lua_chon(lc) for lc in tr["lua_chon"]}
            if tr["kieu"] == "mot":
                if isinstance(gia_tri, str) and gia_tri in hop_le:
                    sach[khoa] = gia_tri
            else:
                chon = [g for g in gia_tri if isinstance(g, str) and g in hop_le] if isinstance(gia_tri, list) else []
                chon = list(dict.fromkeys(chon))[: tr.get("toi_da") or len(hop_le)]
                if chon:
                    sach[khoa] = chon
            if tr.get("tu_dien"):
                rieng = tra_loi.get(khoa + ".khac")
                if isinstance(rieng, str) and rieng.strip():
                    sach[khoa + ".khac"] = rieng.strip()[:300]
    # Câu đang ẩn (điều kiện không còn đúng) thì bỏ câu trả lời cũ của nó.
    for cau in CAU_CUA_BO[bo_cua(sach)]:
        if not dang_hien(sach, cau):
            for k in [k for k in sach if k.startswith(f'{cau["so"]}.')]:
                del sach[k]
    return sach


def can_hoi(tra_loi, chi_khi):
    """Trường có điều kiện "chi_khi" (ví dụ giọng vùng chỉ hỏi khi video có tiếng Việt).
    Câu điều kiện chưa trả lời thì vẫn hỏi; đã trả lời mà không có lựa chọn cần thì bỏ qua."""
    if not chi_khi:
        return True
    gia_tri = tra_loi.get(chi_khi["khoa"])
    ds = list(gia_tri) if isinstance(gia_tri, list) else [gia_tri] if gia_tri else []
    if not ds and not tra_loi.get(chi_khi["khoa"] + ".khac"):
        return True
    return chi_khi["co"] in ds


def tim_thieu(tra_loi):
    """Danh sách lỗi {so, hien, truong, thong_bao} của một phiếu trước khi gửi (so: số câu trong bộ; hien: số khách thấy)."""
    thieu = []
    for hien, cau in cau_hien(tra_loi):
        for tr in cau["truong"]:
            khoa = f'{cau["so"]}.{tr["id"]}'
            bo_qua = tr.get("bo_qua_neu")
            if bo_qua and tra_loi.get(f'{cau["so"]}.{bo_qua["truong"]}') == bo_qua["la"]:
                continue
            if not can_hoi(tra_loi, tr.get("chi_khi")):
                continue
            co = bool(tra_loi.get(khoa)) or bool(tra_loi.get(khoa + ".khac"))
            if tr.get("bat_buoc") and not co:
                thieu.append({"so": cau["so"], "hien": hien, "truong": tr["id"], "thong_bao": f"Câu {hien} chưa có câu trả lời."})
            elif tr.get("kiem_tra") == "lien_he" and co:
                sai = kiem_tra_lien_he(tra_loi.get(f'{cau["so"]}.kenh', ""), tra_loi[khoa])
                if sai:
                    thieu.append({"so": cau["so"], "hien": hien, "truong": tr["id"], "thong_bao": sai})
    return thieu


def gop(tra_loi, khoa):
    """Câu trả lời dạng chữ để hiện cho người đọc và ghi vào Excel."""
    gia_tri = tra_loi.get(khoa)
    phan = list(gia_tri) if isinstance(gia_tri, list) else [gia_tri] if gia_tri else []
    if tra_loi.get(khoa + ".khac"):
        phan.append(tra_loi[khoa + ".khac"])
    return ", ".join(phan)


def tom_tat(tra_loi):
    dong = []
    if tra_loi.get("_loai") == "tu-van-nhanh":
        dong.append({"so": None, "cau": "Loại yêu cầu", "tra_loi": "Tư vấn nhanh — khách chưa điền phiếu chi tiết"})
    else:
        dong.append({"so": None, "cau": "Loại video", "tra_loi": LOAI[bo_cua(tra_loi)]["ten"]})
    if tra_loi.get("_tu_tu_van"):
        dong.append({"so": None, "cau": "Gộp từ yêu cầu tư vấn nhanh", "tra_loi": f'Khách gửi tư vấn nhanh lúc {tra_loi["_tu_tu_van"]}, sau đó điền phiếu chi tiết'})
    if tra_loi.get("_mau"):
        m = next((m for m in MAU if m["ma"] == tra_loi["_mau"]), None)
        dong.append({"so": None, "cau": "Mẫu khách quan tâm", "tra_loi": f'{m["ma"]} · {m["ten"]}' if m else tra_loi["_mau"]})
    for hien, cau in cau_hien(tra_loi) + [(None, c) for c in cau_ngoai_bo(tra_loi)]:
        phan = []
        for tr in cau["truong"]:
            chu = gop(tra_loi, f'{cau["so"]}.{tr["id"]}')
            if chu:
                phan.append(f'{tr["nhan"]}: {chu}' if tr.get("nhan") and len(cau["truong"]) > 1 else chu)
        if phan:
            dong.append({"so": hien, "cau": cau["cau"], "tra_loi": "; ".join(phan)})
    return dong


def cau_ngoai_bo(tra_loi):
    """Câu đã có câu trả lời nhưng không còn trong bộ của phiếu (nhân viên bỏ câu sau khi khách trả lời): vẫn hiện để không mất thông tin."""
    trong_bo = {c["so"] for _, c in cau_hien(tra_loi)}
    co = {int(k.split(".")[0]) for k in tra_loi if re.match(r"^\d+\.", k)}
    return [c for c in CAU if c["so"] in co - trong_bo]


# ---------- Bộ câu hỏi: nhân viên xem và sửa trên trang nhân viên ----------
# Lưu là khách thấy ngay. Mỗi lần lưu là một bản trong bảng bo_cau_hoi (giữ lịch sử, khôi phục được).
# Chỉ được sửa chữ, lựa chọn, bắt buộc hay không, thêm câu mới, bỏ câu khỏi loại, đổi thứ tự. Không đổi được mã câu, mã ô,
# kiểu ô của câu đã có (để phiếu cũ vẫn đọc đúng), và không bỏ được các câu phần khác của trang đang dùng.
CAU_KHONG_BO = {"*": [19], BO_GOC["bo_mac_dinh"]: [1, 2, 4, 7, 11, 17, 18, 19]}   # 19: liên hệ; bộ mặc định: tư vấn nhanh, video mẫu dùng
LUA_CHON_CO_DINH = ["19.kenh"]    # kiểm tra số điện thoại, email và tư vấn nhanh dựa vào đúng các lựa chọn này
BAT_BUOC_CO_DINH = ["19.ten", "19.kenh", "19.dia_chi"]
SO_CAU_NHAN_VIEN = 1001   # câu nhân viên thêm đánh số từ 1001; câu thêm trong cau_hoi.json giữ dưới 1000 để không trùng
KIEU_O = {"mot": "Chọn một", "nhieu": "Chọn nhiều", "chu": "Chữ ngắn", "doan": "Đoạn văn"}
_BO_KIEM = {"luc": 0.0}


def dam_bao_bo(ngay=False):
    """Dùng bản bộ câu hỏi mới nhất. Nhiều máy chủ chạy song song nên cứ 10 giây hỏi cơ sở dữ liệu một lần (ngay=True: hỏi liền)."""
    if not ngay and time.time() - _BO_KIEM["luc"] < 10:
        return
    _BO_KIEM["luc"] = time.time()
    dong = sql("SELECT id, noi_dung FROM bo_cau_hoi ORDER BY tao_luc DESC, id DESC LIMIT 1", lay="mot")
    ma = dong[0] if dong else BO_GOC["phien_ban"]
    if ma == BO_CAU_HOI["phien_ban"]:
        return
    if not dong or not dong[1]:
        nap_bo({**BO_GOC, "phien_ban": ma})
    else:
        nap_bo({**gop_cau_moi_cua_ban_goc(json.loads(dong[1])), "phien_ban": ma})


def gop_cau_moi_cua_ban_goc(bo):
    """Bản nhân viên đã sửa được lưu trọn bộ trong cơ sở dữ liệu, nên câu mới thêm vào cau_hoi.json sau đó sẽ không tới
    được khách. Câu của bản gốc mà kho của bản đã sửa chưa có (kho không bao giờ xóa câu, nên "chưa có" nghĩa là câu mới)
    được thêm vào kho và vào đúng các loại video như bản gốc, ngay sau câu đứng trước nó trong bản gốc. Câu nhân viên đã
    bỏ khỏi một loại vẫn nằm trong kho nên không bị đưa trở lại."""
    co = {c["so"] for c in bo["cau_hoi"]}
    moi = [c for c in BO_GOC["cau_hoi"] if c["so"] not in co]
    if not moi:
        return bo
    so_moi = {c["so"] for c in moi}
    nhom_cua = {c["so"]: c["nhom"] for c in bo["cau_hoi"] + moi}
    thu_tu = [n["id"] for n in BO_GOC["nhom"]]
    goc_theo_loai = {l["id"]: l["cau"] for l in BO_GOC["loai"]}
    loai = []
    for l in bo["loai"]:
        ds = list(l["cau"])
        goc = goc_theo_loai.get(l["id"], [])
        for vt, so in enumerate(goc):
            if so not in so_moi or so in ds:
                continue
            truoc = next((s for s in reversed(goc[:vt]) if s in ds), None)   # câu đứng trước trong bản gốc mà loại này còn giữ
            ds.insert(ds.index(truoc) + 1 if truoc is not None else 0, so)
        ds.sort(key=lambda so: thu_tu.index(nhom_cua[so]))   # sắp ổn định: các phần vẫn đúng thứ tự của phiếu
        loai.append({**l, "cau": ds})
    return {**bo, "nhom": BO_GOC["nhom"], "cau_hoi": bo["cau_hoi"] + moi, "loai": loai}


def _chu_bo(gia_tri, toi_da, ten, bat_buoc=True):
    if gia_tri is None or gia_tri == "":
        if bat_buoc:
            raise ValueError(f"{ten} không được để trống.")
        return ""
    if not isinstance(gia_tri, str):
        raise ValueError(f"{ten} chưa đúng.")
    gia_tri = " ".join(gia_tri.split())
    if bat_buoc and not gia_tri:
        raise ValueError(f"{ten} không được để trống.")
    if len(gia_tri) > toi_da:
        raise ValueError(f"{ten} dài quá {toi_da} ký tự.")
    return gia_tri


def _kiem_o(t, goc, so, ten_cau):
    """Một ô trả lời. goc: ô đang có (giữ mã, kiểu, điều kiện); None: ô của câu mới."""
    if not isinstance(t, dict):
        raise ValueError(f"{ten_cau}: ô trả lời chưa đúng.")
    kieu = goc["kieu"] if goc else t.get("kieu")
    if kieu not in KIEU_O:
        raise ValueError(f"{ten_cau}: chưa chọn kiểu trả lời.")
    ma = goc["id"] if goc else "tra_loi"
    khoa = f"{so}.{ma}"
    ra = {"id": ma, "kieu": kieu}
    nhan = _chu_bo(t.get("nhan"), 150, f"{ten_cau}: nhãn ô", False)
    if nhan:
        ra["nhan"] = nhan
    if kieu in ("chu", "doan"):
        vi_du = _chu_bo(t.get("vi_du"), 150, f"{ten_cau}: ví dụ", False)
        if vi_du:
            ra["vi_du"] = vi_du
    ra["bat_buoc"] = goc["bat_buoc"] if khoa in BAT_BUOC_CO_DINH else t.get("bat_buoc") is True
    if kieu in ("mot", "nhieu"):
        if t.get("tu_dien"):
            ra["tu_dien"] = True
        if goc and (khoa in LUA_CHON_CO_DINH or any(isinstance(x, dict) for x in goc.get("lua_chon", []))):
            ra["lua_chon"] = goc["lua_chon"]          # thẻ video mẫu, cách liên hệ: giữ nguyên
        else:
            ds = t.get("lua_chon")
            if not isinstance(ds, list):
                raise ValueError(f"{ten_cau}: danh sách lựa chọn chưa đúng.")
            sach = []
            for x in ds:
                x = _chu_bo(x, 80, f"{ten_cau}: lựa chọn", False)
                if x and x not in sach:
                    sach.append(x)
            if len(sach) < 2:
                raise ValueError(f"{ten_cau}: cần ít nhất hai lựa chọn.")
            if len(sach) > 20:
                raise ValueError(f"{ten_cau}: nhiều nhất 20 lựa chọn.")
            ra["lua_chon"] = sach
        if kieu == "nhieu" and t.get("toi_da") not in (None, "", 0):
            if not isinstance(t["toi_da"], int) or isinstance(t["toi_da"], bool) or not 1 <= t["toi_da"] <= 20:
                raise ValueError(f"{ten_cau}: số lựa chọn tối đa chưa đúng.")
            ra["toi_da"] = t["toi_da"]
        if goc and goc.get("rieng") in [ten_lua_chon(x) for x in ra["lua_chon"]]:
            ra["rieng"] = goc["rieng"]
    for k in ("dang_the", "kiem_tra", "chi_khi", "bo_qua_neu"):
        if goc and k in goc:
            ra[k] = goc[k]
    return ra


def kiem_bo(moi):
    """Kiểm tra bộ câu hỏi nhân viên gửi lên, so với bộ đang dùng. Trả bộ đã làm sạch hoặc báo ValueError (câu báo lỗi tiếng Việt)."""
    cu = BO_CAU_HOI
    if not isinstance(moi, dict) or not isinstance(moi.get("cau_hoi"), list) or not isinstance(moi.get("loai"), list):
        raise ValueError("Dữ liệu bộ câu hỏi chưa đúng.")
    cu_theo_so = {c["so"]: c for c in cu["cau_hoi"]}
    so_lon_nhat = max(cu_theo_so)
    nhom_duoc = [n["id"] for n in cu["nhom"] if n["id"] != "loai-video"]
    cau_moi, da_co = [], set()
    for c in moi["cau_hoi"]:
        so = c.get("so") if isinstance(c, dict) else None
        if not isinstance(so, int) or isinstance(so, bool) or so in da_co:
            raise ValueError("Số câu bị trùng hoặc chưa đúng.")
        da_co.add(so)
        goc = cu_theo_so.get(so)
        if not goc and not max(so_lon_nhat, SO_CAU_NHAN_VIEN - 1) < so <= max(so_lon_nhat, SO_CAU_NHAN_VIEN - 1) + 200:
            raise ValueError("Số của câu mới chưa đúng.")
        ten_cau = f'Câu "{(c.get("cau") or "")[:40]}"'
        ra = {"so": so, "nhom": goc["nhom"] if goc else c.get("nhom")}
        if ra["nhom"] not in nhom_duoc:
            raise ValueError(f"{ten_cau}: chưa chọn phần của phiếu.")
        ra["cau"] = _chu_bo(c.get("cau"), 300, "Câu hỏi")
        goi_y = _chu_bo(c.get("goi_y"), 300, f"{ten_cau}: gợi ý", False)
        if goi_y:
            ra["goi_y"] = goi_y
        for k in ("co_anh", "anh_nhan", "anh_vai_tro", "hien_khi"):
            if goc and k in goc:
                ra[k] = goc[k]
        truong = c.get("truong")
        if goc:
            if not isinstance(truong, list) or [t.get("id") if isinstance(t, dict) else None for t in truong] != [t["id"] for t in goc["truong"]]:
                raise ValueError(f"{ten_cau}: không thêm, bớt hay đổi ô trả lời của câu đã có.")
            ra["truong"] = [_kiem_o(t, g, so, ten_cau) for t, g in zip(truong, goc["truong"])]
        else:
            if not isinstance(truong, list) or len(truong) != 1:
                raise ValueError(f"{ten_cau}: câu mới cần đúng một ô trả lời.")
            ra["truong"] = [_kiem_o(truong[0], None, so, ten_cau)]
        cau_moi.append(ra)
    thieu = set(cu_theo_so) - da_co
    if thieu:
        raise ValueError("Không xóa câu khỏi kho câu hỏi; muốn bỏ câu thì bỏ khỏi từng loại video.")
    theo_so = {c["so"]: c for c in cau_moi}
    # Điều kiện hiện câu, hiện ô phải còn đúng lựa chọn được nhắc tới.
    def con_lua_chon(khoa, gia):
        so, ma = khoa.split(".", 1)
        o = next((t for t in theo_so[int(so)]["truong"] if t["id"] == ma), None)
        return o is not None and gia in [ten_lua_chon(x) for x in o.get("lua_chon", [])]
    for c in cau_moi:
        dk = c.get("hien_khi")
        if dk and not con_lua_chon(dk["khoa"], dk["co"]):
            raise ValueError(f'Lựa chọn "{dk["co"]}" đang dùng để hiện câu "{c["cau"][:50]}", nên chưa xóa hay đổi tên được.')
        for t in c["truong"]:
            if t.get("chi_khi") and not con_lua_chon(t["chi_khi"]["khoa"], t["chi_khi"]["co"]):
                raise ValueError(f'Lựa chọn "{t["chi_khi"]["co"]}" đang dùng để hiện ô "{t.get("nhan", "")}", nên chưa xóa hay đổi tên được.')
            bq = t.get("bo_qua_neu")
            if bq and not con_lua_chon(f'{c["so"]}.{bq["truong"]}', bq["la"]):
                raise ValueError(f'Lựa chọn "{bq["la"]}" đang dùng để ẩn ô "{t.get("nhan", "")}", nên chưa xóa hay đổi tên được.')
    loai_cu = cu["loai"]
    if [l.get("id") if isinstance(l, dict) else None for l in moi["loai"]] != [l["id"] for l in loai_cu]:
        raise ValueError("Không thêm hay bớt loại video.")
    thu_tu = [n["id"] for n in cu["nhom"]]
    loai_moi = []
    for l in moi["loai"]:
        ten = _chu_bo(l.get("ten"), 60, "Tên loại video")
        ds = l.get("cau")
        if not isinstance(ds, list) or not ds or len(ds) > 30 or len(set(map(str, ds))) != len(ds) or any(
                not isinstance(so, int) or isinstance(so, bool) or so not in theo_so for so in ds):
            raise ValueError(f'Danh sách câu của "{ten}" chưa đúng (1 đến 30 câu, không trùng).')
        for so in CAU_KHONG_BO["*"] + CAU_KHONG_BO.get(l["id"], []):
            if so not in ds:
                raise ValueError(f'Câu "{theo_so[so]["cau"][:50]}" không bỏ khỏi loại "{ten}" được: phần khác của trang đang dùng câu này.')
        ds = sorted(ds, key=lambda so: thu_tu.index(theo_so[so]["nhom"]))   # các phần luôn theo đúng thứ tự của phiếu
        loai_moi.append({"id": l["id"], "ten": ten, "mo_ta": _chu_bo(l.get("mo_ta"), 120, f'Mô tả loại "{ten}"', False), "cau": ds})
    return {"phien_ban": "", "bo_mac_dinh": cu["bo_mac_dinh"], "loai": loai_moi, "nhom": cu["nhom"], "cau_hoi": cau_moi}


def lich_su_bo():
    dong = sql("SELECT id, tao_luc, ghi_chu, noi_dung = '' FROM bo_cau_hoi ORDER BY tao_luc DESC, id DESC LIMIT 30", lay="tat")
    return [{"id": d[0], "tao_luc": d[1], "ghi_chu": d[2], "ban_goc": bool(d[3])} for d in dong]


def luu_ban_bo(noi_dung, ghi_chu):
    """Thêm một bản mới (noi_dung rỗng: quay về bản gốc trong mã) rồi dùng ngay."""
    ma = datetime.now(GIO_VN).strftime("%Y%m%d%H%M%S%f") + "-" + secrets.token_hex(3)
    sql("INSERT INTO bo_cau_hoi (id, tao_luc, noi_dung, ghi_chu) VALUES (?, ?, ?, ?)", (ma, bay_gio(), noi_dung, ghi_chu[:200]))
    dam_bao_bo(ngay=True)
    return ma


def giong_ban_goc(bo):
    """Bộ đang dùng có giống bản gốc không (câu nhân viên thêm mà không nằm trong loại nào thì không tính)."""
    theo_so = {c["so"]: c for c in bo["cau_hoi"]}
    return (bo["loai"] == BO_GOC["loai"] and all(theo_so.get(c["so"]) == c for c in BO_GOC["cau_hoi"])
            and len(theo_so) >= len(BO_GOC["cau_hoi"]))


def du_lieu_sua_bo():
    ls = lich_su_bo()
    return {"bo": BO_CAU_HOI, "dang_dung_goc": not ls or ls[0]["ban_goc"] or giong_ban_goc(BO_CAU_HOI), "lich_su": ls, "khoa": {"cau_khong_bo": CAU_KHONG_BO, "lua_chon_co_dinh": LUA_CHON_CO_DINH,
                                               "bat_buoc_co_dinh": BAT_BUOC_CO_DINH, "so_cau_moi": SO_CAU_NHAN_VIEN}, "kieu_o": KIEU_O}


async def nv_bo_cau_hoi(request):
    """GET: bộ câu hỏi đang dùng và lịch sử. PUT: lưu bản sửa (khách thấy ngay)."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    await run_in_threadpool(dam_bao_bo, True)
    if request.method == "GET":
        return JSONResponse(await run_in_threadpool(du_lieu_sua_bo))
    du_lieu = await doc_json(request, 400_000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    if du_lieu.get("phien_ban") != BO_CAU_HOI["phien_ban"]:
        return loi("DA_CO_BAN_MOI", "Bộ câu hỏi vừa được người khác sửa. Anh chị tải lại để xem bản mới rồi sửa tiếp.", 409)
    try:
        bo = kiem_bo(du_lieu.get("bo"))
    except ValueError as e:
        return loi("SAI_BO_CAU_HOI", str(e), 422)
    ghi_chu = _chu_bo(du_lieu.get("ghi_chu"), 200, "Ghi chú", False) if isinstance(du_lieu.get("ghi_chu"), str) else ""
    noi_dung = json.dumps({k: v for k, v in bo.items() if k != "phien_ban"}, ensure_ascii=False)
    await run_in_threadpool(luu_ban_bo, noi_dung, ghi_chu or "Sửa bộ câu hỏi")
    return JSONResponse(await run_in_threadpool(du_lieu_sua_bo))


async def nv_khoi_phuc_bo(request):
    """Khôi phục một bản cũ trong lịch sử, hoặc bản gốc trong mã (ma = "goc"). Lưu thành bản mới nên vẫn quay lại được."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 2000)
    if du_lieu is None or not isinstance(du_lieu.get("ma"), str):
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    await run_in_threadpool(dam_bao_bo, True)
    if du_lieu.get("phien_ban") != BO_CAU_HOI["phien_ban"]:
        return loi("DA_CO_BAN_MOI", "Bộ câu hỏi vừa được người khác sửa. Anh chị tải lại để xem bản mới.", 409)
    if du_lieu["ma"] == "goc":
        bo, ghi_chu = {k: v for k, v in BO_GOC.items() if k != "phien_ban"}, "Khôi phục bản gốc"
    else:
        dong = await run_in_threadpool(sql, "SELECT tao_luc, noi_dung FROM bo_cau_hoi WHERE id=?", (du_lieu["ma"],), "mot")
        if not dong:
            return loi("KHONG_THAY", "Không tìm thấy bản này.", 404)
        bo = json.loads(dong[1]) if dong[1] else {k: v for k, v in BO_GOC.items() if k != "phien_ban"}
        khop = re.match(r"(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)", dong[0])
        ghi_chu = f"Khôi phục bản lúc {khop[4]}:{khop[5]} ngày {khop[3]}/{khop[2]}/{khop[1]}" if khop else f"Khôi phục bản lúc {dong[0]}"
    # Câu thêm sau bản được khôi phục vẫn giữ trong kho (không nằm trong loại nào), để phiếu đã trả lời câu đó vẫn đọc được.
    co = {c["so"] for c in bo["cau_hoi"]}
    them = [c for c in BO_CAU_HOI["cau_hoi"] if c["so"] not in co]
    if them:
        bo = {**bo, "cau_hoi": bo["cau_hoi"] + them}
    noi_dung = "" if du_lieu["ma"] == "goc" and not them else json.dumps(bo, ensure_ascii=False)
    await run_in_threadpool(luu_ban_bo, noi_dung, ghi_chu)
    return JSONResponse(await run_in_threadpool(du_lieu_sua_bo))


async def bo_cau_hoi_moi(request):
    """Trang có thể đang lấy từ bản lưu sẵn của CDN: hỏi bộ câu hỏi mới nhất trước khi khách điền. Cùng bản thì trả 204."""
    await run_in_threadpool(dam_bao_bo, True)
    if request.query_params.get("v") == BO_CAU_HOI["phien_ban"]:
        return Response(status_code=204)
    return JSONResponse({"bo_cau_hoi": BO_CAU_HOI})


# ---------- Video mẫu: nhân viên thêm, sửa, ẩn ở trang nhân viên ----------
# Mỗi mẫu là một video YouTube kèm ảnh bìa dọc. Ảnh bìa của mẫu gốc nằm trong web/anh-mau/; ảnh nhân viên tải lên nằm trong
# bảng anh_mau, phục vụ ở /anh-mau-tai/<mã>/<bản>/<cỡ> (mỗi lần tải là một bản mới nên trình duyệt giữ ảnh lâu được).
# Không xóa hẳn mẫu (phiếu cũ, Excel còn nhắc mã mẫu): xóa là ẩn khỏi trang khách, hiện lại được.
# Phân loại video mẫu theo trang công ty mẹ (bprovn.com, "Tìm dự án tiêu biểu"): loại video là 8 loại của bộ câu hỏi,
# ngành và phong cách theo hai danh sách dưới. Khách lọc thư viện và trả lời câu hỏi gợi ý theo đúng các nhóm này.
NGANH = ["Doanh nghiệp", "Sản xuất, xây dựng, logistics", "Cơ sở giáo dục", "Ẩm thực", "Làm đẹp", "Chăm sóc, y tế", "Du lịch",
         "CNTT, ứng dụng", "Bất động sản", "Khu vực công", "Sự kiện", "Giải trí", "Khác"]
PHONG_CACH = ["Video bằng AI", "Quay thực tế", "Hoạt hình", "Infographic"]   # trùng lựa chọn câu 27 (cách làm video)
CO_ANH_MAU = {"goc": (360, 640, "WEBP"), "nho": (270, 480, "WEBP"), "tuong": (180, 320, "WEBP"), "jpg": (360, 640, "JPEG")}
CACH_HIEN = {"video": "Tự phát thử khi khách lướt tới", "dong": "Ảnh bìa trôi chậm", "anh": "Ảnh tĩnh"}
MAU_NOI_BAT = ["ST025", "ST029", "ST056"]   # phải trùng maNoiBat trong web/app.js; MAU_DAU là mẫu đầu
_MAU_KIEM = {"luc": 0.0}


def mau_dang_hien():
    return [m for m in MAU if not m.get("an")]


def mau_trong_cau_hoi():
    """Mã mẫu đang làm lựa chọn ở câu chọn kiểu video của phiếu: ẩn mẫu này thì phiếu thiếu ảnh."""
    return sorted({lc["mau"] for c in CAU for t in c["truong"] for lc in t.get("lua_chon", []) if isinstance(lc, dict) and lc.get("mau")})


def dam_bao_mau(ngay=False):
    global MAU, MAU_PHIEN_BAN
    if not ngay and time.time() - _MAU_KIEM["luc"] < 10:
        return
    _MAU_KIEM["luc"] = time.time()
    dong = sql("SELECT id, noi_dung FROM mau_video ORDER BY tao_luc DESC, id DESC LIMIT 1", lay="mot")
    ma = dong[0] if dong else "goc"
    if ma != MAU_PHIEN_BAN:
        ds = json.loads(dong[1]) if dong else MAU_GOC
        goc = {m["ma"]: m for m in MAU_GOC}
        # Danh sách lưu trước khi có phân loại: lấy loại video, ngành, phong cách của mẫu gốc cùng mã.
        ds = [{**m, **{k: goc[m["ma"]][k] for k in ("nhom", "loai", "phong_cach")}} if "loai" not in m and m["ma"] in goc else m for m in ds]
        co = {m["ma"] for m in ds}
        # Mẫu mới thêm vào mau.json (sau lần nhân viên sửa) vẫn hiện, xếp cuối danh sách.
        MAU, MAU_PHIEN_BAN = ds + [m for m in MAU_GOC if m["ma"] not in co], ma


def id_youtube(chu):
    """Mã video YouTube từ link (youtube.com/shorts/…, youtu.be/…, watch?v=…, embed/…) hoặc mã 11 ký tự."""
    chu = (chu or "").strip() if isinstance(chu, str) else ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", chu):
        return chu
    m = re.search(r"(?:youtu\.be/|/shorts/|/embed/|/live/|[?&]v=)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])", chu)
    return m.group(1) if m else ""


def duong_anh_mau(m, co):
    """Đường dẫn ảnh bìa của mẫu ở một cỡ: ảnh nhân viên tải lên, hoặc ảnh gốc trong web/anh-mau/. Phải trùng anhMau() trong app.js."""
    if m.get("anh_moi"):
        return f"/anh-mau-tai/{m['ma']}/{m['anh_moi']}/{co}.{'jpg' if co == 'jpg' else 'webp'}"
    return {"goc": f"/anh-mau/{m['ma']}.webp", "jpg": f"/anh-mau/{m['ma']}.jpg"}.get(co, f"/anh-mau/{co}/{m['ma']}.webp")


def lam_anh_mau(du_lieu):
    """Ảnh nhân viên tải lên: xoay theo EXIF, cắt giữa về khổ dọc 9:16, làm đủ bốn cỡ trang dùng."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(du_lieu)) as anh:
            if anh.format not in ("JPEG", "PNG", "WEBP") or getattr(anh, "is_animated", False):
                raise ValueError("kiểu ảnh")
            anh.load()
            anh = ImageOps.exif_transpose(anh)
            if anh.width < 180 or anh.height < 320:
                raise ValueError("nhỏ")
            nen = Image.new("RGB", anh.size, "white")
            nen.paste(anh.convert("RGBA"), mask=anh.convert("RGBA").getchannel("A"))
    ra = {}
    for co, (r, c, dinh_dang) in CO_ANH_MAU.items():
        nho = ImageOps.fit(nen, (r, c), Image.LANCZOS, centering=(0.5, 0.5))
        tep = io.BytesIO()
        nho.save(tep, format=dinh_dang, quality=82 if dinh_dang == "WEBP" else 86, **({"method": 6} if dinh_dang == "WEBP" else {"optimize": True, "progressive": True}))
        ra[co] = tep.getvalue()
    return ra


def kiem_mau(moi):
    """Kiểm tra danh sách video mẫu nhân viên gửi lên. Trả danh sách đã làm sạch hoặc báo ValueError (câu báo lỗi tiếng Việt)."""
    if not isinstance(moi, list) or not moi:
        raise ValueError("Danh sách video mẫu chưa đúng.")
    if len(moi) > 80:
        raise ValueError("Nhiều nhất 80 video mẫu.")
    cu = {m["ma"]: m for m in MAU}
    khoa = set(mau_trong_cau_hoi())
    ra, da_co = [], set()
    for m in moi:
        if not isinstance(m, dict):
            raise ValueError("Danh sách video mẫu chưa đúng.")
        ma = m.get("ma") if isinstance(m.get("ma"), str) else ""
        if not re.fullmatch(r"[A-Z0-9]{2,12}", ma):
            raise ValueError(f'Mã mẫu "{ma[:20]}" chưa đúng: 2 đến 12 chữ in hoa hoặc số, ví dụ ST120.')
        if ma in da_co:
            raise ValueError(f"Mã mẫu {ma} bị trùng.")
        da_co.add(ma)
        ten = _chu_bo(m.get("ten"), 80, f"Tên video {ma}")
        if len(ten) < 3:
            raise ValueError(f"Tên video {ma} ngắn quá.")
        yt = id_youtube(m.get("id"))
        if not yt:
            raise ValueError(f"Link YouTube của {ma} chưa đúng. Anh chị dán link dạng youtube.com/shorts/… hoặc youtu.be/….")
        hien = m.get("hien") if m.get("hien") in CACH_HIEN else "video"
        if m.get("loai") not in LOAI:
            raise ValueError(f"Video {ma} chưa chọn loại video.")
        if m.get("nhom") not in NGANH:
            raise ValueError(f"Video {ma} chưa chọn ngành.")
        if m.get("phong_cach") not in PHONG_CACH:
            raise ValueError(f"Video {ma} chưa chọn phong cách.")
        sach = {"ma": ma, "ten": ten, "nhom": m["nhom"], "loai": m["loai"], "phong_cach": m["phong_cach"],
                "kieu": _chu_bo(m.get("kieu"), 60, f"Kiểu video {ma}", False), "id": yt, "hien": hien}
        so_lieu = {}
        for k in ("tim", "binh_luan", "chia_se"):
            v = (m.get("so_lieu") or {}).get(k) if isinstance(m.get("so_lieu"), dict) else None
            if v in (None, ""):
                continue
            if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 2_000_000_000:
                raise ValueError(f"Số liệu bài đăng của {ma} chưa đúng.")
            so_lieu[k] = v
        if so_lieu:
            sach["so_lieu"] = so_lieu
        anh = m.get("anh_moi")
        if anh:
            if not isinstance(anh, str) or not re.fullmatch(r"[0-9a-f]{8,40}", anh) or not sql(
                    "SELECT 1 FROM anh_mau WHERE ma=? AND ban=? AND co='goc'", (ma, anh), "mot"):
                raise ValueError(f"Ảnh bìa của {ma} chưa tải lên xong. Anh chị chọn lại ảnh bìa.")
            sach["anh_moi"] = anh
        elif not (WEB / "anh-mau" / f"{ma}.webp").is_file():    # không có ảnh tải lên thì phải có ảnh gốc trong web/anh-mau/
            raise ValueError(f"Video {ma} chưa có ảnh bìa. Anh chị chọn ảnh bìa cho video này.")
        if m.get("an") is True:
            if ma in khoa:
                raise ValueError(f"Video {ma} đang là lựa chọn ở câu chọn kiểu video của phiếu nên chưa ẩn được.")
            sach["an"] = True
        ra.append(sach)
    thieu = set(cu) - da_co
    if thieu:
        raise ValueError("Không xóa hẳn video mẫu; muốn bỏ thì bấm “Ẩn khỏi trang”.")
    if sum(not m.get("an") for m in ra) < 3:
        raise ValueError("Trang khách cần ít nhất 3 video mẫu đang hiện.")
    return ra


def du_lieu_sua_mau():
    dong = sql("SELECT tao_luc, ghi_chu FROM mau_video ORDER BY tao_luc DESC, id DESC LIMIT 1", lay="mot")
    kieu = list(dict.fromkeys([m["kieu"] for m in MAU if m.get("kieu")] + [
        ten_lua_chon(lc) for so in (11,) if so in CAU_THEO_SO for lc in CAU_THEO_SO[so]["truong"][0].get("lua_chon", [])]))
    return {"mau": MAU, "phien_ban": MAU_PHIEN_BAN, "lan_sua": {"luc": dong[0], "ghi_chu": dong[1]} if dong else None,
            "khoa": {"trong_cau_hoi": mau_trong_cau_hoi(), "noi_bat": MAU_NOI_BAT, "anh_san": [m["ma"] for m in MAU_GOC]},
            "goi_y": {"kieu": kieu}, "cach_hien": CACH_HIEN, "phan_loai": phan_loai()}


def phan_loai():
    return {"loai": [{"id": l["id"], "ten": l["ten"]} for l in LOAI.values()], "nganh": NGANH, "phong_cach": PHONG_CACH}


async def nv_mau(request):
    """GET: danh sách video mẫu (cả mẫu đang ẩn). PUT: lưu danh sách mới (trang khách cập nhật sau vài phút vì CDN)."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    await run_in_threadpool(dam_bao_mau, True)
    if request.method == "GET":
        return JSONResponse(await run_in_threadpool(du_lieu_sua_mau))
    du_lieu = await doc_json(request, 200_000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    if du_lieu.get("phien_ban") != MAU_PHIEN_BAN:
        return loi("DA_CO_BAN_MOI", "Danh sách video mẫu vừa được người khác sửa. Anh chị tải lại để xem bản mới rồi sửa tiếp.", 409)
    try:
        ds = await run_in_threadpool(kiem_mau, du_lieu.get("mau"))
    except ValueError as e:
        return loi("SAI_MAU_VIDEO", str(e), 422)
    ghi_chu = _chu_bo(du_lieu.get("ghi_chu"), 200, "Ghi chú", False) if isinstance(du_lieu.get("ghi_chu"), str) else ""

    def luu():
        ma = datetime.now(GIO_VN).strftime("%Y%m%d%H%M%S%f") + "-" + secrets.token_hex(3)
        sql("INSERT INTO mau_video (id, tao_luc, noi_dung, ghi_chu) VALUES (?, ?, ?, ?)",
            (ma, bay_gio(), json.dumps(ds, ensure_ascii=False), ghi_chu or "Sửa video mẫu"))
        dam_bao_mau(ngay=True)
        return du_lieu_sua_mau()
    return JSONResponse(await run_in_threadpool(luu))


async def nv_tai_anh_mau(request):
    """Nhân viên tải ảnh bìa cho một mẫu (mẫu mới hoặc đổi ảnh). Ảnh chỉ được dùng khi danh sách được lưu."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    ma = request.query_params.get("ma", "")
    if not re.fullmatch(r"[A-Z0-9]{2,12}", ma):
        return loi("SAI_MA_MAU", "Mã mẫu chưa đúng: 2 đến 12 chữ in hoa hoặc số.")
    async with request.form(max_files=1, max_fields=2, max_part_size=10_000) as form:
        tep = form.get("anh")
        if not hasattr(tep, "read"):
            return loi("THIEU_ANH", "Chưa có ảnh nào được chọn.")
        du_lieu = await tep.read(ANH_NANG_NHAT + 1)
    if len(du_lieu) > ANH_NANG_NHAT:
        return loi("ANH_QUA_NANG", f"Ảnh nặng quá {MB_ANH} MB.", 413)
    try:
        cac_co = await run_in_threadpool(lam_anh_mau, du_lieu)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        if str(e) == "nhỏ":
            return loi("ANH_NHO", "Ảnh nhỏ quá. Anh chị chọn ảnh dọc ít nhất 360 × 640 điểm ảnh.")
        return loi("SAI_KIEU_ANH", "Ảnh không hợp lệ. Chỉ nhận ảnh tĩnh JPG, PNG hoặc WebP.")
    ban = secrets.token_hex(6)

    def ghi():
        luc = bay_gio()
        for co, b in cac_co.items():
            sql("INSERT INTO anh_mau (ma, ban, co, du_lieu, tao_luc) VALUES (?, ?, ?, ?, ?)", (ma, ban, co, b, luc))
        # Giữ ảnh đang dùng và ba lần tải gần nhất của mẫu này; bỏ các bản cũ hơn.
        dang_dung = {m.get("anh_moi") for m in MAU if m["ma"] == ma}
        cac_ban = [d[0] for d in sql("SELECT DISTINCT ban, tao_luc FROM anh_mau WHERE ma=? ORDER BY tao_luc DESC", (ma,), "tat")]
        for cu in cac_ban[3:]:
            if cu not in dang_dung:
                sql("DELETE FROM anh_mau WHERE ma=? AND ban=?", (ma, cu))
    await run_in_threadpool(ghi)
    return JSONResponse({"anh_moi": ban, "xem": duong_anh_mau({"ma": ma, "anh_moi": ban}, "nho")}, status_code=201)


async def anh_mau_tai(request):
    p = request.path_params
    co = {"goc.webp": "goc", "nho.webp": "nho", "tuong.webp": "tuong", "jpg.jpg": "jpg"}.get(p["ten"])
    if not co or not re.fullmatch(r"[A-Z0-9]{2,12}", p["ma"]) or not re.fullmatch(r"[0-9a-f]{8,40}", p["ban"]):
        return Response(status_code=404)
    dong = await run_in_threadpool(sql, "SELECT du_lieu FROM anh_mau WHERE ma=? AND ban=? AND co=?", (p["ma"], p["ban"], co), "mot")
    if not dong:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return Response(bytes(dong[0]), media_type="image/jpeg" if co == "jpg" else "image/webp",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


# ---------- Phần của khách ----------

MAU_DAU = "ST025"   # phải trùng mẫu đầu của maNoiBat trong web/app.js


def mau_kem_doan_ngan():
    """Mẫu nào có tệp web/video-mau/<mã>.mp4 hoặc .webm thì trang sẽ phát tệp đó thay cho YouTube."""
    ket_qua = []
    for m in mau_dang_hien():
        doan = next((f"/video-mau/{m['ma']}.{duoi}" for duoi in ("mp4", "webm") if (WEB / "video-mau" / f"{m['ma']}.{duoi}").is_file()), "")
        ket_qua.append({**m, "doan": doan})
    return ket_qua


def du_lieu_cau_hinh():
    return {"studio": TEN_STUDIO, "hen_phan_hoi": HEN_PHAN_HOI, "zalo": LINK_ZALO, "lien_he": LIEN_HE_HIEN_THI, "lien_he_url": LINK_LIEN_HE,
            "bo_cau_hoi": BO_CAU_HOI, "mau": mau_kem_doan_ngan(), "danh_gia": DANH_GIA, "phan_loai": phan_loai(),
            "anh": {"toi_da": ANH_TOI_DA, "nang_nhat": ANH_NANG_NHAT, "logo_toi_da": LOGO_TOI_DA}}


async def cau_hinh(request):
    return JSONResponse(du_lieu_cau_hinh())


async def ghi_luot_xem(request):
    du_lieu = await doc_json(request, 2000) or {}
    if qua_nhieu(("xem", dia_chi_khach(request)), 30, 3600):
        return Response(status_code=204)
    ngay, nguon = bay_gio()[:10], sach_nguon(du_lieu.get("nguon"))

    def ghi():
        sql("INSERT INTO luot_xem (ngay, nguon, so) VALUES (?,?,1) "
            "ON CONFLICT (ngay, nguon) DO UPDATE SET so=luot_xem.so+1", (ngay, nguon))

    await run_in_threadpool(ghi)
    return Response(status_code=204)


async def mo_phieu(request):
    du_lieu = await doc_json(request, 2000) or {}
    if du_lieu.get("dong_y_luu") is not True:
        return loi("CHUA_DONG_Y_LUU", "Quý khách hàng vui lòng đồng ý lưu bản nháp trước khi bắt đầu.")
    if qua_nhieu(("mo", dia_chi_khach(request)), 8, 3600) or qua_nhieu("mo-tat-ca", 300, 3600):
        return loi("QUA_NHIEU", "Quý khách hàng mở phiếu quá nhiều lần trong một giờ. Vui lòng thử lại sau.", 429)
    ma, luc = secrets.token_urlsafe(24), bay_gio()
    await run_in_threadpool(sql, "INSERT INTO phieu (id, tao_luc, sua_luc, nguon, dong_y_luu_luc) VALUES (?,?,?,?,?)",
                            (ma, luc, luc, sach_nguon(du_lieu.get("nguon")), luc))
    return JSONResponse({"id": ma}, status_code=201)


KENH_NHANH = ("Zalo", "Điện thoại")
# Những câu khách được trả lời thêm ngay sau khi gửi tư vấn nhanh (không bắt buộc).
KHOA_BO_SUNG = {"ten": "19.ten", "han": "17.han", "ngan_sach": "18.ngan_sach", "noi_dang": "7.noi_dang"}
# Câu trả lời khách bấm ở phần "Gợi ý kiểu video", gửi kèm yêu cầu tư vấn nhanh.
KHOA_GOI_Y = ("2.nhom", "7.noi_dang", "4.muc_dich")
HAN_BO_SUNG = timedelta(hours=24)


def cung_yeu_cau(da_luu, moi):
    """Cùng một yêu cầu tư vấn nhanh nếu các thông tin gốc giống nhau; phần khách bổ sung sau không tính."""
    return all(da_luu.get(k) == v for k, v in moi.items())


def so_dien_thoai(gia_tri):
    """Đưa số về dạng 0xxxxxxxxx để so sánh: 0901 234 567, +84901234567 và 84901234567 là một số."""
    so = re.sub(r"[\s.\-()]", "", gia_tri or "").removeprefix("+")
    return "0" + so[2:] if so.startswith("84") and len(so) == 11 else so


async def bo_sung_tu_van(request):
    du_lieu = await doc_json(request, 4000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Yêu cầu chưa đúng. Quý khách hàng vui lòng thử lại.")
    ma_gui = du_lieu.get("ma_gui")
    if not isinstance(ma_gui, str) or not re.fullmatch(r"[a-f0-9]{48}", ma_gui):
        return loi("SAI_MA_GUI", "Mã yêu cầu chưa đúng. Quý khách hàng vui lòng tải lại trang.")
    if qua_nhieu(("bo-sung", dia_chi_khach(request)), 20, 3600):
        return loi("QUA_NHIEU", "Quý khách hàng gửi quá nhiều lần. Vui lòng thử lại sau.", 429)
    them = lam_sach({khoa: du_lieu.get(ten) for ten, khoa in KHOA_BO_SUNG.items()})
    if not them:
        return loi("TRONG", "Quý khách hàng chưa chọn hoặc điền thông tin nào.")
    ma = "tv_" + ma_gui

    def ghi():
        with khoa_phieu(ma) as (chay, dong):
            if not dong:
                return "khong-thay"
            tra_loi_cu, tao_luc = chay("SELECT tra_loi, tao_luc FROM phieu WHERE id=?", (ma,)).fetchone()
            tra_loi = json.loads(tra_loi_cu or "{}")
            if tra_loi.get("_loai") != "tu-van-nhanh":
                return "khong-thay"
            if datetime.now(GIO_VN) - datetime.strptime(tao_luc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=GIO_VN) > HAN_BO_SUNG:
                return "het-han"
            tra_loi.update(them)
            chay("UPDATE phieu SET tra_loi=?, sua_luc=? WHERE id=?", (json.dumps(tra_loi, ensure_ascii=False), bay_gio(), ma))
            chay("UPDATE ho_so SET trang_thai='dang-soan' WHERE phieu_id=?", (ma,))   # nội dung đổi: bản đã chốt (nếu có) thành bản cũ
        return "xong"

    kq = await run_in_threadpool(ghi)
    if kq == "khong-thay":
        return loi("KHONG_THAY", "Không tìm thấy yêu cầu tư vấn này.", 404)
    if kq == "het-han":
        return loi("HET_HAN", "Yêu cầu này đã gửi quá lâu. Quý khách hàng vui lòng gửi yêu cầu chi tiết.", 409)
    return JSONResponse({"da_luu": True})


async def gui_tu_van(request):
    du_lieu = await doc_json(request, 4000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Yêu cầu chưa đúng. Quý khách hàng vui lòng thử lại.")
    if du_lieu.get("trang_web"):
        return JSONResponse({"da_gui": True}, status_code=201)
    if du_lieu.get("dong_y") is not True:
        return loi("CHUA_DONG_Y", "Quý khách hàng vui lòng đồng ý để chúng tôi liên hệ tư vấn.")
    san_pham, lien_he = du_lieu.get("san_pham"), du_lieu.get("lien_he")
    if not isinstance(san_pham, str) or not 1 <= len(san_pham.strip()) <= 300:
        return loi("THIEU_SAN_PHAM", "Quý khách hàng vui lòng nhập tên sản phẩm, tối đa 300 ký tự.")
    if not isinstance(lien_he, str) or len(lien_he) > 30:
        return loi("SAI_LIEN_HE", "Quý khách hàng vui lòng kiểm tra số điện thoại.")
    so = re.sub(r"[\s.\-()]", "", lien_he)
    if not re.fullmatch(r"(?:0\d{9}|\+?84\d{9}|\+(?!84)[1-9]\d{7,13})", so):
        return loi("SAI_LIEN_HE", "Quý khách hàng vui lòng kiểm tra số điện thoại, ví dụ 0901 234 567 hoặc +81 90 1234 5678.")
    ma_gui = du_lieu.get("ma_gui")
    if not isinstance(ma_gui, str) or not re.fullmatch(r"[a-f0-9]{48}", ma_gui):
        return loi("SAI_MA_GUI", "Mã yêu cầu chưa đúng. Quý khách hàng vui lòng tải lại trang.")
    ma_mau = du_lieu.get("ma_mau", "")
    if not isinstance(ma_mau, str):
        return loi("SAI_MAU", "Mẫu tham khảo chưa đúng.")
    m = next((m for m in mau_dang_hien() if m["ma"] == ma_mau), None)
    if ma_mau and m is None:
        return loi("SAI_MAU", "Mẫu này không còn trong danh sách. Quý khách hàng có thể bỏ chọn mẫu rồi gửi lại.")
    kenh = du_lieu.get("kenh", "Điện thoại")
    if kenh not in KENH_NHANH:
        return loi("SAI_KENH", "Quý khách hàng vui lòng chọn Zalo hoặc gọi điện.")
    them = du_lieu.get("them") or {}
    if not isinstance(them, dict):
        return loi("SAI_DU_LIEU", "Yêu cầu chưa đúng. Quý khách hàng vui lòng thử lại.")
    tra_loi = {**lam_sach({k: them.get(k) for k in KHOA_GOI_Y}),
               "1.san_pham": san_pham.strip(), "19.kenh": kenh, "19.dia_chi": so, "_loai": "tu-van-nhanh"}
    if m:
        tra_loi["_mau"] = m["ma"]
        if m.get("kieu"):
            tra_loi["11.kieu"] = [m["kieu"]]
    ma = "tv_" + ma_gui
    cu = await run_in_threadpool(lay_phieu, ma)
    if cu:
        if not cung_yeu_cau(cu["tra_loi"], tra_loi):
            return loi("MA_DA_DUNG", "Nội dung yêu cầu đã thay đổi. Quý khách hàng vui lòng sửa thông tin rồi gửi lại.", 409)
        return JSONResponse({"da_gui": True})
    if qua_nhieu(("tu-van", dia_chi_khach(request)), 5, 3600) or qua_nhieu("tu-van-tat-ca", 300, 3600):
        return loi("QUA_NHIEU", "Quý khách hàng đã gửi nhiều yêu cầu. Vui lòng thử lại sau hoặc liên hệ studio qua kênh đã biết.", 429)
    luc = bay_gio()
    await run_in_threadpool(sql,
        "INSERT INTO phieu (id,tao_luc,sua_luc,gui_luc,nguon,nhom_dang_dung,tra_loi,dong_y_gui_luc) "
        "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
        (ma, luc, luc, luc, sach_nguon(du_lieu.get("nguon")), THU_TU_NHOM[-1], json.dumps(tra_loi, ensure_ascii=False), luc))
    da_luu = await run_in_threadpool(lay_phieu, ma)
    if not da_luu or not cung_yeu_cau(da_luu["tra_loi"], tra_loi):
        return loi("MA_DA_DUNG", "Nội dung yêu cầu đã thay đổi. Quý khách hàng vui lòng sửa thông tin rồi gửi lại.", 409)
    return JSONResponse({"da_gui": True}, status_code=201)


def lay_phieu(ma):
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,60}", ma or ""):
        return None
    dong = sql("SELECT id, tao_luc, sua_luc, gui_luc, nguon, nhom_dang_dung, tra_loi FROM phieu WHERE id=? AND xoa_luc IS NULL", (ma,), "mot")
    if not dong:
        return None
    return {"id": dong[0], "tao_luc": dong[1], "sua_luc": dong[2], "gui_luc": dong[3], "nguon": dong[4],
            "nhom_dang_dung": dong[5], "tra_loi": json.loads(dong[6] or "{}")}


def danh_sach_anh(ma):
    dong = sql("SELECT id, ten, kich_thuoc, vai_tro FROM anh WHERE phieu_id=? ORDER BY tao_luc", (ma,), "tat")
    return [{"id": d[0], "ten": d[1], "kich_thuoc": d[2], "vai_tro": d[3] or ""} for d in dong]


async def xem_phieu(request):
    phieu = await run_in_threadpool(lay_phieu, request.path_params["ma"])
    if not phieu:
        return loi("KHONG_THAY", "Không tìm thấy phiếu này.", 404)
    anh = await run_in_threadpool(danh_sach_anh, phieu["id"])
    return JSONResponse({"tra_loi": phieu["tra_loi"], "nhom_dang_dung": phieu["nhom_dang_dung"],
                         "da_gui": bool(phieu["gui_luc"]), "anh": anh})


async def luu_phieu(request):
    du_lieu = await doc_json(request)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    phieu = await run_in_threadpool(lay_phieu, request.path_params["ma"])
    if not phieu:
        return loi("KHONG_THAY", "Không tìm thấy phiếu này.", 404)
    if phieu["gui_luc"]:
        return loi("DA_GUI", "Phiếu này đã được gửi.", 409)
    if qua_nhieu(("luu", phieu["id"]), 300, 3600):
        return loi("QUA_NHIEU", "Quý khách hàng lưu quá nhiều lần. Vui lòng chờ ít phút.", 429)
    tra_loi = lam_sach(du_lieu.get("tra_loi"))
    nhom = du_lieu.get("nhom") if du_lieu.get("nhom") in THU_TU_NHOM else phieu["nhom_dang_dung"]
    def ghi():
        with khoa_phieu(phieu["id"]) as (chay, dong):
            if not dong or dong[0]:
                return False
            chay("UPDATE phieu SET tra_loi=?, nhom_dang_dung=?, sua_luc=?, bo=? WHERE id=?",
                 (json.dumps(tra_loi, ensure_ascii=False), nhom, bay_gio(), tra_loi.get("_bo"), phieu["id"]))
            if du_lieu.get("dong_y_luu") is True:
                chay("UPDATE phieu SET dong_y_luu_luc=COALESCE(dong_y_luu_luc, ?) WHERE id=?", (bay_gio(), phieu["id"]))
        return True
    if not await run_in_threadpool(ghi):
        return loi("DA_GUI", "Phiếu này đã được gửi.", 409)
    return JSONResponse({"da_luu": True})


def chuan_hoa_anh(du_lieu):
    """Giải mã toàn bộ ảnh, chặn ảnh lỗi/quá lớn và loại bỏ metadata."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(du_lieu)) as anh:
            if anh.format not in ("JPEG", "PNG", "WEBP") or getattr(anh, "is_animated", False):
                raise ValueError("Chỉ nhận ảnh tĩnh JPG, PNG hoặc WEBP.")
            dinh_dang = anh.format
            anh.verify()
        with Image.open(io.BytesIO(du_lieu)) as anh:
            anh.load()
            anh = ImageOps.exif_transpose(anh)
            anh = anh.convert("RGB" if dinh_dang == "JPEG" else "RGBA" if "A" in anh.getbands() or "transparency" in anh.info else "RGB")
            # Tạo ảnh mới để không sao chép EXIF, bình luận hoặc hồ sơ màu của tệp gốc.
            sach = Image.new(anh.mode, anh.size)
            sach.paste(anh)
            tep = io.BytesIO()
            sach.save(tep, format=dinh_dang)
            return tep.getvalue(), Image.MIME[dinh_dang]


async def tai_anh(request):
    phieu = await run_in_threadpool(lay_phieu, request.path_params["ma"])
    if not phieu:
        return loi("KHONG_THAY", "Không tìm thấy phiếu này.", 404)
    if phieu["gui_luc"]:
        return loi("DA_GUI", "Phiếu này đã được gửi.", 409)
    async with request.form(max_files=1, max_fields=5, max_part_size=200_000) as form:
        tep = form.get("anh")
        if not hasattr(tep, "read"):
            return loi("THIEU_ANH", "Chưa có ảnh nào được chọn.")
        du_lieu = await tep.read(ANH_NANG_NHAT + 1)
        ten_goc = tep.filename or "anh"
        vai_tro = form.get("vai_tro")
        vai_tro = vai_tro if isinstance(vai_tro, str) and vai_tro in VAI_TRO_ANH else ""
    if len(du_lieu) > ANH_NANG_NHAT:
        return loi("ANH_QUA_NANG", f"Ảnh nặng quá {MB_ANH} MB. Quý khách hàng vui lòng chọn ảnh nhẹ hơn.", 413)
    try:
        du_lieu, kieu = await run_in_threadpool(chuan_hoa_anh, du_lieu)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return loi("SAI_KIEU_ANH", "Ảnh không hợp lệ hoặc quá lớn. Chỉ nhận ảnh tĩnh JPG, PNG hoặc WEBP, tối đa 20 triệu điểm ảnh.")
    if len(du_lieu) > ANH_NANG_NHAT:
        return loi("ANH_QUA_NANG", f"Ảnh sau xử lý nặng quá {MB_ANH} MB. Quý khách hàng vui lòng chọn ảnh nhỏ hơn.", 413)
    ten = re.sub(r"[^\w.\- ]", "_", os.path.basename(ten_goc))[:80] or "anh"

    def ghi():
        with khoa_phieu(phieu["id"]) as (chay, dong):
            if not dong or dong[0]:
                return "DA_GUI"
            so = chay("SELECT COUNT(*) FROM anh WHERE phieu_id=? AND vai_tro=?", (phieu["id"], vai_tro)).fetchone()[0]
            if so >= (LOGO_TOI_DA if vai_tro == "logo" else ANH_TOI_DA):
                return "DU_LOGO" if vai_tro == "logo" else "DU_ANH"
            chay("INSERT INTO anh (id, phieu_id, ten, kieu, kich_thuoc, du_lieu, tao_luc, vai_tro) VALUES (?,?,?,?,?,?,?,?)",
                 (secrets.token_urlsafe(12), phieu["id"], ten, kieu, len(du_lieu), du_lieu, bay_gio(), vai_tro))
        return "OK"

    ket_qua = await run_in_threadpool(ghi)
    if ket_qua == "DA_GUI":
        return loi("DA_GUI", "Phiếu này đã được gửi.", 409)
    if ket_qua == "DU_ANH":
        return loi("DU_ANH", f"Mỗi phiếu gửi tối đa {ANH_TOI_DA} ảnh.")
    if ket_qua == "DU_LOGO":
        return loi("DU_LOGO", "Mỗi phiếu gửi một tệp logo. Quý khách hàng vui lòng bỏ logo cũ trước khi gửi logo khác.")
    return JSONResponse({"anh": await run_in_threadpool(danh_sach_anh, phieu["id"])}, status_code=201)


async def xoa_anh(request):
    def xoa():
        with khoa_phieu(request.path_params["ma"]) as (chay, dong):
            if not dong or dong[0]:
                return False
            chay("DELETE FROM anh WHERE id=? AND phieu_id=?", (request.path_params["anh"], request.path_params["ma"]))
        return True
    if not await run_in_threadpool(xoa):
        return loi("KHONG_THAY", "Không tìm thấy phiếu đang dở này.", 404)
    return JSONResponse({"anh": await run_in_threadpool(danh_sach_anh, request.path_params["ma"])})


async def gui_phieu(request):
    du_lieu = await doc_json(request)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    phieu = await run_in_threadpool(lay_phieu, request.path_params["ma"])
    if not phieu:
        return loi("KHONG_THAY", "Không tìm thấy phiếu này.", 404)
    if phieu["gui_luc"]:
        return JSONResponse({"da_gui": True, "tom_tat": tom_tat(phieu["tra_loi"])})
    if du_lieu.get("trang_web"):  # ô ẩn, người thật không thấy và không điền
        return JSONResponse({"da_gui": True, "tom_tat": []})
    if du_lieu.get("dong_y") is not True:
        return loi("CHUA_DONG_Y", "Quý khách hàng vui lòng đánh dấu ô đồng ý trước khi gửi.")
    tra_loi = lam_sach(du_lieu.get("tra_loi")) if "tra_loi" in du_lieu else phieu["tra_loi"]
    thieu = tim_thieu(tra_loi)
    if thieu:
        return JSONResponse({"loi": {"ma": "CON_THIEU", "thong_bao": thieu[0]["thong_bao"], "thieu": thieu}}, status_code=422)
    tu_van = du_lieu.get("tu_van")
    tu_van = tu_van if isinstance(tu_van, str) and re.fullmatch(r"[a-f0-9]{48}", tu_van) else ""

    def ghi():
        with khoa_phieu(phieu["id"]) as (chay, dong):
            if not dong:
                return None
            if dong[0]:
                return json.loads(chay("SELECT tra_loi FROM phieu WHERE id=?", (phieu["id"],)).fetchone()[0])
            luc = bay_gio()
            chay("UPDATE phieu SET tra_loi=?, gui_luc=?, sua_luc=?, nhom_dang_dung=?, dong_y_gui_luc=?, bo=? WHERE id=?",
                 (json.dumps(tra_loi, ensure_ascii=False), luc, luc, THU_TU_NHOM[-1], luc, tra_loi.get("_bo"), phieu["id"]))
        return gop_tu_van(phieu["id"], tra_loi, tu_van) if tu_van else tra_loi
    da_luu = await run_in_threadpool(ghi)
    if da_luu is None:
        return loi("KHONG_THAY", "Không tìm thấy phiếu này.", 404)
    return JSONResponse({"da_gui": True, "tom_tat": tom_tat(da_luu)})


def gop_tu_van(ma_phieu, tra_loi, ma_gui):
    """Khách đã gửi tư vấn nhanh rồi điền tiếp phiếu chi tiết: gộp làm một yêu cầu, giữ mẫu đã chọn
    và trạng thái đã liên hệ. Chỉ gộp khi số điện thoại trùng nhau."""
    ma_tv = "tv_" + ma_gui
    with khoa_phieu(ma_tv) as (chay, dong):
        if not dong:
            return tra_loi
        cu, lien_he_luc, tao_luc = chay("SELECT tra_loi, lien_he_luc, tao_luc FROM phieu WHERE id=?", (ma_tv,)).fetchone()
        cu = json.loads(cu or "{}")
        if cu.get("_loai") != "tu-van-nhanh" or so_dien_thoai(cu.get("19.dia_chi")) != so_dien_thoai(tra_loi.get("19.dia_chi")):
            return tra_loi
        moi = {**tra_loi, "_tu_tu_van": tao_luc}
        if cu.get("_mau"):
            moi["_mau"] = cu["_mau"]
        chay("UPDATE phieu SET tra_loi=?, lien_he_luc=COALESCE(lien_he_luc, ?) WHERE id=?",
             (json.dumps(moi, ensure_ascii=False), lien_he_luc, ma_phieu))
        chay("DELETE FROM anh WHERE phieu_id=?", (ma_tv,))
        for bang in ("ho_so", "ban_chot", "quyet_dinh", "link_khach"):   # hồ sơ lập trên yêu cầu tư vấn nhanh: lập lại trên phiếu chi tiết
            chay(f"DELETE FROM {bang} WHERE phieu_id=?", (ma_tv,))
        chay("DELETE FROM phieu WHERE id=?", (ma_tv,))
        chay("UPDATE lich_su_phieu SET phieu_id=? WHERE phieu_id=?", (ma_phieu, ma_tv))   # lịch sử liên hệ theo sang phiếu đã gộp
    return moi


# ---------- Phần của nhân viên ----------

def ky(han):
    """Chữ ký phiên đăng nhập. Gắn cả dấu vân tay của mật khẩu nhân viên: đổi ADMIN_PASSWORD là mọi máy đang đăng nhập
    bị đăng xuất (dùng khi nghi lộ mật khẩu hoặc có người nghỉ việc)."""
    van_tay = hashlib.sha256(("bp-phien|" + MAT_KHAU_NHAN_VIEN).encode()).hexdigest()[:16]
    return hmac.new(KHOA_BI_MAT, f"{han}.{van_tay}".encode(), hashlib.sha256).hexdigest()


def la_nhan_vien(request):
    gia_tri = request.cookies.get(TEN_COOKIE, "")
    han, _, chu_ky = gia_tri.partition(".")
    return bool(han.isdigit() and int(han) > time.time() and hmac.compare_digest(chu_ky, ky(han)))


# Chặn đoán mật khẩu: tối đa SAI_MOT_MAY lần sai mỗi 15 phút từ một địa chỉ, và SAI_TAT_CA lần sai mỗi 15 phút trên toàn trang
# (kẻ đoán dùng nhiều địa chỉ). Đếm trong cơ sở dữ liệu nên đúng cả khi Vercel chạy nhiều bản máy chủ cùng lúc.
SAI_MOT_MAY, SAI_TAT_CA, PHUT_KHOA = 8, 100, 15


def ip_rut_gon(ip):
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip or ""):
        return ".".join(ip.split(".")[:3]) + ".x"
    if ":" in (ip or ""):
        return ":".join(ip.split(":")[:3]) + ":…"
    return "không rõ"


def thiet_bi(ua):
    """Tên ngắn của thiết bị, trình duyệt theo User-Agent (để nhân viên nhận ra lần đăng nhập lạ)."""
    ua = ua or ""
    he = next((t for k, t in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
                                ("Macintosh", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux")) if k in ua), "Thiết bị khác")
    duyet = next((t for k, t in (("coc_coc", "Cốc Cốc"), ("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"),
                                   ("Chrome/", "Chrome"), ("Safari/", "Safari")) if k in ua), "trình duyệt khác")
    return f"{duyet} trên {he}"


def ghi_dang_nhap(ip, thanh_cong, ua):
    sql("INSERT INTO dang_nhap (id, luc, ip_bam, ip_hien, thanh_cong, thiet_bi) VALUES (?,?,?,?,?,?)",
        (f"{time.time_ns():020d}{secrets.token_hex(4)}", bay_gio(), bam_ip(ip), ip_rut_gon(ip), 1 if thanh_cong else 0, thiet_bi(ua)))


def bam_ip(ip):
    return hashlib.sha256(("bp-dn|" + (ip or "")).encode()).hexdigest()[:24]


def dem_dang_nhap_sai(ip):
    moc = (datetime.now(GIO_VN) - timedelta(minutes=PHUT_KHOA)).strftime("%Y-%m-%d %H:%M:%S")
    mot = sql("SELECT COUNT(*) FROM dang_nhap WHERE thanh_cong=0 AND luc>=? AND ip_bam=?", (moc, bam_ip(ip)), "mot")[0]
    tat_ca = sql("SELECT COUNT(*) FROM dang_nhap WHERE thanh_cong=0 AND luc>=?", (moc,), "mot")[0]
    return int(mot), int(tat_ca)


async def dang_nhap(request):
    du_lieu = await doc_json(request, 2000) or {}
    if not MAT_KHAU_NHAN_VIEN:
        return loi("CHUA_DAT_MAT_KHAU", "Chưa đặt mật khẩu nhân viên. Hãy đặt biến ADMIN_PASSWORD rồi chạy lại.", 503)
    ip = dia_chi_khach(request)
    if qua_nhieu(("dn", ip), SAI_MOT_MAY, PHUT_KHOA * 60):
        return loi("QUA_NHIEU", "Nhập sai quá nhiều lần. Hãy thử lại sau 15 phút.", 429)
    sai_may, sai_het = await run_in_threadpool(dem_dang_nhap_sai, ip)
    if sai_may >= SAI_MOT_MAY:
        return loi("QUA_NHIEU", "Nhập sai quá nhiều lần. Hãy thử lại sau 15 phút.", 429)
    if sai_het >= SAI_TAT_CA:
        return loi("TAM_KHOA", "Trang nhân viên tạm khóa đăng nhập 15 phút vì có nhiều lần nhập sai mật khẩu. "
                   "Máy đang đăng nhập sẵn vẫn dùng được.", 429)
    dung = hmac.compare_digest(str(du_lieu.get("mat_khau", "")).encode(), MAT_KHAU_NHAN_VIEN.encode())
    await run_in_threadpool(ghi_dang_nhap, ip, dung, request.headers.get("user-agent", "")[:400])
    if not dung:
        await asyncio.sleep(0.4)      # làm chậm việc đoán mật khẩu
        return loi("SAI_MAT_KHAU", "Mật khẩu chưa đúng.", 401)
    han = int(time.time()) + 12 * 3600
    tra = JSONResponse({"da_dang_nhap": True})
    tra.set_cookie(TEN_COOKIE, f"{han}.{ky(han)}", max_age=12 * 3600, httponly=True, samesite="strict", secure=COOKIE_AN_TOAN, path="/")
    return tra


def mat_khau_manh(mk):
    """Từ 12 ký tự và có ít nhất hai loại: chữ thường, chữ hoa, số, ký tự khác."""
    loai = sum(bool(re.search(m, mk)) for m in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    return len(mk) >= 12 and loai >= 2


def tinh_trang_bao_mat():
    khoa = os.environ.get("SECRET_KEY", "")
    cai_dat = [
        {"ten": "Mật khẩu nhân viên đủ mạnh", "dat": mat_khau_manh(MAT_KHAU_NHAN_VIEN),
         "cach": "Đặt ADMIN_PASSWORD từ 12 ký tự, có chữ và số (ví dụ ghép 3–4 từ dễ nhớ kèm số). Đổi mật khẩu là mọi máy đang đăng nhập bị đăng xuất."},
        {"ten": "Khóa ký phiên đăng nhập cố định", "dat": len(khoa) >= 32,
         "cach": "Đặt SECRET_KEY là chuỗi ngẫu nhiên từ 32 ký tự. Thiếu biến này thì mỗi bản máy chủ tự tạo khóa riêng, nhân viên hay bị đăng xuất."},
        {"ten": "Cookie đăng nhập chỉ gửi qua HTTPS", "dat": COOKIE_AN_TOAN,
         "cach": "Tự bật trên Vercel. Chạy chỗ khác qua HTTPS thì đặt COOKIE_SECURE=true."},
        {"ten": "Đọc đúng địa chỉ người dùng để chặn đoán mật khẩu", "dat": SAU_PROXY,
         "cach": "Tự bật trên Vercel. Chạy sau máy chủ trung gian khác thì đặt TRUST_PROXY=true."},
        {"ten": "Dữ liệu khách lưu trên PostgreSQL (Neon)", "dat": LA_POSTGRES,
         "cach": "Đặt DATABASE_URL của Neon. Chạy thử trên máy thì dùng SQLite là bình thường."},
    ]
    dong = sql("SELECT luc, thanh_cong, thiet_bi, ip_hien FROM dang_nhap ORDER BY luc DESC, id DESC LIMIT 15", (), "tat")
    moc = (datetime.now(GIO_VN) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    sai_24h = sql("SELECT COUNT(*) FROM dang_nhap WHERE thanh_cong=0 AND luc>=?", (moc,), "mot")[0]
    return {"cai_dat": cai_dat, "sai_24h": int(sai_24h), "gioi_han": {"mot_may": SAI_MOT_MAY, "tat_ca": SAI_TAT_CA, "phut": PHUT_KHOA},
            "dang_nhap": [{"luc": d[0], "thanh_cong": bool(d[1]), "thiet_bi": d[2], "ip": d[3]} for d in dong]}


async def nv_bao_mat(request):
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    return JSONResponse(await run_in_threadpool(tinh_trang_bao_mat))


async def dang_xuat(request):
    tra = JSONResponse({"da_dang_xuat": True})
    tra.delete_cookie(TEN_COOKIE, path="/", secure=COOKIE_AN_TOAN, httponly=True, samesite="strict")
    return tra


def tat_ca_phieu(dieu_kien="p.xoa_luc IS NULL", tham_so=()):
    """Phiếu để xuất Excel: tất cả, hoặc chỉ những phiếu khớp điều kiện (phiếu đã chọn, phiếu đang lọc)."""
    dong = sql("SELECT p.id, p.tao_luc, p.sua_luc, p.gui_luc, p.nguon, p.nhom_dang_dung, p.tra_loi, p.lien_he_luc FROM phieu p WHERE "
               + dieu_kien + " ORDER BY p.tao_luc DESC", tuple(tham_so), "tat")
    so_anh = dict(sql("SELECT phieu_id, COUNT(*) FROM anh GROUP BY phieu_id", (), "tat"))
    so_logo = dict(sql("SELECT phieu_id, COUNT(*) FROM anh WHERE vai_tro='logo' GROUP BY phieu_id", (), "tat"))
    return [{"id": d[0], "tao_luc": d[1], "sua_luc": d[2], "gui_luc": d[3], "nguon": d[4], "nhom_dang_dung": d[5],
             "tra_loi": json.loads(d[6] or "{}"), "lien_he_luc": d[7] or "", "so_anh": so_anh.get(d[0], 0), "so_logo": so_logo.get(d[0], 0)} for d in dong]


def thong_ke():
    # Chỉ lấy số tổng hợp, không tải toàn bộ nội dung phiếu vào bộ nhớ.
    bat_dau, da_gui, cho = sql("SELECT COUNT(*), COALESCE(SUM(CASE WHEN gui_luc IS NOT NULL THEN 1 ELSE 0 END),0), "
                              "COALESCE(SUM(CASE WHEN gui_luc IS NOT NULL AND lien_he_luc IS NULL THEN 1 ELSE 0 END),0) "
                              "FROM phieu WHERE tra_loi<>'{}' AND xoa_luc IS NULL", lay="mot")
    dung = dict(sql("SELECT nhom_dang_dung, COUNT(*) FROM phieu WHERE gui_luc IS NULL AND tra_loi<>'{}' AND xoa_luc IS NULL "
                    "GROUP BY nhom_dang_dung", lay="tat"))
    thung_rac = sql("SELECT COUNT(*) FROM phieu WHERE tra_loi<>'{}' AND xoa_luc IS NOT NULL", lay="mot")[0]
    theo_ho_so = dict(sql("SELECT h.trang_thai, COUNT(*) FROM ho_so h JOIN phieu p ON p.id=h.phieu_id "
                          "WHERE p.xoa_luc IS NULL AND p.gui_luc IS NOT NULL GROUP BY h.trang_thai", lay="tat"))
    nguon = {}
    for ten, so in sql("SELECT nguon, SUM(so) FROM luot_xem GROUP BY nguon", lay="tat"):
        nguon.setdefault(ten or "trực tiếp", {"xem": 0, "gui": 0})["xem"] += int(so)
    for ten, so in sql("SELECT nguon, COUNT(*) FROM phieu WHERE gui_luc IS NOT NULL AND xoa_luc IS NULL GROUP BY nguon", lay="tat"):
        nguon.setdefault(ten or "trực tiếp", {"xem": 0, "gui": 0})["gui"] += int(so)
    # Phiếu chưa chọn nhóm được tính vào nhóm đầu tiên.
    dung[THU_TU_NHOM[0]] = dung.get(THU_TU_NHOM[0], 0) + sum(v for k, v in dung.items() if k not in THU_TU_NHOM)
    return {"mo_trang": sum(v["xem"] for v in nguon.values()), "bat_dau": bat_dau, "da_gui": int(da_gui),
            "cho_lien_he": int(cho), "thung_rac": int(thung_rac),
            "ho_so": {ma: int(theo_ho_so.get(ma, 0)) for ma in ho_so.TEN_TRANG_THAI if ma != "chua-lap"}, "dung_o_nhom": [{"nhom": n["ten"], "so": dung.get(n["id"], 0)} for n in BO_CAU_HOI["nhom"]],
            "theo_nguon": [{"nguon": k, **v} for k, v in sorted(nguon.items())]}


def dieu_kien_loc(tim, trang_thai, bo, hs=""):
    """Điều kiện SQL của bộ lọc trên trang nhân viên: dùng chung cho danh sách, xuất Excel và xóa phiếu đang lọc.
    hs: lọc theo trạng thái hồ sơ thông tin (chua-lap: phiếu đã gửi chưa ai lập hồ sơ)."""
    tim, trang_thai, bo, hs = (x if isinstance(x, str) else "" for x in (tim, trang_thai, bo, hs))
    dieu_kien, tham_so = ["p.tra_loi<>'{}'"], []
    if tim:
        chu = tim.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        dieu_kien.append("LOWER(p.tra_loi) LIKE ? ESCAPE '!'")
        tham_so.append("%" + chu + "%")
    loc = {"dang-do": "p.gui_luc IS NULL", "cho-lien-he": "p.gui_luc IS NOT NULL AND p.lien_he_luc IS NULL",
           "da-lien-he": "p.gui_luc IS NOT NULL AND p.lien_he_luc IS NOT NULL"}
    # "da-xoa": thùng rác. Mọi bộ lọc khác chỉ xét phiếu chưa xóa.
    dieu_kien.append("p.xoa_luc IS NOT NULL" if trang_thai == "da-xoa" else "p.xoa_luc IS NULL")
    if trang_thai in loc:
        dieu_kien.append(loc[trang_thai])
    if bo in LOAI:
        dieu_kien.append("COALESCE(p.bo, ?) = ?")
        tham_so += [BO_MAC_DINH, bo]
    if hs == "chua-lap":
        dieu_kien.append("p.gui_luc IS NOT NULL AND NOT EXISTS (SELECT 1 FROM ho_so h WHERE h.phieu_id=p.id)")
    elif hs in ho_so.TEN_TRANG_THAI:
        dieu_kien.append("EXISTS (SELECT 1 FROM ho_so h WHERE h.phieu_id=p.id AND h.trang_thai=?)")
        tham_so.append(hs)
    return " AND ".join(dieu_kien), tham_so


def ten_khach_va_viec(t):
    """Dòng tiêu đề của phiếu trong danh sách: sản phẩm, đơn vị hoặc sự kiện; dòng phụ: thương hiệu hoặc tên sự kiện."""
    chinh = t.get("1.san_pham") or t.get("21.ten_don_vi") or ""
    phu = t.get("1.thuong_hieu") or t.get("46.ten_su_kien") or t.get("33.vi_tri") or t.get("42.chu_de") or ""
    return chinh, phu


def trang_phieu(trang, tim, trang_thai, bo="", hs=""):
    where, tham_so = dieu_kien_loc(tim, trang_thai, bo, hs)
    tong = sql("SELECT COUNT(*) FROM phieu p WHERE " + where, tham_so, "mot")[0]
    so_trang = max(1, (tong + 19) // 20)
    trang = min(trang, so_trang)
    dong = sql("SELECT p.id, p.tao_luc, p.gui_luc, p.lien_he_luc, p.nguon, p.tra_loi, "
               "(SELECT COUNT(*) FROM anh a WHERE a.phieu_id=p.id), p.xoa_luc, "
               "(SELECT h.trang_thai FROM ho_so h WHERE h.phieu_id=p.id) FROM phieu p WHERE " + where +
               " ORDER BY p.tao_luc DESC, p.id DESC LIMIT 20 OFFSET ?", [*tham_so, (trang - 1) * 20], "tat")
    lich_su = lich_su_cua([d[0] for d in dong])
    phieu = []
    for ma, tao_luc, gui_luc, lien_he_luc, nguon, tra_loi, so_anh, xoa_luc, tt_ho_so in dong:
        t = json.loads(tra_loi or "{}")
        chinh, phu = ten_khach_va_viec(t)
        phieu.append({"id": ma, "tao_luc": tao_luc, "gui_luc": gui_luc, "lien_he_luc": lien_he_luc or "",
                      "loai": t.get("_loai", "chi-tiet"), "bo": bo_cua(t), "ten_bo": LOAI[bo_cua(t)]["ten"],
                      "nguon": nguon or "trực tiếp", "so_anh": so_anh, "san_pham": chinh,
                      "thuong_hieu": phu, "ten": t.get("19.ten", ""),
                      "lien_he": gop(t, "19.dia_chi"), "kenh": t.get("19.kenh", ""), "tom_tat": tom_tat(t),
                      "xoa_luc": xoa_luc or "", "lich_su": lich_su.get(ma, []),
                      "ho_so": tt_ho_so or "", "ten_ho_so": ho_so.TEN_TRANG_THAI.get(tt_ho_so or "chua-lap", "")})
    return {"phieu": phieu, "trang": trang, "so_trang": so_trang, "tong": tong}


# ---------- Lịch sử xử lý phiếu, thùng rác ----------
NGAY_GIU_THUNG_RAC = 30
VIEC_PHIEU = {"lien-he": "Đánh dấu đã liên hệ", "bo-lien-he": "Bỏ đánh dấu đã liên hệ",
              "xoa": "Xóa vào thùng rác", "khoi-phuc": "Khôi phục từ thùng rác",
              "hs-gui-duyet": "Gửi hồ sơ thông tin vào duyệt", "hs-duyet": "Duyệt hồ sơ thông tin (cổng 01)",
              "hs-can-sua": "Yêu cầu sửa hồ sơ thông tin", "hs-tu-choi": "Từ chối hồ sơ thông tin",
              "hs-link": "Tạo link cho khách xem lại thông tin", "hs-thu-hoi-link": "Thu hồi link khách xem lại",
              "hs-khach-dung": "Khách xem lại và xác nhận thông tin đúng", "hs-khach-sua": "Khách xem lại và báo cần sửa",
              "hs-gui-xuong": "Gửi hồ sơ đã duyệt sang Xưởng Dựng Phim"}


def sach_dong(chu, toi_da):
    """Chữ nhân viên gõ (tên, ghi chú): bỏ ký tự điều khiển, gọn khoảng trắng, cắt độ dài."""
    if not isinstance(chu, str):
        return ""
    chu = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", chu).replace("\r", "")
    chu = "\n".join(re.sub(r"[ \t]+", " ", d).strip() for d in chu.split("\n")).strip()
    return chu[:toi_da]


def ghi_lich_su(chay, ds_ma, viec, nguoi="", ghi_chu="", luc=None):
    luc = luc or bay_gio()
    for ma in ds_ma:
        chay("INSERT INTO lich_su_phieu (id, phieu_id, luc, viec, nguoi, ghi_chu) VALUES (?,?,?,?,?,?)",
             (f"{time.time_ns():020d}{secrets.token_hex(4)}", ma, luc, viec, nguoi, ghi_chu))   # mã tăng dần: xếp đúng thứ tự cả khi cùng giây


def lich_su_cua(ds_ma):
    """Lịch sử của các phiếu trên một trang danh sách (mới nhất trước)."""
    if not ds_ma:
        return {}
    ra = {}
    for ma, luc, viec, nguoi, ghi_chu in sql(f"SELECT phieu_id, luc, viec, nguoi, ghi_chu FROM lich_su_phieu WHERE phieu_id IN "
                                            f"({','.join('?' * len(ds_ma))}) ORDER BY luc DESC, id DESC", list(ds_ma), "tat"):
        ra.setdefault(ma, []).append({"luc": luc, "viec": viec, "ten_viec": VIEC_PHIEU.get(viec, viec), "nguoi": nguoi, "ghi_chu": ghi_chu})
    return ra


@contextmanager
def giao_dich():
    """Một kết nối, một giao dịch cho nhiều câu lệnh (nhanh cả trên Neon)."""
    con = ket_noi()
    try:
        if not LA_POSTGRES:
            con.execute("BEGIN IMMEDIATE")
        cur = con.cursor()
        def chay(cau, tham_so=()):
            return cur.execute(cau.replace("?", "%s") if LA_POSTGRES else cau, tham_so)
        yield chay
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def doi_trang_thai_xoa(ds_ma, xoa, nguoi=""):
    """Đưa phiếu vào thùng rác (xoa=True) hoặc khôi phục. Trả số phiếu đã đổi; ghi lịch sử từng phiếu."""
    luc = bay_gio()
    with giao_dich() as chay:
        doi = []
        for i in range(0, len(ds_ma), 200):
            phan = ds_ma[i:i + 200]
            dk = "xoa_luc IS NULL" if xoa else "xoa_luc IS NOT NULL"
            doi += [d[0] for d in chay(f"SELECT id FROM phieu WHERE id IN ({','.join('?' * len(phan))}) AND {dk}", phan).fetchall()]
        for i in range(0, len(doi), 200):
            phan = doi[i:i + 200]
            chay(f"UPDATE phieu SET xoa_luc=? WHERE id IN ({','.join('?' * len(phan))})", [luc if xoa else None, *phan])
        ghi_lich_su(chay, doi, "xoa" if xoa else "khoi-phuc", nguoi, luc=luc)
    return len(doi)


_lan_don = [0.0]


def don_thung_rac():
    """Xóa hẳn phiếu nằm trong thùng rác quá NGAY_GIU_THUNG_RAC ngày (chạy tối đa 6 giờ một lần mỗi tiến trình)."""
    if time.time() - _lan_don[0] < 6 * 3600:
        return 0
    _lan_don[0] = time.time()
    moc = (datetime.now(GIO_VN) - timedelta(days=NGAY_GIU_THUNG_RAC)).strftime("%Y-%m-%d %H:%M:%S")
    ds = [d[0] for d in sql("SELECT id FROM phieu WHERE xoa_luc IS NOT NULL AND xoa_luc < ?", (moc,), "tat")]
    moc_dn = (datetime.now(GIO_VN) - timedelta(days=90)).strftime("%Y-%m-%d %H:%M:%S")
    sql("DELETE FROM dang_nhap WHERE luc < ?", (moc_dn,))       # nhật ký đăng nhập giữ 90 ngày
    return xoa_cac_phieu(ds) if ds else 0


async def nv_phieu(request):
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    try:
        trang = max(1, int(request.query_params.get("trang", "1")))
    except ValueError:
        return loi("SAI_TRANG", "Số trang chưa đúng.")
    q = request.query_params
    await run_in_threadpool(don_thung_rac)
    du_lieu = await run_in_threadpool(trang_phieu, trang, q.get("tim", "")[:100], q.get("trang_thai", ""), q.get("bo", ""), q.get("ho_so", ""))
    du_lieu["thong_ke"] = await run_in_threadpool(thong_ke)
    du_lieu["loai"] = [{"id": l["id"], "ten": l["ten"]} for l in BO_CAU_HOI["loai"]]
    return JSONResponse(du_lieu)


async def nv_danh_dau_lien_he(request):
    """Đánh dấu hoặc bỏ đánh dấu đã liên hệ. Trang nhân viên hỏi xác nhận trước (gửi xac_nhan); ghi lịch sử kèm người làm, ghi chú."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 4000) or {}
    if du_lieu.get("xac_nhan") is not True:
        return loi("CHUA_XAC_NHAN", "Cần xác nhận trước khi đổi trạng thái liên hệ.")
    da_lien_he, nguoi, ghi_chu = du_lieu.get("da_lien_he") is True, sach_dong(du_lieu.get("nguoi"), 60), sach_dong(du_lieu.get("ghi_chu"), 500)
    ma = request.path_params["ma"]
    def doi():
        with giao_dich() as chay:
            dong = chay("SELECT gui_luc, lien_he_luc FROM phieu WHERE id=? AND xoa_luc IS NULL", (ma,)).fetchone()
            if not dong or not dong[0]:
                return None
            if bool(dong[1]) == da_lien_he:        # đã đúng trạng thái (bấm hai lần, hai người cùng bấm): giữ nguyên
                return dong[1] or ""
            luc = bay_gio()
            chay("UPDATE phieu SET lien_he_luc=? WHERE id=?", (luc if da_lien_he else None, ma))
            ghi_lich_su(chay, [ma], "lien-he" if da_lien_he else "bo-lien-he", nguoi, ghi_chu, luc)
            return luc if da_lien_he else ""
    luc = await run_in_threadpool(doi)
    if luc is None:
        return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
    return JSONResponse({"lien_he_luc": luc, "lich_su": (await run_in_threadpool(lich_su_cua, [ma])).get(ma, [])})


async def nv_xoa_phieu(request):
    """Xóa một phiếu: chuyển vào thùng rác (khôi phục được trong NGAY_GIU_THUNG_RAC ngày)."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 2000) or {}
    if du_lieu.get("xac_nhan") is not True:
        return loi("CHUA_XAC_NHAN", "Cần xác nhận xóa phiếu.")
    ma = request.path_params["ma"]
    if not MA_PHIEU.fullmatch(ma) or not await run_in_threadpool(doi_trang_thai_xoa, [ma], True, sach_dong(du_lieu.get("nguoi"), 60)):
        return loi("KHONG_THAY", "Không tìm thấy phiếu này.", 404)
    return JSONResponse({"da_xoa": True})


MA_PHIEU = re.compile(r"[A-Za-z0-9_\-]{20,60}")


def xoa_cac_phieu(ds_ma):
    """Xóa vĩnh viễn nhiều phiếu cùng ảnh đính kèm trong một giao dịch, một kết nối (nhanh cả trên Neon)."""
    con = ket_noi()
    try:
        if not LA_POSTGRES:
            con.execute("BEGIN IMMEDIATE")
        cur, so = con.cursor(), 0
        for i in range(0, len(ds_ma), 200):
            phan = ds_ma[i:i + 200]
            dau = ",".join(["%s" if LA_POSTGRES else "?"] * len(phan))
            cur.execute(f"DELETE FROM anh WHERE phieu_id IN ({dau})", phan)
            cur.execute(f"DELETE FROM lich_su_phieu WHERE phieu_id IN ({dau})", phan)
            for bang in ("ho_so", "ban_chot", "quyet_dinh", "link_khach"):
                cur.execute(f"DELETE FROM {bang} WHERE phieu_id IN ({dau})", phan)
            cur.execute(f"DELETE FROM phieu WHERE id IN ({dau})", phan)
            so += cur.rowcount
        con.commit()
        return so
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def ma_trong_ds(du_lieu):
    """Danh sách mã phiếu nhân viên đã tích chọn (tối đa 1000), hoặc None nếu sai."""
    ds = du_lieu.get("ma")
    if not isinstance(ds, list) or not 1 <= len(ds) <= 1000 or not all(isinstance(m, str) and MA_PHIEU.fullmatch(m) for m in ds):
        return None
    return list(dict.fromkeys(ds))


async def ds_phieu_can_lam(request, viec):
    """Đọc yêu cầu làm nhiều phiếu: các phiếu đã tích chọn ({"ma": [...]}) hoặc toàn bộ phiếu khớp bộ lọc
    ({"loc": {...}, "so_du_kien": n}). Theo bộ lọc thì số phiếu nhân viên đang thấy phải khớp số trên máy chủ
    (vừa có phiếu mới thì không làm). Trả (danh sách mã, None) hoặc (None, phản hồi lỗi)."""
    du_lieu = await doc_json(request, 100_000)
    if du_lieu is None:
        return None, loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    if du_lieu.get("xac_nhan") is not True:
        return None, loi("CHUA_XAC_NHAN", f"Cần xác nhận trước khi {viec}.")
    loc = du_lieu.get("loc")
    if isinstance(loc, dict):
        where, tham_so = dieu_kien_loc(str(loc.get("tim") or "")[:100], loc.get("trang_thai", ""), loc.get("bo", ""), loc.get("ho_so", ""))
        ds = [d[0] for d in await run_in_threadpool(sql, "SELECT p.id FROM phieu p WHERE " + where, tham_so, "tat")]
        so_du_kien = du_lieu.get("so_du_kien")
        if not isinstance(so_du_kien, int) or isinstance(so_du_kien, bool) or so_du_kien != len(ds):
            return None, loi("DS_DA_DOI", f"Danh sách vừa thay đổi: hiện có {len(ds)} phiếu khớp bộ lọc. Anh chị xem lại danh sách rồi làm lại.", 409)
        return ds, None
    ds = ma_trong_ds(du_lieu)
    if ds is None:
        return None, loi("SAI_DS", "Danh sách phiếu chưa đúng (tối đa 1000 phiếu mỗi lần).")
    return ds, None


async def nv_xoa_nhieu(request):
    """Xóa các phiếu đã tích chọn hoặc đang lọc: chuyển vào thùng rác (khôi phục được trong NGAY_GIU_THUNG_RAC ngày)."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    ds, sai = await ds_phieu_can_lam(request, "xóa phiếu")
    if sai:
        return sai
    return JSONResponse({"da_xoa": await run_in_threadpool(doi_trang_thai_xoa, ds, True) if ds else 0})


async def nv_khoi_phuc(request):
    """Khôi phục phiếu từ thùng rác về danh sách (giữ nguyên trạng thái liên hệ trước khi xóa)."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    ds, sai = await ds_phieu_can_lam(request, "khôi phục phiếu")
    if sai:
        return sai
    return JSONResponse({"da_khoi_phuc": await run_in_threadpool(doi_trang_thai_xoa, ds, False) if ds else 0})


async def nv_xoa_vinh_vien(request):
    """Xóa hẳn phiếu cùng ảnh đính kèm và lịch sử. Chỉ xóa được phiếu đang nằm trong thùng rác."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    ds, sai = await ds_phieu_can_lam(request, "xóa vĩnh viễn")
    if sai:
        return sai
    def xoa():
        trong_rac = []
        for i in range(0, len(ds), 200):
            phan = ds[i:i + 200]
            trong_rac += [d[0] for d in sql(f"SELECT id FROM phieu WHERE id IN ({','.join('?' * len(phan))}) AND xoa_luc IS NOT NULL", phan, "tat")]
        return xoa_cac_phieu(trong_rac) if trong_rac else 0
    return JSONResponse({"da_xoa": await run_in_threadpool(xoa) if ds else 0})


async def nv_ma_phieu(request):
    """Mã và tên của mọi phiếu khớp bộ lọc (tối đa 1000): để "Chọn tất cả" chọn hết ngay lần bấm đầu, không chỉ trang đang xem."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    q = request.query_params
    where, tham_so = dieu_kien_loc(q.get("tim", "")[:100], q.get("trang_thai", ""), q.get("bo", ""), q.get("ho_so", ""))
    dong = await run_in_threadpool(sql, "SELECT p.id, p.tra_loi FROM phieu p WHERE " + where +
                                   " ORDER BY p.tao_luc DESC, p.id DESC LIMIT 1001", tham_so, "tat")
    ds = []
    for ma, tra_loi in dong[:1000]:
        t = json.loads(tra_loi or "{}")
        ds.append({"id": ma, "ten": t.get("19.ten") or ten_khach_va_viec(t)[0]})
    return JSONResponse({"ma": ds, "qua_nhieu": len(dong) > 1000})


async def nv_anh_cua_phieu(request):
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    return JSONResponse({"anh": await run_in_threadpool(danh_sach_anh, request.path_params["ma"])})


async def nv_anh(request):
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    dong = await run_in_threadpool(sql, "SELECT kieu, du_lieu FROM anh WHERE id=?", (request.path_params["anh"],), "mot")
    if not dong:
        return loi("KHONG_THAY", "Không tìm thấy ảnh.", 404)
    return Response(bytes(dong[1]), media_type=dong[0],
                    headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})


def an_toan_excel(chu):
    """Chặn ô bắt đầu bằng = + - @ bị Excel hiểu là công thức."""
    chu = str(chu or "")
    return "'" + chu if chu[:1] in ("=", "+", "-", "@", "\t", "\r") else chu


# ---------- File Excel cho nhân viên ----------
# Thiết kế theo khuôn "YÊU CẦU THỰC HIỆN VIDEO" của studio (17 mục) và phong cách web:
# logo mã vạch đầy đủ chữ, đầu bảng nền đen chữ trắng, nền phụ màu kem, viền xám nhạt, chữ Arial.
XL_DEN, XL_KEM, XL_VIEN, XL_XAM = "111111", "F4F2EE", "D6D2CB", "6B6762"
XL_CHU = "Arial"

# Khuôn 17 mục của studio. Mỗi mục lấy câu trả lời tương ứng từ phiếu web (nhãn: khóa), của mọi loại video;
# câu nào phiếu không có thì bỏ qua; mục nào web không hỏi thì để trống để nhân viên điền khi gọi cho khách.
KHUON_YEU_CAU = [
    ("Mục đích của video là gì?", None, [("Dùng để", "4.muc_dich"), ("Dùng để", "30.muc_dich"), ("Dùng để", "39.muc_dich"), ("Dùng để", "48.muc_dich"),
                                         ("Hướng làm video mạng xã hội", "37.huong"), ("Kênh hiện tại", "37.kenh"),
                                         ("Video cần cho sự kiện", "47.can"), ("Sau khi xem, người xem cần", "5.hanh_dong"),
                                         ("Sau khi xem, ứng viên cần", "36.hanh_dong"), ("Điều muốn người xem nhớ nhất", "3.diem_nho"),
                                         ("Điều muốn ứng viên thấy", "35.diem_hut"), ("Điểm mạnh muốn nhấn", "41.diem_manh"),
                                         ("Người xem: độ tuổi", "6.tuoi"), ("Người xem: giới tính", "6.gioi_tinh"), ("Người xem", "32.nguoi_xem"),
                                         ("Người xem", "40.nguoi_xem"), ("Người xem", "48.nguoi_xem"), ("Ứng viên cần tìm", "34.ung_vien"),
                                         ("Người học", "43.nguoi_hoc"), ("Số người học", "43.so_nguoi")]),
    ("Thể loại video là gì?", "Giới thiệu doanh nghiệp, sản phẩm, dịch vụ, sự kiện, đào tạo, tuyên truyền,…",
     [("Loại video", "_bo"), ("Sản phẩm", "1.san_pham"), ("Sản phẩm, dịch vụ hoặc chủ đề chính", "50.san_pham"),
      ("Thương hiệu", "1.thuong_hieu"), ("Nhóm sản phẩm", "2.nhom"), ("Link sản phẩm", "1.link"),
      ("Điểm mạnh cần thể hiện", "50.diem_manh"), ("Điểm mạnh cần thể hiện", "52.diem_manh"),
      ("Điều chứng minh chất lượng", "50.chung_minh"), ("Điều chứng minh chất lượng", "52.chung_minh"),
      ("Chi tiết chứng minh", "50.chi_tiet"), ("Chi tiết chứng minh", "52.chi_tiet"),
      ("Đơn vị", "21.ten_don_vi"), ("Website, trang mạng xã hội", "21.link"), ("Ngành", "22.nganh"), ("Loại trường", "38.loai_truong"),
      ("Nội dung cần nói", "31.noi_dung"), ("Thông điệp chính", "31.thong_diep"), ("Vị trí cần tuyển", "33.vi_tri"), ("Số người cần tuyển", "33.so_luong"),
      ("Chủ đề đào tạo", "42.chu_de"), ("Nhóm đào tạo", "42.loai"), ("Tài liệu đào tạo", "44.tai_lieu"), ("Phần cần thêm", "45.them"),
      ("Sự kiện", "46.ten_su_kien"), ("Loại sự kiện", "46.loai_su_kien"), ("Ngày diễn ra", "46.ngay"), ("Địa điểm sự kiện", "46.dia_diem"),
      ("Số khách", "46.so_khach"), ("Mô tả của khách", "48.mo_ta")]),
    ("Loại hình video là gì?", "Quay dựng, Animation, Graphic,… hoặc kết hợp giữa các thể loại",
     [("Cách làm", "27.cach_lam"), ("Đồng ý dùng AI tạo hình ảnh", "16.ai")]),
    ("Phong cách, nhịp điệu của video như thế nào?", "Nhanh, mạnh mẽ hay chậm rãi, nhẹ nhàng? Phong cách business, travel hay tình cảm,…",
     [("Kiểu video thích", "11.kieu"), ("Tốc độ đọc", "15.toc_do")]),
    ("Video mẫu mong muốn?", "Nếu có", [("Mẫu tham khảo trên web", "_mau")]),
    ("Khách hàng cung cấp cho Bpro những gì? Cần Bpro thực hiện những gì?", "Kịch bản, tư liệu, hình ảnh, video, thông tin sản phẩm,…",
     [("Đã có sẵn", "12.da_co"), ("Đã có sẵn", "29.da_co"), ("Ảnh gửi kèm phiếu", "_so_anh"), ("Tệp logo gửi kèm phiếu", "_logo")]),
    ("Cần quay bao nhiêu địa điểm? Vị trí, diện tích, số lượng người tại địa điểm quay?", "Đối với video quay dựng", [("Địa điểm quay", "28.dia_diem")]),
    ("Thời gian quay kéo dài mấy ngày? Cách di chuyển? Ngày quay dự kiến?", "Đối với video quay dựng", [("Thời gian quay", "28.so_ngay")]),
    ("Video có cần diễn viên không?", "Nêu rõ giới tính, độ tuổi, quốc tịch và các yêu cầu khác", [("Người xuất hiện", "28.nguoi")]),
    ("Video có cần cảnh quay flycam không?", None, [("Flycam", "28.flycam")]),
    ("Thời lượng video mong muốn", None, [("Mỗi video dài", "10.do_dai"), ("Mỗi video dài", "25.do_dai"), ("Số video", "9.so_video"), ("Số video", "24.so_video")]),
    ("Video có cần voice không?", "Ngôn ngữ nào, nam hay nữ, vùng miền nào", [("Ngôn ngữ", "14.ngon_ngu"), ("Giọng đọc", "15.giong"), ("Giọng vùng", "15.vung"),
                                                                              ("Nhạc nền", "51.khong_khi"), ("Nhạc tham khảo", "51.tham_khao")]),
    ("Chất lượng video như thế nào?", "Full HD, 2K, 4K,…", []),
    ("Tỷ lệ khung hình video", "16:9, 9:16, 1:1,…", [("Khung hình", "26.khung"), ("Nơi đăng", "7.noi_dang"), ("Nơi dùng", "23.dung_o"),
                                                     ("Chạy quảng cáo trả phí", "8.quang_cao")]),
    ("Thời gian cần hoàn thiện video là lúc nào?", None, [("Cần có video", "17.han")]),
    ("Dự trù kinh phí", "Nếu có", [("Dự định chi", "18.ngan_sach")]),
    ("Các yêu cầu khác", "Nếu có", [("Thông tin ghi trong video", "5.hien_dung"), ("Thông tin ghi trong video", "36.hien_dung"),
                                    ("Vị trí logo trong video", "49.logo"), ("Tên thương hiệu ghi trong video", "49.ten_hien"),
                                    ("Slogan hoặc câu chốt", "49.slogan"), ("Màu thương hiệu", "49.mau"),
                                    ("Điều cần tránh", "13.can_tranh"),
                                    ("Câu chữ cần giữ nguyên", "13.giu_nguyen"), ("Biết đến B PRODUCTIONS qua", "20.nguon")]),
]


def _xl_logo(rong):
    """Logo đầy đủ (mã vạch, B PRODUCTIONS, dòng phụ) từ web/logo-b-productions.png, thu về rộng `rong` điểm ảnh."""
    from openpyxl.drawing.image import Image as AnhXL
    with Image.open(WEB / "logo-b-productions.png") as goc:
        anh = goc.convert("RGBA")
        anh = anh.resize((rong, round(anh.height * rong / anh.width)), Image.LANCZOS)
        tep = io.BytesIO(); anh.save(tep, format="PNG"); tep.seek(0)
    hinh = AnhXL(tep); hinh.width, hinh.height = anh.width, anh.height
    return hinh


def _xl_kieu():
    vien = Side(style="thin", color=XL_VIEN)
    return {
        "khung": Border(left=vien, right=vien, top=vien, bottom=vien),
        "dau": Font(name=XL_CHU, size=11, bold=True, color="FFFFFF"),
        "nen_dau": PatternFill("solid", fgColor=XL_DEN),
        "nen_kem": PatternFill("solid", fgColor=XL_KEM),
        "chu": Font(name=XL_CHU, size=10.5, color="1A1A1A"),
        "dam": Font(name=XL_CHU, size=10.5, bold=True, color="1A1A1A"),
        "phu": Font(name=XL_CHU, size=9.5, italic=True, color=XL_XAM),
        "tieu_de": Font(name=XL_CHU, size=18, bold=True, color=XL_DEN),
        "nho": Font(name=XL_CHU, size=9.5, color=XL_XAM),
        "giua": Alignment(horizontal="center", vertical="center", wrap_text=True),
        "trai": Alignment(horizontal="left", vertical="top", wrap_text=True),
        "trai_giua": Alignment(horizontal="left", vertical="center", wrap_text=True),
    }


def _xl_cao(o_rong, toi_thieu=20, dong=15):
    """Chiều cao hàng đủ hiện hết chữ: ước số dòng mỗi ô theo độ rộng cột (ký tự), lấy ô cao nhất."""
    import math
    nhat = 1
    for chu, rong in o_rong:
        rong = max(4, (rong or 10) - 1.5)
        so = sum(max(1, math.ceil(len(d) * 1.12 / rong)) for d in str(chu or "").split("\n"))
        nhat = max(nhat, so)
    return max(toi_thieu, dong * nhat + 8)


def _xl_gia_tri(p, khoa):
    if khoa == "_bo":
        return LOAI[bo_cua(p["tra_loi"])]["ten"]
    if khoa == "_mau":
        return p["tra_loi"].get("_mau", "")
    if khoa == "_so_anh":
        return f'{p["so_anh"]} ảnh' if p["so_anh"] else ""
    if khoa == "_logo":
        return "Có, tệp logo nằm trong ảnh khách gửi" if p.get("so_logo") else ""
    return gop(p["tra_loi"], khoa)


def _xl_ten_trang(da_dung, so, ten):
    goc = re.sub(r"[\[\]:*?/\\]", " ", f"{so:02d}. {ten or 'Khách hàng'}").strip()[:31]
    ten_trang, i = goc, 2
    while ten_trang in da_dung:
        ten_trang = f"{goc[:28]} {i}"; i += 1
    da_dung.add(ten_trang)
    return ten_trang


def _xl_dau_trang(trang, k, tieu_de, dong_phu, so_cot_gop):
    """Logo bên phải, tiêu đề bên trái, vạch đen mảnh như mã vạch dưới tiêu đề."""
    trang.sheet_view.showGridLines = False
    trang.row_dimensions[1].height = 30
    trang.row_dimensions[2].height = 34
    trang.row_dimensions[3].height = 20
    trang.row_dimensions[4].height = 30
    cot_cuoi = trang.cell(row=1, column=so_cot_gop).column_letter
    trang.merge_cells(f"A2:{trang.cell(row=2, column=max(1, so_cot_gop - 1)).column_letter}2")
    trang["A2"] = tieu_de; trang["A2"].font = k["tieu_de"]; trang["A2"].alignment = k["trai_giua"]
    trang.merge_cells(f"A3:{trang.cell(row=3, column=max(1, so_cot_gop - 1)).column_letter}3")
    trang["A3"] = dong_phu; trang["A3"].font = k["nho"]; trang["A3"].alignment = k["trai_giua"]
    for c in range(1, so_cot_gop + 1):
        trang.cell(row=4, column=c).border = Border(bottom=Side(style="thick", color=XL_DEN))
    # Đặt logo sát lề phải cột cuối (độ rộng cột tính ra điểm ảnh ≈ số ký tự × 7 + 5).
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    from openpyxl.utils.units import pixels_to_EMU
    logo = _xl_logo(190)
    rong_cot = round((trang.column_dimensions[cot_cuoi].width or 13) * 7 + 5)
    lech = max(0, rong_cot - logo.width - 6)
    logo.anchor = OneCellAnchor(_from=AnchorMarker(col=so_cot_gop - 1, colOff=pixels_to_EMU(lech), row=0, rowOff=pixels_to_EMU(6)),
                                ext=XDRPositiveSize2D(pixels_to_EMU(logo.width), pixels_to_EMU(logo.height)))
    trang.add_image(logo)


def _xl_in(trang, vung_tieu_de=None):
    trang.page_setup.orientation = "portrait"; trang.page_setup.paperSize = trang.PAPERSIZE_A4
    trang.page_setup.fitToWidth = 1; trang.page_setup.fitToHeight = 0
    trang.sheet_properties.pageSetUpPr.fitToPage = True
    trang.page_margins.left = trang.page_margins.right = 0.45
    trang.page_margins.top = trang.page_margins.bottom = 0.55
    trang.print_options.horizontalCentered = True
    if vung_tieu_de:
        trang.print_title_rows = vung_tieu_de
    trang.oddFooter.center.text = "B PRODUCTIONS · Trang &P/&N"
    trang.oddFooter.center.size = 8


# Ảnh khách gửi đưa thẳng vào file Excel (ảnh thu nhỏ) để xem được cả khi gửi file cho người khác, không cần đăng nhập.
# Vercel trả về tối đa 4,5 MB mỗi lần: tổng ảnh trong một file giữ dưới 3 MB; ảnh còn lại chỉ có link mở ảnh gốc.
XL_ANH_RONG, XL_ANH_CAO, XL_ANH_TONG = 380, 300, 3_000_000


def _xl_anh_nho(du_lieu):
    """Ảnh thu nhỏ JPEG cho Excel (xoay đúng chiều theo EXIF); None nếu không đọc được ảnh."""
    try:
        with Image.open(io.BytesIO(bytes(du_lieu))) as goc:
            anh = ImageOps.exif_transpose(goc)
            if anh.mode not in ("RGB", "L"):
                nen = Image.new("RGB", anh.size, "white")
                nen.paste(anh.convert("RGBA"), mask=anh.convert("RGBA").getchannel("A"))
                anh = nen
            anh = anh.convert("RGB")
            anh.thumbnail((XL_ANH_RONG, XL_ANH_CAO), Image.LANCZOS)
            tep = io.BytesIO(); anh.save(tep, format="JPEG", quality=80, optimize=True)
            return tep.getvalue(), anh.width, anh.height
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None


def _xl_anh_khach(trang, p, k, d, goc, ngan_sach):
    """Mục "ẢNH KHÁCH GỬI" trên trang của từng khách: mỗi ảnh một hàng (tên tệp có link mở ảnh gốc, ảnh thu nhỏ bên phải)."""
    ds = sql("SELECT id, ten, du_lieu, vai_tro FROM anh WHERE phieu_id=? ORDER BY tao_luc", (p["id"],), "tat")
    if not ds:
        return d
    from openpyxl.drawing.image import Image as AnhXL
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    from openpyxl.utils.units import pixels_to_EMU
    d += 2
    trang.merge_cells(f"A{d}:C{d}")
    o = trang.cell(row=d, column=1, value=f"ẢNH KHÁCH GỬI ({len(ds)})"); o.font = Font(name=XL_CHU, size=12, bold=True, color=XL_DEN)
    trang.row_dimensions[d].height = 24
    d += 1
    trang.merge_cells(f"A{d}:C{d}")
    o = trang.cell(row=d, column=1, value="Bấm tên ảnh để mở ảnh gốc (cần đăng nhập trang nhân viên trên trình duyệt).")
    o.font = k["phu"]
    for stt, (ma_anh, ten, du_lieu, vai_tro) in enumerate(ds, start=1):
        d += 1
        o = trang.cell(row=d, column=1, value=stt); o.font = k["chu"]; o.alignment = k["giua"]
        o = trang.cell(row=d, column=2, value=an_toan_excel(("Logo: " if vai_tro == "logo" else "") + (ten or f"Ảnh {stt}")))
        o.hyperlink = f"{goc}/api/nhan-vien/anh/{ma_anh}"
        o.font = Font(name=XL_CHU, size=10.5, color=XL_DEN, underline="single"); o.alignment = k["trai_giua"]
        for c in (1, 2, 3):
            trang.cell(row=d, column=c).border = k["khung"]
        nho = _xl_anh_nho(du_lieu) if ngan_sach["con"] > 0 else None
        if nho and len(nho[0]) <= ngan_sach["con"]:
            ngan_sach["con"] -= len(nho[0])
            hinh = AnhXL(io.BytesIO(nho[0])); hinh.width, hinh.height = nho[1], nho[2]
            hinh.anchor = OneCellAnchor(_from=AnchorMarker(col=2, colOff=pixels_to_EMU(6), row=d - 1, rowOff=pixels_to_EMU(6)),
                                        ext=XDRPositiveSize2D(pixels_to_EMU(nho[1]), pixels_to_EMU(nho[2])))
            trang.add_image(hinh)
            trang.row_dimensions[d].height = round((nho[2] + 12) * 0.75, 1)
        else:
            o = trang.cell(row=d, column=3, value="Ảnh chưa đưa vào file (file đã nhiều ảnh hoặc ảnh không đọc được): bấm tên ảnh để mở.")
            o.font = k["nho"]; o.alignment = k["trai_giua"]
            trang.row_dimensions[d].height = 30
    return d


def _xl_trang_phieu(trang, p, k, goc="", ngan_sach=None):
    tl = p["tra_loi"]
    trang.column_dimensions["A"].width = 6
    trang.column_dimensions["B"].width = 46
    trang.column_dimensions["C"].width = 58
    _xl_dau_trang(trang, k, "YÊU CẦU THỰC HIỆN VIDEO",
                  f'Phiếu từ web · gửi lúc {p["gui_luc"]} · mã {p["id"][:8]}', 3)
    # Khối thông tin khách
    thong_tin = [("Khách hàng", tl.get("19.ten", "")), ("Liên hệ", " · ".join(x for x in (gop(tl, "19.kenh"), tl.get("19.dia_chi", "")) if x)),
                 ("Loại yêu cầu", "Tư vấn nhanh" if tl.get("_loai") == "tu-van-nhanh" else "Phiếu chi tiết"),
                 ("Loại video", LOAI[bo_cua(tl)]["ten"]),
                 ("Nguồn", p["nguon"] or "trực tiếp"), ("Đã liên hệ", p["lien_he_luc"] or "Chưa liên hệ")]
    d = 6
    for nhan, gia_tri in thong_tin:
        trang.merge_cells(f"A{d}:B{d}")
        o = trang.cell(row=d, column=1, value=nhan); o.font = k["dam"]; o.fill = k["nen_kem"]; o.alignment = k["trai_giua"]
        v = trang.cell(row=d, column=3, value=an_toan_excel(gia_tri)); v.font = k["chu"]; v.alignment = k["trai_giua"]
        for c in (1, 2, 3):
            trang.cell(row=d, column=c).border = k["khung"]
        trang.row_dimensions[d].height = _xl_cao([(gia_tri, 58)])
        d += 1
    d += 1
    # Bảng 17 mục theo khuôn của studio
    for c, chu in enumerate(("STT", "Nội dung", "Thông tin từ khách hàng"), start=1):
        o = trang.cell(row=d, column=c, value=chu); o.font = k["dau"]; o.fill = k["nen_dau"]; o.alignment = k["giua"]; o.border = k["khung"]
    trang.row_dimensions[d].height = 26
    dong_dau_bang = d
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    dam_rt = InlineFont(rFont=XL_CHU, sz=10.5, b=True, color="1A1A1A")
    phu_rt = InlineFont(rFont=XL_CHU, sz=9.5, i=True, color=XL_XAM)
    for so, (cau, goi_y, nguon) in enumerate(KHUON_YEU_CAU, start=1):
        d += 1
        o = trang.cell(row=d, column=1, value=so); o.font = k["chu"]; o.alignment = k["giua"]
        noi_dung = CellRichText([TextBlock(dam_rt, cau)] + ([TextBlock(phu_rt, f"\n({goi_y})")] if goi_y else []))
        o = trang.cell(row=d, column=2, value=noi_dung); o.alignment = k["trai_giua"]
        dong = [f"{nhan}: {gia}" for nhan, khoa in nguon if (gia := _xl_gia_tri(p, khoa))]
        o = trang.cell(row=d, column=3, value=an_toan_excel("\n".join(dong))); o.font = k["chu"]; o.alignment = k["trai_giua"]
        if (so % 2) == 0:
            for c in (1, 2, 3):
                trang.cell(row=d, column=c).fill = k["nen_kem"]
        for c in (1, 2, 3):
            trang.cell(row=d, column=c).border = k["khung"]
        trang.row_dimensions[d].height = _xl_cao([("\n".join(dong), 58), (cau + (f"\n({goi_y})" if goi_y else ""), 46)], 42)
    if p.get("so_anh"):
        d = _xl_anh_khach(trang, p, k, d, goc, ngan_sach if ngan_sach is not None else {"con": XL_ANH_TONG})
    # Toàn bộ câu trả lời gốc từ web, để không thiếu thông tin nào
    d += 2
    trang.merge_cells(f"A{d}:C{d}")
    o = trang.cell(row=d, column=1, value="CHI TIẾT PHIẾU TRÊN WEB"); o.font = Font(name=XL_CHU, size=12, bold=True, color=XL_DEN)
    trang.row_dimensions[d].height = 24
    d += 1
    for c, chu in enumerate(("Câu", "Câu hỏi trên web", "Câu trả lời của khách"), start=1):
        o = trang.cell(row=d, column=c, value=chu); o.font = k["dau"]; o.fill = k["nen_dau"]; o.alignment = k["giua"]; o.border = k["khung"]
    trang.row_dimensions[d].height = 22
    for hien, cau in cau_hien(tl) + [("—", c) for c in cau_ngoai_bo(tl)]:
        for tr in cau["truong"]:
            gia = gop(tl, f'{cau["so"]}.{tr["id"]}')
            if hien == "—" and not gia:
                continue
            d += 1
            nhan = cau["cau"] + (f' — {tr["nhan"]}' if tr.get("nhan") else "")
            o = trang.cell(row=d, column=1, value=hien); o.font = k["nho"]; o.alignment = k["giua"]
            o = trang.cell(row=d, column=2, value=nhan); o.font = k["nho"]; o.alignment = k["trai_giua"]
            o = trang.cell(row=d, column=3, value=an_toan_excel(gia) if gia else "—"); o.font = k["chu"] if gia else k["nho"]; o.alignment = k["trai_giua"]
            for c in (1, 2, 3):
                trang.cell(row=d, column=c).border = k["khung"]
            trang.row_dimensions[d].height = _xl_cao([(nhan, 46), (gia, 58)], 20, 14)
    _xl_in(trang, f"{dong_dau_bang}:{dong_dau_bang}")


def tao_excel(danh_sach, goc=""):
    """goc: địa chỉ trang (https://…) để gắn link mở ảnh gốc."""
    k = _xl_kieu()
    ngan_sach = {"con": XL_ANH_TONG}
    so = Workbook()
    da_gui = [p for p in danh_sach if p["gui_luc"]]
    da_gui.sort(key=lambda p: p["gui_luc"], reverse=True)

    # 1) Tổng hợp
    tong = so.active
    tong.title = "Tổng hợp"
    cot_tong = [("STT", 6), ("Khách hàng", 22), ("Liên hệ", 24), ("Loại video", 18), ("Sản phẩm hoặc đơn vị", 24), ("Loại yêu cầu", 15),
                ("Cần có video", 18), ("Kinh phí", 18), ("Gửi lúc", 21), ("Trạng thái", 16)]
    for i, (_, rong) in enumerate(cot_tong, start=1):
        tong.column_dimensions[tong.cell(row=1, column=i).column_letter].width = rong
    cho = sum(1 for p in da_gui if not p["lien_he_luc"])
    _xl_dau_trang(tong, k, "DANH SÁCH YÊU CẦU VIDEO",
                  f"Xuất lúc {bay_gio()} · {len(da_gui)} phiếu đã gửi · {cho} phiếu chờ liên hệ", len(cot_tong))
    d = 6
    for c, (chu, _) in enumerate(cot_tong, start=1):
        o = tong.cell(row=d, column=c, value=chu); o.font = k["dau"]; o.fill = k["nen_dau"]; o.alignment = k["giua"]; o.border = k["khung"]
    tong.row_dimensions[d].height = 26
    da_dung = {"Tổng hợp", "Phiếu đã gửi", "Phiếu đang dở"}
    trang_khach = []
    for i, p in enumerate(da_gui, start=1):
        tl = p["tra_loi"]
        ten_trang = _xl_ten_trang(da_dung, i, tl.get("19.ten", ""))
        trang_khach.append((ten_trang, p))
        d += 1
        hang = [i, tl.get("19.ten", "") or "(chưa có tên)", " · ".join(x for x in (gop(tl, "19.kenh"), tl.get("19.dia_chi", "")) if x),
                LOAI[bo_cua(tl)]["ten"], ten_khach_va_viec(tl)[0], "Tư vấn nhanh" if tl.get("_loai") == "tu-van-nhanh" else "Phiếu chi tiết",
                gop(tl, "17.han"), gop(tl, "18.ngan_sach"), p["gui_luc"], "Đã liên hệ" if p["lien_he_luc"] else "Chờ liên hệ"]
        for c, gia in enumerate(hang, start=1):
            o = tong.cell(row=d, column=c, value=an_toan_excel(gia) if isinstance(gia, str) else gia)
            o.font = k["chu"]; o.alignment = k["giua"] if c in (1, 6, 9, 10) else k["trai_giua"]; o.border = k["khung"]
            if i % 2 == 0:
                o.fill = k["nen_kem"]
        o = tong.cell(row=d, column=2)
        o.hyperlink = f"#'{ten_trang}'!A1"; o.font = Font(name=XL_CHU, size=10.5, bold=True, color=XL_DEN, underline="single")
        if not p["lien_he_luc"]:
            tong.cell(row=d, column=len(cot_tong)).font = Font(name=XL_CHU, size=10.5, bold=True, color="B42318")
        tong.row_dimensions[d].height = _xl_cao(list(zip([str(x) for x in hang], [r for _, r in cot_tong])), 22)
    if not da_gui:
        d += 1
        tong.merge_cells(f"A{d}:{tong.cell(row=d, column=len(cot_tong)).column_letter}{d}")
        o = tong.cell(row=d, column=1, value="Chưa có phiếu nào được gửi."); o.font = k["phu"]; o.alignment = k["giua"]
    tong.cell(row=d + 2, column=1, value="Bấm tên khách hàng để mở trang yêu cầu của khách đó.").font = k["phu"]
    tong.freeze_panes = "A7"
    _xl_in(tong, "6:6")
    tong.page_setup.orientation = "landscape"

    # 2) Mỗi khách một trang theo khuôn 17 mục
    for ten_trang, p in trang_khach:
        _xl_trang_phieu(so.create_sheet(ten_trang), p, k, goc, ngan_sach)

    # 3) Dữ liệu thô để lọc và tìm
    trang = so.create_sheet("Phiếu đã gửi")
    co_bo = {bo_cua(p["tra_loi"]) for p in danh_sach if p["gui_luc"]}
    cot = {}   # tên cột -> các khóa (câu cùng chữ ở nhiều loại video dùng chung cột)
    for l in BO_CAU_HOI["loai"]:
        if l["id"] not in co_bo:
            continue
        for c in CAU_CUA_BO[l["id"]]:
            for tr in c["truong"]:
                nhan = tr.get("nhan") or c["cau"]
                khoa = f'{c["so"]}.{tr["id"]}'
                if khoa not in cot.setdefault(nhan, []):
                    cot[nhan].append(khoa)
    da_co_cot = {k for ds in cot.values() for k in ds}
    for p in danh_sach:
        if p["gui_luc"]:
            for c in cau_ngoai_bo(p["tra_loi"]):
                for tr in c["truong"]:
                    khoa = f'{c["so"]}.{tr["id"]}'
                    if khoa not in da_co_cot and gop(p["tra_loi"], khoa):
                        cot.setdefault(tr.get("nhan") or c["cau"], []).append(khoa); da_co_cot.add(khoa)
    trang.append(["Gửi lúc", "Đã liên hệ lúc", "Nguồn", "Số ảnh", "Loại video"] + list(cot) + ["Loại yêu cầu", "Mẫu tham khảo"])
    for p in danh_sach:
        if not p["gui_luc"]:
            continue
        tl = p["tra_loi"]
        trang.append([p["gui_luc"], p["lien_he_luc"] or "Chưa liên hệ", p["nguon"] or "trực tiếp", p["so_anh"], LOAI[bo_cua(tl)]["ten"]] +
                     [an_toan_excel(next((g for g in (gop(tl, kh) for kh in ds) if g), "")) for ds in cot.values()] +
                     ["Tư vấn nhanh" if tl.get("_loai") == "tu-van-nhanh" else "Phiếu chi tiết", an_toan_excel(tl.get("_mau", ""))])
    dang_do = so.create_sheet("Phiếu đang dở")
    dang_do.append(["Mở lúc", "Sửa lúc", "Nguồn", "Loại video", "Dừng ở nhóm", "Sản phẩm hoặc đơn vị", "Tên", "Liên hệ"])
    ten_nhom = {n["id"]: n["ten"] for n in BO_CAU_HOI["nhom"]}
    for p in danh_sach:
        if p["gui_luc"] or not p["tra_loi"]:
            continue
        dang_do.append([p["tao_luc"], p["sua_luc"], p["nguon"] or "trực tiếp", LOAI[bo_cua(p["tra_loi"])]["ten"],
                        ten_nhom.get(p["nhom_dang_dung"], ""),
                        an_toan_excel(ten_khach_va_viec(p["tra_loi"])[0]), an_toan_excel(p["tra_loi"].get("19.ten", "")),
                        an_toan_excel(gop(p["tra_loi"], "19.dia_chi"))])
    for t, rong_dau in ((trang, 5), (dang_do, 0)):
        t.sheet_view.showGridLines = True
        for o in t[1]:
            o.font = k["dau"]; o.fill = k["nen_dau"]; o.alignment = Alignment(wrap_text=True, vertical="center"); o.border = k["khung"]
        for hang in t.iter_rows(min_row=2):
            for o in hang:
                o.font = k["chu"]; o.alignment = Alignment(wrap_text=True, vertical="top"); o.border = k["khung"]
        for i in range(1, t.max_column + 1):
            t.column_dimensions[t.cell(row=1, column=i).column_letter].width = 18 if i <= max(rong_dau, 1) or rong_dau == 0 else 30
        t.row_dimensions[1].height = 48
        rong_cot = [t.column_dimensions[t.cell(row=1, column=i).column_letter].width for i in range(1, t.max_column + 1)]
        for r in range(2, t.max_row + 1):
            t.row_dimensions[r].height = _xl_cao([(t.cell(row=r, column=i + 1).value, w) for i, w in enumerate(rong_cot)], 20)
        if t.max_row > 1:
            t.auto_filter.ref = t.dimensions
    trang.freeze_panes = "F2"
    dang_do.freeze_panes = "A2"
    tep = io.BytesIO()
    so.save(tep)
    return tep.getvalue()


async def nv_excel(request):
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    if request.method == "POST":
        du_lieu = await doc_json(request, 100_000)
        if du_lieu is None:
            return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
        if isinstance(du_lieu.get("loc"), dict):
            loc = du_lieu["loc"]
            where, tham_so = dieu_kien_loc(str(loc.get("tim") or "")[:100], loc.get("trang_thai", ""), loc.get("bo", ""), loc.get("ho_so", ""))
        else:
            ds = ma_trong_ds(du_lieu)
            if ds is None:
                return loi("SAI_DS", "Danh sách phiếu cần xuất chưa đúng (tối đa 1000 phiếu mỗi lần).")
            where, tham_so = f'p.id IN ({",".join("?" * len(ds))})', ds
        danh_sach = await run_in_threadpool(tat_ca_phieu, where, tham_so)
        if not danh_sach:
            return loi("TRONG", "Không còn phiếu nào trong danh sách đã chọn.", 404)
    else:
        danh_sach = await run_in_threadpool(tat_ca_phieu)
    du_lieu = await run_in_threadpool(tao_excel, danh_sach, dia_chi_trang(request))
    ten = f'phieu-khach-{bay_gio()[:10]}.xlsx'
    return Response(du_lieu, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{ten}"'})


# ---------- Hồ sơ thông tin và cổng duyệt 01 ----------
# Chặng A của quy trình 2 chặng, 8 giai đoạn: phiếu khách gửi -> nhân viên xác nhận từng câu -> gửi duyệt (chốt một bản
# không đổi kèm mã băm) -> người phụ trách duyệt, yêu cầu sửa hoặc từ chối -> tải thư mục giai đoạn 01 (ZIP) cho giai đoạn 02.
# Phần tính toán nằm ở ho_so.py; ở đây đọc ghi cơ sở dữ liệu và các địa chỉ /api/nhan-vien/ho-so/…
# Trang nhân viên dùng mật khẩu chung nên tên người xác nhận, người duyệt là tên nhân viên tự ghi. Đặt APPROVER_PASSWORD
# thì chỉ người biết mã duyệt mới quyết định được ở cổng duyệt.
MA_DUYET = os.environ.get("APPROVER_PASSWORD", "")
# Vercel trả tối đa 4,5 MB mỗi lần: ảnh gốc nặng hơn mức này thì gói ZIP chỉ ghi danh sách ảnh kèm mã băm.
GOI_ANH_TOI_DA = (3 if os.environ.get("VERCEL") else 40) * 1024 * 1024
# Gửi sang Xưởng Dựng Phim: hồ sơ đã duyệt được gửi đúng gói ZIP giai đoạn 01 tới XUONG_URL/workshop/intake, kèm khóa XUONG_TOKEN
# (cùng giá trị XDP_INTAKE_TOKEN bên Xưởng). Để trống một trong hai thì nút "Gửi sang Xưởng" không hiện.
XUONG_URL = os.environ.get("XUONG_URL", "").strip().rstrip("/")
XUONG_TOKEN = os.environ.get("XUONG_TOKEN", "").strip()
CO_XUONG = bool(XUONG_URL.startswith(("https://", "http://")) and XUONG_TOKEN)
# Các ý chính của yêu cầu, gom từ câu trả lời của mọi loại video (nhãn -> các khóa câu trả lời).
KHOA_TOM_LUOC = {
    "muc_dich": ["4.muc_dich", "30.muc_dich", "39.muc_dich", "48.muc_dich", "37.huong", "47.can"],
    "hanh_dong": ["5.hanh_dong", "36.hanh_dong"],
    "nguoi_xem": ["6.tuoi", "6.gioi_tinh", "32.nguoi_xem", "40.nguoi_xem", "48.nguoi_xem", "34.ung_vien", "43.nguoi_hoc"],
    "so_video": ["9.so_video", "24.so_video"], "do_dai": ["10.do_dai", "25.do_dai"], "khung": ["26.khung"],
    "noi_dang": ["7.noi_dang", "23.dung_o"], "quang_cao": ["8.quang_cao"], "cach_lam": ["27.cach_lam"],
    "ngon_ngu": ["14.ngon_ngu"], "giong": ["15.giong", "15.vung", "15.toc_do"], "ai": ["16.ai"],
    "da_co": ["12.da_co", "29.da_co"], "can_tranh": ["13.can_tranh"], "giu_nguyen": ["13.giu_nguyen"],
    "hien_dung": ["5.hien_dung", "36.hien_dung"], "han": ["17.han"], "ngan_sach": ["18.ngan_sach"],
    # Thương hiệu, chất lượng sản phẩm, nhạc (03/12/2026): Xưởng đọc các ý này để lập prompt và ghép logo.
    "san_pham": ["1.san_pham", "50.san_pham"], "thuong_hieu": ["49.ten_hien", "1.thuong_hieu"], "don_vi": ["21.ten_don_vi"],
    "diem_manh": ["50.diem_manh", "52.diem_manh"], "diem_nhan": ["3.diem_nho", "35.diem_hut", "41.diem_manh"],
    "chung_minh": ["50.chung_minh", "52.chung_minh"], "chung_minh_chi_tiet": ["50.chi_tiet", "52.chi_tiet"],
    "logo": ["49.logo"], "slogan": ["49.slogan"], "mau_thuong_hieu": ["49.mau"],
    "nhac": ["51.khong_khi"], "nhac_tham_khao": ["51.tham_khao"],
    # Nội dung riêng của từng loại video và kiểu video khách thích: Xưởng lập danh sách "nội dung phải có trong phim" từ các ý này.
    "kieu_video": ["11.kieu"], "nganh": ["22.nganh", "2.nhom", "38.loai_truong"],
    "noi_dung": ["31.noi_dung"], "thong_diep": ["31.thong_diep"], "vi_tri": ["33.vi_tri", "33.so_luong"],
    "chu_de": ["42.chu_de", "42.loai"], "phan_them": ["45.them"],
    "su_kien": ["46.ten_su_kien", "46.loai_su_kien", "46.ngay", "46.dia_diem"], "mo_ta": ["48.mo_ta"],
}


def cau_ho_so(tra_loi):
    """Mọi câu của phiếu (đúng loại video), cả câu khách bỏ trống: số câu, câu hỏi, câu trả lời dạng chữ,
    có ô bắt buộc không, và ô bắt buộc nào còn trống (thieu)."""
    ten_nhom = {n["id"]: n["ten"] for n in BO_CAU_HOI["nhom"]}
    ra = []
    for hien, cau in cau_hien(tra_loi) + [(None, c) for c in cau_ngoai_bo(tra_loi)]:
        phan, bat_buoc, thieu = [], False, False
        for tr in cau["truong"]:
            chu = gop(tra_loi, f'{cau["so"]}.{tr["id"]}')
            if chu:
                phan.append(f'{tr["nhan"]}: {chu}' if tr.get("nhan") and len(cau["truong"]) > 1 else chu)
            bo_qua = tr.get("bo_qua_neu")
            ap_dung = (hien is not None and can_hoi(tra_loi, tr.get("chi_khi"))
                       and not (bo_qua and tra_loi.get(f'{cau["so"]}.{bo_qua["truong"]}') == bo_qua["la"]))
            if tr.get("bat_buoc") and ap_dung:
                bat_buoc = True
                thieu = thieu or not chu
        ra.append({"so": cau["so"], "hien": hien, "nhom": ten_nhom.get(cau["nhom"], ""), "cau": cau["cau"],
                   "bat_buoc": bat_buoc, "tra_loi": "; ".join(phan), "thieu": thieu})
    return ra


def _hs_khuon(tra_loi, so_anh, so_logo=0):
    """Câu trả lời xếp theo khuôn 17 mục của studio (cùng khuôn với file Excel)."""
    p = {"tra_loi": tra_loi, "so_anh": so_anh, "so_logo": so_logo}
    ra = []
    for muc, goi_y, nguon in KHUON_YEU_CAU:
        dong = []
        for nhan, khoa in nguon:
            gia_tri = _xl_gia_tri(p, khoa)
            if khoa == "_mau" and gia_tri:
                m = next((m for m in MAU if m["ma"] == gia_tri), None)
                gia_tri = f'{m["ma"]} · {m["ten"]}' if m else gia_tri
            if gia_tri:
                dong.append([nhan, gia_tri])
        ra.append({"muc": muc, "goi_y": goi_y or "", "dong": dong})
    return ra


@contextmanager
def khoa_ho_so(ma):
    """Một giao dịch trên một phiếu đã gửi, chưa xóa: khóa phiếu để hai nhân viên không ghi chồng lên nhau.
    Trả (chay, dòng phiếu hoặc None)."""
    with giao_dich() as chay:
        dong = None
        if MA_PHIEU.fullmatch(ma or ""):
            dong = chay("SELECT id, tao_luc, gui_luc, nguon, tra_loi, dong_y_luu_luc, dong_y_gui_luc FROM phieu "
                        "WHERE id=? AND xoa_luc IS NULL AND gui_luc IS NOT NULL" + (" FOR UPDATE" if LA_POSTGRES else ""), (ma,)).fetchone()
        yield chay, dong


def _hs_nap(chay, dong):
    """Đọc hồ sơ của một phiếu trong giao dịch đang mở và tính trạng thái lúc này."""
    ma, tra_loi = dong[0], json.loads(dong[4] or "{}")
    anh = [{"id": a[0], "ten": a[1], "kich_thuoc": a[2], "kieu": a[3]}
           for a in chay("SELECT id, ten, kich_thuoc, kieu FROM anh WHERE phieu_id=? ORDER BY tao_luc, id", (ma,)).fetchall()]
    h = chay("SELECT phien_ban, trang_thai, xac_nhan FROM ho_so WHERE phieu_id=?", (ma,)).fetchone()
    xac_nhan = json.loads(h[2] or "{}") if h else {}
    chot = [{"id": c[0], "phien_ban": c[1], "bam": c[2], "bam_du_lieu": c[3], "tao_luc": c[4], "nguoi": c[5], "ghi_chu": c[6]}
            for c in chay("SELECT id, phien_ban, bam, bam_du_lieu, tao_luc, nguoi, ghi_chu FROM ban_chot WHERE phieu_id=? ORDER BY id DESC", (ma,)).fetchall()]
    qd = {}
    for q in chay("SELECT ban_chot_id, quyet_dinh, nguoi, ghi_chu, luc FROM quyet_dinh WHERE phieu_id=? ORDER BY id", (ma,)).fetchall():
        if q[1] in ho_so.QUYET_DINH:
            qd.setdefault(q[0], []).append({"quyet_dinh": q[1], "nguoi": q[2], "ghi_chu": q[3], "luc": q[4]})
    bam_hien = ho_so.bam_du_lieu(tra_loi, anh, xac_nhan)
    tt = ho_so.trang_thai(chot[0] if chot else None, bam_hien, (qd.get(chot[0]["id"]) or [None])[-1] if chot else None)
    # Link khách xem lại: link mới nhất còn dùng được, và lần khách trả lời gần nhất (khop: cho đúng nội dung hiện tại).
    link, khach, luc = None, None, bay_gio()
    for l in chay("SELECT ma, tao_luc, het_han, thu_hoi_luc, nguoi, phien_ban, bam_du_lieu, tra_loi_luc, ket_qua, gop_y FROM link_khach "
                  "WHERE phieu_id=? ORDER BY id DESC LIMIT 20", (ma,)).fetchall():
        if link is None and not l[3] and l[2] >= luc:
            link = {"duong_dan": f"/xac-nhan/{l[0]}", "tao_luc": l[1], "het_han": l[2], "nguoi": l[4], "da_tra_loi": bool(l[7])}
        if l[7] and (khach is None or l[7] > khach["luc"]):
            khach = {"luc": l[7], "ket_qua": l[8], "gop_y": l[9] or "", "phien_ban": l[5], "khop": l[6] == bam_hien}
    if h and h[1] != tt:     # nội dung đã đổi sau bản chốt (ví dụ khách bổ sung): ghi lại trạng thái để bộ lọc danh sách đúng
        chay("UPDATE ho_so SET trang_thai=? WHERE phieu_id=?", (tt, ma))
    # Lần gửi sang Xưởng gần nhất: lịch sử ghi "<mã dự án Xưởng> · phiên bản <n>".
    x = chay("SELECT luc, nguoi, ghi_chu FROM lich_su_phieu WHERE phieu_id=? AND viec='hs-gui-xuong' ORDER BY luc DESC, id DESC LIMIT 1", (ma,)).fetchone()
    gui_xuong = None
    if x:
        du_an, _, sau = (x[2] or "").partition(" · phiên bản ")
        gui_xuong = {"luc": x[0], "nguoi": x[1], "du_an": du_an, "phien_ban": int(sau) if sau.isdigit() else None,
                     "duong_dan": f"{XUONG_URL}/workshop/p/{du_an}" if XUONG_URL and re.fullmatch(r"[a-z0-9-]{1,64}", du_an) else ""}
    return {"ma": ma, "dong": dong, "tra_loi": tra_loi, "anh": anh, "da_lap": bool(h), "phien_ban": int(h[0]) if h else 0, "gui_xuong": gui_xuong,
            "xac_nhan": xac_nhan, "cau": ho_so.ghep(cau_ho_so(tra_loi), xac_nhan), "chot": chot, "qd": qd, "bam_hien": bam_hien, "tt": tt,
            "link": link, "khach": khach, "khach_hien": {k: khach[k] for k in ("luc", "ket_qua", "gop_y")} if khach and khach["khop"] else None}


def _hs_ghi(chay, ma, phien_ban, tt, xac_nhan):
    chay("INSERT INTO ho_so (phieu_id, phien_ban, trang_thai, xac_nhan, sua_luc) VALUES (?,?,?,?,?) "
         "ON CONFLICT (phieu_id) DO UPDATE SET phien_ban=excluded.phien_ban, trang_thai=excluded.trang_thai, "
         "xac_nhan=excluded.xac_nhan, sua_luc=excluded.sua_luc",
         (ma, phien_ban, tt, json.dumps(xac_nhan, ensure_ascii=False, sort_keys=True), bay_gio()))


def _hs_xem(hs):
    """Hồ sơ gửi cho trang nhân viên."""
    viec = ho_so.danh_gia(hs["cau"], hs["khach_hien"])
    return {"ma_ho_so": ho_so.ma_ho_so(hs["ma"]), "phien_ban": hs["phien_ban"], "da_lap": hs["da_lap"], "link_khach": hs["link"], "khach": hs["khach"],
            "trang_thai": hs["tt"], "ten_trang_thai": ho_so.TEN_TRANG_THAI[hs["tt"]],
            "loai_yeu_cau": hs["tra_loi"].get("_loai", "chi-tiet"), "cau": hs["cau"], "viec_con": viec, "du_dieu_kien": not viec,
            "dem": ho_so.dem(hs["cau"]), "can_ma_duyet": bool(MA_DUYET),
            "xuong": {"bat": CO_XUONG, "lan_gui": hs["gui_xuong"]},
            "ban_chot": [{"id": c["id"], "phien_ban": c["phien_ban"], "bam": c["bam"], "tao_luc": c["tao_luc"], "nguoi": c["nguoi"],
                          "ghi_chu": c["ghi_chu"], "hien_hanh": i == 0 and c["bam_du_lieu"] == hs["bam_hien"],
                          "quyet_dinh": [{**q, "ten": ho_so.QUYET_DINH[q["quyet_dinh"]][2]} for q in hs["qd"].get(c["id"], [])]}
                         for i, c in enumerate(hs["chot"])]}


def _hs_noi_dung(chay, hs):
    """Nội dung bản chốt từ dữ liệu hiện tại, và ảnh khách gửi {tên tệp trong gói: dữ liệu}."""
    dong, tra_loi = hs["dong"], hs["tra_loi"]
    anh, tep_anh = [], {}
    for i, (ten, kieu, kich_thuoc, du_lieu, vai_tro) in enumerate(chay("SELECT ten, kieu, kich_thuoc, du_lieu, vai_tro FROM anh WHERE phieu_id=? ORDER BY tao_luc, id",
                                                                       (hs["ma"],)).fetchall(), start=1):
        du_lieu = bytes(du_lieu)
        tep = ho_so.ten_tep_an_toan(i, ten, kieu, vai_tro or "")
        muc = {"tep": tep, "ten": ten, "kich_thuoc": kich_thuoc, "sha256": hashlib.sha256(du_lieu).hexdigest()}
        if vai_tro:      # chỉ ghi khi có vai trò: bản chốt của hồ sơ không có logo giữ đúng cấu trúc cũ
            muc["vai_tro"] = vai_tro
        anh.append(muc)
        tep_anh[tep] = du_lieu
    chinh, phu = ten_khach_va_viec(tra_loi)
    m = next((m for m in MAU if m["ma"] == tra_loi.get("_mau")), None)
    phieu = {"tao_luc": dong[1], "gui_luc": dong[2], "nguon": dong[3] or "", "loai_yeu_cau": tra_loi.get("_loai", "chi-tiet"),
             "bo": bo_cua(tra_loi), "ten_bo": LOAI[bo_cua(tra_loi)]["ten"], "mau": f'{m["ma"]} · {m["ten"]}' if m else tra_loi.get("_mau", ""),
             "dong_y_luu_luc": dong[5] or "", "dong_y_gui_luc": dong[6] or ""}
    khach = {"ten_du_an": chinh or phu, "ten_phu": phu if chinh else "", "ten": tra_loi.get("19.ten", ""),
             "kenh": gop(tra_loi, "19.kenh"), "lien_he": tra_loi.get("19.dia_chi", "")}
    tom_luoc = {ten: "; ".join(dict.fromkeys(g for g in (gop(tra_loi, k) for k in khoa) if g)) for ten, khoa in KHOA_TOM_LUOC.items()}
    nd = ho_so.noi_dung_chot(hs["ma"], hs["phien_ban"], BO_CAU_HOI["phien_ban"], phieu, khach, hs["cau"],
                             _hs_khuon(tra_loi, len(anh), sum(1 for a in anh if a.get("vai_tro") == "logo")), tom_luoc, anh, tra_loi, hs["khach_hien"])
    return nd, tep_anh


def _hs_ten_nguoi(du_lieu):
    return sach_dong(du_lieu.get("nguoi"), 60).replace("\n", " ")


async def nv_ho_so(request):
    """Hồ sơ thông tin của một phiếu đã gửi: từng câu kèm tình trạng xác nhận, việc còn phải làm, các bản đã chốt."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    def lam():
        with khoa_ho_so(request.path_params["ma"]) as (chay, dong):
            return _hs_xem(_hs_nap(chay, dong)) if dong else None
    du = await run_in_threadpool(lam)
    return JSONResponse(du) if du else loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)


async def nv_ho_so_xac_nhan(request):
    """Nhân viên xác nhận câu trả lời (xac-nhan), đánh dấu cần hỏi lại khách (can-hoi) hoặc bỏ đánh dấu (bo).
    {"tat_ca": true}: xác nhận mọi câu đã có câu trả lời và chưa đánh dấu. Mỗi lần đổi là một phiên bản mới;
    hồ sơ đang chờ duyệt hoặc đã duyệt trở lại Đang soạn (bản đã chốt giữ nguyên, thành bản cũ)."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 20_000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    tt, nguoi, ghi_chu = du_lieu.get("tt"), _hs_ten_nguoi(du_lieu), sach_dong(du_lieu.get("ghi_chu"), 500)
    ds_so, tat_ca = du_lieu.get("cau"), du_lieu.get("tat_ca") is True
    if tt not in ("xac-nhan", "can-hoi", "bo"):
        return loi("SAI_VIEC", "Việc cần làm chưa đúng.")
    if tat_ca and tt != "xac-nhan":
        return loi("SAI_VIEC", "Chỉ xác nhận được nhiều câu cùng lúc.")
    if not tat_ca and (not isinstance(ds_so, list) or not 1 <= len(ds_so) <= 200
                       or not all(isinstance(so, int) and not isinstance(so, bool) for so in ds_so)):
        return loi("SAI_CAU", "Danh sách câu chưa đúng.")
    if tt != "bo" and not nguoi:
        return loi("THIEU_TEN", "Anh chị ghi tên mình để hồ sơ biết ai xác nhận.", 422)
    if tt == "can-hoi" and not ghi_chu:
        return loi("THIEU_GHI_CHU", "Anh chị ghi điều cần hỏi lại khách.", 422)

    def lam():
        with khoa_ho_so(request.path_params["ma"]) as (chay, dong):
            if not dong:
                return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
            hs = _hs_nap(chay, dong)
            if du_lieu.get("phien_ban") != hs["phien_ban"]:
                return loi("DA_DOI", "Hồ sơ vừa được sửa ở máy khác. Anh chị xem bản mới rồi làm lại.", 409)
            theo_so = {c["so"]: c for c in hs["cau"]}
            chon = [c["so"] for c in hs["cau"] if c["tra_loi"] and not c["thieu"] and not c["tt"]] if tat_ca else list(dict.fromkeys(ds_so))
            if any(so not in theo_so for so in chon):
                return loi("SAI_CAU", "Có câu không thuộc phiếu này.")
            moi, luc, doi = dict(hs["xac_nhan"]), bay_gio(), False
            for so in chon:
                c, khoa = theo_so[so], str(so)
                if tt == "bo":
                    if c["tt"]:
                        moi.pop(khoa, None); doi = True
                    continue
                if tt == "xac-nhan" and not ghi_chu and (c["thieu"] or not c["tra_loi"]):
                    return loi("THIEU_TRA_LOI", "Câu này khách chưa trả lời đủ. Anh chị ghi câu trả lời đã hỏi được vào ô ghi chú rồi xác nhận.", 422)
                if c["tt"] == tt and c["ghi_chu"] == ghi_chu:
                    continue
                moi[khoa] = {"tt": tt, "nguoi": nguoi, "luc": luc, "ghi_chu": ghi_chu}
                doi = True
            if doi:
                _hs_ghi(chay, hs["ma"], hs["phien_ban"] + 1, "dang-soan", moi)
                hs = _hs_nap(chay, dong)
            return _hs_xem(hs)
    kq = await run_in_threadpool(lam)
    return kq if isinstance(kq, Response) else JSONResponse(kq)


async def nv_ho_so_gui_duyet(request):
    """Gửi hồ sơ vào duyệt: chốt một bản không đổi (JSON chuẩn tắc, mã băm SHA-256). Chỉ gửi được khi không còn việc chặn."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 4000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    nguoi, ghi_chu = _hs_ten_nguoi(du_lieu), sach_dong(du_lieu.get("ghi_chu"), 500)
    if not nguoi:
        return loi("THIEU_TEN", "Anh chị ghi tên mình để hồ sơ biết ai gửi duyệt.", 422)

    def lam():
        with khoa_ho_so(request.path_params["ma"]) as (chay, dong):
            if not dong:
                return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
            hs = _hs_nap(chay, dong)
            if du_lieu.get("phien_ban") != hs["phien_ban"]:
                return loi("DA_DOI", "Hồ sơ vừa được sửa ở máy khác. Anh chị xem bản mới rồi làm lại.", 409)
            if hs["tt"] == "cho-duyet":        # bấm hai lần, hai người cùng bấm: giữ bản đang chờ
                return _hs_xem(hs)
            if hs["tt"] == "da-duyet":
                return loi("DA_DUYET", "Phiên bản này đã được duyệt. Sửa nội dung thì mới gửi duyệt lại được.", 409)
            viec = ho_so.danh_gia(hs["cau"], hs["khach_hien"])
            if viec:
                return JSONResponse({"loi": {"ma": "CON_VIEC", "thong_bao": f"Còn {len(viec)} việc trước khi gửi duyệt. {viec[0]['ly_do']}",
                                             "viec_con": viec}}, status_code=422)
            hs["phien_ban"] = max(1, hs["phien_ban"])
            nd, _ = _hs_noi_dung(chay, hs)
            chuoi = ho_so.chuan(nd)
            luc = bay_gio()
            chay("INSERT INTO ban_chot (id, phieu_id, phien_ban, bam, bam_du_lieu, noi_dung, tao_luc, nguoi, ghi_chu) VALUES (?,?,?,?,?,?,?,?,?)",
                 (f"{time.time_ns():020d}{secrets.token_hex(4)}", hs["ma"], hs["phien_ban"], ho_so.bam(chuoi), hs["bam_hien"], chuoi, luc, nguoi, ghi_chu))
            _hs_ghi(chay, hs["ma"], hs["phien_ban"], "cho-duyet", hs["xac_nhan"])
            ghi_lich_su(chay, [hs["ma"]], "hs-gui-duyet", nguoi, ghi_chu, luc)
            return _hs_xem(_hs_nap(chay, dong))
    kq = await run_in_threadpool(lam)
    return kq if isinstance(kq, Response) else JSONResponse(kq)


async def nv_ho_so_quyet_dinh(request):
    """Quyết định ở cổng duyệt 01 cho bản đang chờ duyệt: duyet, can-sua, tu-choi. Phải gửi kèm mã bản chốt và mã băm
    đang xem; nội dung đã đổi sau khi chốt thì từ chối quyết định. Quyết định chỉ được thêm, không sửa."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 4000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    qd, nguoi, ghi_chu = du_lieu.get("quyet_dinh"), _hs_ten_nguoi(du_lieu), sach_dong(du_lieu.get("ghi_chu"), 1000)
    if qd not in ho_so.QUYET_DINH:
        return loi("SAI_QUYET_DINH", "Quyết định chưa đúng.")
    if not nguoi:
        return loi("THIEU_TEN", "Anh chị ghi tên người quyết định.", 422)
    if qd != "duyet" and not ghi_chu:
        return loi("THIEU_GHI_CHU", "Anh chị ghi lý do để người soạn hồ sơ biết cần sửa gì.", 422)
    if MA_DUYET:
        ip = dia_chi_khach(request)
        if qua_nhieu(("ma-duyet", ip), 8, 900):
            return loi("QUA_NHIEU", "Nhập sai mã duyệt quá nhiều lần. Hãy thử lại sau 15 phút.", 429)
        if not hmac.compare_digest(str(du_lieu.get("ma_duyet", "")).encode(), MA_DUYET.encode()):
            await asyncio.sleep(0.4)
            return loi("SAI_MA_DUYET", "Mã duyệt chưa đúng.", 403)
        _dem.pop(("ma-duyet", ip), None)     # nhập đúng: không tính các lần gõ trước

    def lam():
        with khoa_ho_so(request.path_params["ma"]) as (chay, dong):
            if not dong:
                return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
            hs = _hs_nap(chay, dong)
            moi = hs["chot"][0] if hs["chot"] else None
            if (not moi or du_lieu.get("ban_chot") != moi["id"] or du_lieu.get("bam") != moi["bam"] or moi["bam_du_lieu"] != hs["bam_hien"]):
                return loi("BAN_CU", "Bản anh chị đang xem không còn là bản chờ duyệt hiện hành (hồ sơ đã đổi). Anh chị xem lại bản mới.", 409)
            if hs["tt"] != "cho-duyet":
                return loi("DA_QUYET_DINH", "Bản này đã có quyết định.", 409)
            noi_dung = chay("SELECT noi_dung FROM ban_chot WHERE id=?", (moi["id"],)).fetchone()[0]
            if ho_so.bam(noi_dung) != moi["bam"]:
                return loi("BAN_CHOT_HONG", "Bản chốt không còn khớp mã băm. Anh chị gửi duyệt lại.", 409)
            if qd == "duyet" and ho_so.danh_gia(hs["cau"], hs["khach_hien"]):
                return loi("CON_VIEC", "Hồ sơ còn việc chưa xong (ví dụ khách vừa báo cần sửa) nên chưa duyệt được. Anh chị chọn Yêu cầu sửa.", 422)
            luc = bay_gio()
            chay("INSERT INTO quyet_dinh (id, phieu_id, ban_chot_id, quyet_dinh, nguoi, ghi_chu, luc) VALUES (?,?,?,?,?,?,?)",
                 (f"{time.time_ns():020d}{secrets.token_hex(4)}", hs["ma"], moi["id"], qd, nguoi, ghi_chu, luc))
            _hs_ghi(chay, hs["ma"], hs["phien_ban"], ho_so.QUYET_DINH[qd][0], hs["xac_nhan"])
            ghi_lich_su(chay, [hs["ma"]], f"hs-{qd}", nguoi, ghi_chu[:500], luc)
            return _hs_xem(_hs_nap(chay, dong))
    kq = await run_in_threadpool(lam)
    return kq if isinstance(kq, Response) else JSONResponse(kq)


async def nv_ho_so_tai(request):
    """Tải thư mục giai đoạn 01 (ZIP). ?ban_chot=<mã>: đúng bản chốt đó (bản cũ được ghi nhãn HISTORICAL).
    Không ghi: bản chốt hiện hành nếu có, không thì bản nháp từ dữ liệu hiện tại."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    ma_chot = request.query_params.get("ban_chot", "")

    def lam():
        with khoa_ho_so(request.path_params["ma"]) as (chay, dong):
            if not dong:
                return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
            kq = _hs_goi(chay, _hs_nap(chay, dong), ma_chot)
            return kq if isinstance(kq, Response) else (kq["goi"], kq["ten_tep"])
    kq = await run_in_threadpool(lam)
    if isinstance(kq, Response):
        return kq
    return Response(kq[0], media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{kq[1]}"'})


def _hs_goi(chay, hs, ma_chot=""):
    """Gói ZIP giai đoạn 01 trong giao dịch đang mở. ma_chot: đúng bản chốt đó; để trống là bản chốt hiện hành nếu có,
    không thì bản nháp. Trả Response lỗi, hoặc {goi, ten_tep, nd, chon, tt, la_ban_cu}."""
    nd_hien, tep_anh = _hs_noi_dung(chay, hs)
    hien_hanh = hs["chot"][0] if hs["chot"] and hs["chot"][0]["bam_du_lieu"] == hs["bam_hien"] else None
    chon = next((c for c in hs["chot"] if c["id"] == ma_chot), None) if ma_chot else hien_hanh
    if ma_chot and not chon:
        return loi("KHONG_THAY", "Không tìm thấy bản chốt này.", 404)
    if chon:
        noi_dung = chay("SELECT noi_dung FROM ban_chot WHERE id=?", (chon["id"],)).fetchone()[0]
        if ho_so.bam(noi_dung) != chon["bam"]:
            return loi("BAN_CHOT_HONG", "Bản chốt không còn khớp mã băm nên không xuất được.", 409)
        nd, qd = json.loads(noi_dung), hs["qd"].get(chon["id"], [])
        la_ban_cu = chon is not hien_hanh
        tt = ho_so.QUYET_DINH[qd[-1]["quyet_dinh"]][0] if qd else "cho-duyet"
    else:
        nd, qd, la_ban_cu, tt = nd_hien, [], False, "dang-soan"
    # Ảnh gốc: đúng những ảnh ghi trong bản chốt (đối chiếu mã băm). Nặng quá mức cho phép thì chỉ ghi danh sách.
    theo_bam = {hashlib.sha256(d).hexdigest(): d for d in tep_anh.values()}
    anh = {a["tep"]: theo_bam[a["sha256"]] for a in nd["anh"] if a["sha256"] in theo_bam}
    ghi_chu_anh = ""
    if sum(len(d) for d in anh.values()) > GOI_ANH_TOI_DA:
        anh, ghi_chu_anh = {}, ("Ảnh gốc nặng hơn mức gói này chứa được nên không kèm theo. Danh sách ảnh và mã băm SHA-256 nằm ở "
                                "`OUTPUT/FOLDER_THONG_TIN/05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md`; ảnh gốc mở ở trang nhân viên, trong phiếu của khách.")
    elif len(anh) < len(nd["anh"]):
        ghi_chu_anh = "Một số ảnh ghi trong bản chốt không còn trong cơ sở dữ liệu nên không kèm được."
    goi = ho_so.tao_goi(nd, chon, qd, tt, la_ban_cu, anh, ghi_chu_anh, TEN_STUDIO, bay_gio())
    duoi = "-nhap" if not chon else "-ban-cu" if la_ban_cu else ""
    return {"goi": goi, "ten_tep": f'ho-so-{nd["ma_ho_so"]}-v{nd["phien_ban"]}{duoi}.zip', "nd": nd, "chon": chon, "tt": tt, "la_ban_cu": la_ban_cu}


def _goi_xuong(goi):
    """Gửi gói ZIP tới Xưởng Dựng. Trả (mã HTTP, dữ liệu JSON); không kết nối được thì (0, {})."""
    yeu_cau = urllib.request.Request(f"{XUONG_URL}/workshop/intake", data=goi, method="POST", headers={
        "Authorization": f"Bearer {XUONG_TOKEN}", "Content-Type": "application/zip", "User-Agent": "b-productions-web"})
    try:
        with urllib.request.urlopen(yeu_cau, timeout=120) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (OSError, ValueError):
        return 0, {}


async def nv_ho_so_gui_xuong(request):
    """Gửi bản đã duyệt (cổng 01) hiện hành sang Xưởng Dựng Phim; Xưởng mở một dự án từ gói đó. Gửi lại cùng bản thì
    Xưởng trả dự án đã mở lần trước. Gọi Xưởng ngoài giao dịch để không giữ khóa phiếu trong lúc chờ mạng."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    if not CO_XUONG:
        return loi("CHUA_NOI_XUONG", "Trang này chưa được nối với Xưởng Dựng Phim (thiếu XUONG_URL, XUONG_TOKEN).", 409)
    du_lieu = await doc_json(request, 2000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Dữ liệu gửi lên chưa đúng.")
    nguoi = _hs_ten_nguoi(du_lieu)
    if not nguoi:
        return loi("THIEU_TEN", "Anh chị ghi tên mình để hồ sơ biết ai gửi sang Xưởng.", 422)
    ma = request.path_params["ma"]

    def chuan_bi():
        with khoa_ho_so(ma) as (chay, dong):
            if not dong:
                return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
            hs = _hs_nap(chay, dong)
            if hs["tt"] != "da-duyet":
                return loi("CHUA_DUYET", "Chỉ gửi sang Xưởng được hồ sơ đã duyệt ở cổng 01 (bản hiện hành).", 409)
            kq = _hs_goi(chay, hs)
            return kq if isinstance(kq, Response) else (kq["goi"], kq["nd"]["phien_ban"])
    kq = await run_in_threadpool(chuan_bi)
    if isinstance(kq, Response):
        return kq
    goi, phien_ban = kq
    ma_http, tra_ve = await run_in_threadpool(_goi_xuong, goi)
    du_an = str(tra_ve.get("project", ""))
    if ma_http not in (200, 201) or not re.fullmatch(r"[a-z0-9-]{1,64}", du_an):
        chi_tiet = sach_dong(str(tra_ve.get("detail", "")), 300)
        thong_bao = ("Chưa kết nối được Xưởng Dựng Phim. Anh chị thử lại sau ít phút." if not ma_http
                     else "Xưởng từ chối khóa gửi hồ sơ. Kiểm tra XUONG_TOKEN." if ma_http in (401, 404)
                     else f"Xưởng chưa nhận hồ sơ{f': {chi_tiet}' if chi_tiet else '.'}")
        return loi("XUONG_LOI", thong_bao, 502)

    def ghi():
        with khoa_ho_so(ma) as (chay, dong):
            if not dong:
                return None
            ghi_lich_su(chay, [ma], "hs-gui-xuong", nguoi, f"{du_an} · phiên bản {phien_ban}")
            return _hs_xem(_hs_nap(chay, dong))
    xem = await run_in_threadpool(ghi)
    if xem is None:
        return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
    return JSONResponse({**xem, "gui_xuong_moi": {"du_an": du_an, "da_co": bool(tra_ve.get("existing")),
                                                  "duong_dan": f"{XUONG_URL}/workshop/p/{du_an}"}})


# ---------- Link riêng cho khách xem lại thông tin ----------
# Nhân viên tạo link ở hồ sơ rồi gửi khách (Zalo, email). Khách mở /xac-nhan/<mã>, xem câu trả lời của mình cùng phần studio
# ghi thêm, rồi bấm "Thông tin đã đúng" hoặc ghi điều cần sửa. Mỗi phiếu một link còn dùng được (tạo link mới thì link cũ bị thu hồi),
# hết hạn sau NGAY_LINK_KHACH ngày, mỗi link khách trả lời một lần. Ai có link thì xem được thông tin trong đó, như chính mã phiếu.
NGAY_LINK_KHACH = 14
MA_LINK = re.compile(r"[A-Za-z0-9_\-]{40,50}")


async def nv_ho_so_link(request):
    """Tạo link cho khách xem lại (thu hồi link đang dùng của phiếu này), hoặc thu hồi link: /link-khach/thu-hoi."""
    if not la_nhan_vien(request):
        return loi("CHUA_DANG_NHAP", "Cần đăng nhập.", 401)
    du_lieu = await doc_json(request, 2000) or {}
    thu_hoi, nguoi = request.url.path.endswith("/thu-hoi"), _hs_ten_nguoi(du_lieu)
    if not thu_hoi and not nguoi:
        return loi("THIEU_TEN", "Anh chị ghi tên mình để hồ sơ biết ai tạo link.", 422)

    def lam():
        with khoa_ho_so(request.path_params["ma"]) as (chay, dong):
            if not dong:
                return loi("KHONG_THAY", "Không tìm thấy phiếu đã gửi này.", 404)
            ma, luc = dong[0], bay_gio()
            da_co = chay("SELECT COUNT(*) FROM link_khach WHERE phieu_id=? AND thu_hoi_luc IS NULL AND het_han>=?", (ma, luc)).fetchone()[0]
            chay("UPDATE link_khach SET thu_hoi_luc=? WHERE phieu_id=? AND thu_hoi_luc IS NULL", (luc, ma))
            if thu_hoi:
                if da_co:
                    ghi_lich_su(chay, [ma], "hs-thu-hoi-link", nguoi, luc=luc)
            else:
                het_han = (datetime.now(GIO_VN) + timedelta(days=NGAY_LINK_KHACH)).strftime("%Y-%m-%d %H:%M:%S")
                chay("INSERT INTO link_khach (id, ma, phieu_id, tao_luc, het_han, nguoi) VALUES (?,?,?,?,?,?)",
                     (f"{time.time_ns():020d}{secrets.token_hex(4)}", secrets.token_urlsafe(32), ma, luc, het_han, nguoi))
                ghi_lich_su(chay, [ma], "hs-link", nguoi, luc=luc)
            return _hs_xem(_hs_nap(chay, dong))
    kq = await run_in_threadpool(lam)
    return kq if isinstance(kq, Response) else JSONResponse(kq)


LINK_HET_HIEU_LUC = "Link này không còn hiệu lực. Quý khách hàng vui lòng liên hệ B PRODUCTIONS để nhận link mới."


def _xn_phieu_cua(ma_link):
    """Mã phiếu của một link còn dùng được, hoặc None (sai mã, đã thu hồi, hết hạn)."""
    if not MA_LINK.fullmatch(ma_link or ""):
        return None
    dong = sql("SELECT phieu_id FROM link_khach WHERE ma=? AND thu_hoi_luc IS NULL AND het_han>=?", (ma_link, bay_gio()), "mot")
    return dong[0] if dong else None


def _xn_xem(chay, hs, ma_link):
    """Những gì khách thấy trên link: câu trả lời của chính khách và phần studio ghi thêm. Không có tên nhân viên, không có mã phiếu."""
    l = chay("SELECT het_han, tra_loi_luc, ket_qua, gop_y FROM link_khach WHERE ma=?", (ma_link,)).fetchone()
    cau = [{"so": c["hien"], "cau": c["cau"], "tra_loi": c["tra_loi"],
            "ghi_them": c["ghi_chu"] if c["tt"] == "xac-nhan" else "", "can_hoi": c["ghi_chu"] if c["tt"] == "can-hoi" else ""}
           for c in hs["cau"] if c["hien"] and (c["tra_loi"] or c["ghi_chu"])]
    return {"studio": TEN_STUDIO, "lien_he": LIEN_HE_HIEN_THI, "lien_he_url": LINK_LIEN_HE, "ten": hs["tra_loi"].get("19.ten", ""),
            "loai": LOAI[bo_cua(hs["tra_loi"])]["ten"], "gui_luc": hs["dong"][2], "het_han": l[0], "cau": cau,
            "da_tra_loi": {"luc": l[1], "ket_qua": l[2], "gop_y": l[3] or ""} if l[1] else None}


async def xn_xem(request):
    if qua_nhieu(("xn-xem", dia_chi_khach(request)), 120, 3600):
        return loi("QUA_NHIEU", "Quý khách hàng mở link quá nhiều lần. Vui lòng thử lại sau.", 429)
    ma_link = request.path_params["ma"]

    def lam():
        ma = _xn_phieu_cua(ma_link)
        if not ma:
            return None
        with khoa_ho_so(ma) as (chay, dong):
            return _xn_xem(chay, _hs_nap(chay, dong), ma_link) if dong else None
    du = await run_in_threadpool(lam)
    return JSONResponse(du) if du else loi("HET_HIEU_LUC", LINK_HET_HIEU_LUC, 404)


async def xn_gui(request):
    """Khách trả lời trên link xem lại: {"ket_qua": "dung"} hoặc {"ket_qua": "can-sua", "gop_y": "…"}. Mỗi link trả lời một lần."""
    du_lieu = await doc_json(request, 8000)
    if du_lieu is None:
        return loi("SAI_DU_LIEU", "Yêu cầu chưa đúng. Quý khách hàng vui lòng thử lại.")
    if qua_nhieu(("xn-gui", dia_chi_khach(request)), 20, 3600):
        return loi("QUA_NHIEU", "Quý khách hàng gửi quá nhiều lần. Vui lòng thử lại sau.", 429)
    ket_qua, gop_y, ma_link = du_lieu.get("ket_qua"), sach_dong(du_lieu.get("gop_y"), 1500), request.path_params["ma"]
    if ket_qua not in ("dung", "can-sua"):
        return loi("SAI_KET_QUA", "Quý khách hàng vui lòng chọn thông tin đã đúng hoặc cần sửa.")
    if ket_qua == "can-sua" and not gop_y:
        return loi("THIEU_GOP_Y", "Quý khách hàng vui lòng ghi điều cần sửa.", 422)

    def lam():
        ma = _xn_phieu_cua(ma_link)
        if not ma:
            return None
        with khoa_ho_so(ma) as (chay, dong):
            if not dong:
                return None
            hs = _hs_nap(chay, dong)
            con = chay("SELECT tra_loi_luc FROM link_khach WHERE ma=? AND thu_hoi_luc IS NULL", (ma_link,)).fetchone()
            if not con:
                return None
            if not con[0]:       # đã trả lời rồi (bấm hai lần, mạng gửi lại): giữ câu trả lời đầu
                luc = bay_gio()
                chay("UPDATE link_khach SET tra_loi_luc=?, ket_qua=?, gop_y=?, phien_ban=?, bam_du_lieu=? WHERE ma=?",
                     (luc, ket_qua, gop_y if ket_qua == "can-sua" else "", hs["phien_ban"], hs["bam_hien"], ma_link))
                ghi_lich_su(chay, [ma], "hs-khach-dung" if ket_qua == "dung" else "hs-khach-sua", "Khách", gop_y[:500] if ket_qua == "can-sua" else "", luc)
                hs = _hs_nap(chay, dong)
            return _xn_xem(chay, hs, ma_link)
    du = await run_in_threadpool(lam)
    return JSONResponse(du) if du else loi("HET_HIEU_LUC", LINK_HET_HIEU_LUC, 404)


async def trang_xem_lai(request):
    """Trang khách xem lại thông tin (/xac-nhan/<mã>). Nội dung do xem-lai.js tải theo mã trong địa chỉ.
    Trang riêng của từng khách: không lưu đệm, không cho máy tìm kiếm lưu, không gửi địa chỉ (có mã) sang trang khác."""
    trang = gan_phien_ban((WEB / "xem-lai.html").read_text(encoding="utf-8"))
    return HTMLResponse(trang, headers={"Cache-Control": "no-store"})


# ---------- Trang và ứng dụng ----------

# Trang công khai không chứa dữ liệu riêng của ai: trình duyệt luôn hỏi lại, CDN Vercel giữ bản sao tới lần triển khai sau.
# CDN giữ trang 5 phút rồi làm mới ngầm (khách vẫn nhận bản đang giữ, không phải chờ): nhân viên sửa video mẫu
# thì trang khách đổi sau khoảng 5 phút. Bộ câu hỏi thì trang tự hỏi bản mới nhất nên khách thấy ngay.
TRANG_CONG_KHAI = "public, max-age=0, must-revalidate, s-maxage=300, stale-while-revalidate=86400"

# Gắn mã phiên bản (băm nội dung) vào đường dẫn CSS, JS, ảnh logo trong trang, ví dụ /style.css?v=1a2b3c4d5e.
# Nhờ vậy trình duyệt giữ các tệp này 1 năm không cần hỏi lại; tệp đổi thì mã đổi, khách nhận bản mới ngay.
# Chỉ áp dụng cho tệp nằm ngay trong web/ (không đụng phông chữ và ảnh mẫu, vì CSS và JS gọi chúng bằng đường dẫn không có mã).
_BAM = {}


# Trang chủ và trang chính sách nạp MỘT tệp CSS gộp (/goi.css) thay cho 4 tệp riêng: bớt 3 lượt hỏi máy chủ trước khi trang hiện chữ
# (PageSpeed báo CSS chặn hiển thị). Gộp đúng thứ tự cũ, bỏ chú thích và khoảng trắng thừa; dựng lại khi một tệp gốc đổi.
GOI_CSS = ("style.css", "brand.css", "desktop.css", "can-doi.css")
_GOI = {"moc": None, "noi_dung": b"", "ma": ""}


def goi_css():
    moc = tuple((WEB / ten).stat().st_mtime_ns for ten in GOI_CSS)
    if _GOI["moc"] != moc:
        nen = ban_nen("goi.css", GOI_CSS)
        if nen is None:
            chu = "\n".join((WEB / ten).read_text(encoding="utf-8") for ten in GOI_CSS)
            chu = re.sub(r"/\*.*?\*/", "", chu, flags=re.S)
            chu = re.sub(r"\s+", " ", chu)
            chu = re.sub(r"\s*([{};])\s*", r"\1", chu).strip()
            nen = chu.encode("utf-8")
        _GOI.update(moc=moc, noi_dung=nen, ma=hashlib.md5(nen).hexdigest()[:10])
    return _GOI


# Bản nén do cong-cu/dong_goi.py tạo trong web/da-nen/. Dòng đầu ghi mã băm của tệp gốc; chỉ dùng khi còn khớp,
# nên sửa tệp gốc mà quên đóng gói lại thì trang vẫn chạy đúng bằng tệp gốc (chỉ nặng hơn).
DA_NEN = WEB / "da-nen"
_NEN = {}


def ban_nen(ten, nguon):
    if os.environ.get("BO_QUA_DA_NEN"):
        return None
    tep = DA_NEN / ten
    try:
        moc = (tep.stat().st_mtime_ns, *((WEB / t).stat().st_mtime_ns for t in nguon))
    except OSError:
        return None
    cu = _NEN.get(ten)
    if cu and cu[0] == moc:
        return cu[1]
    noi_dung = tep.read_bytes()
    h = hashlib.md5()
    for t in nguon:
        h.update((WEB / t).read_bytes())
    khop = noi_dung.startswith(f"/*nguon:{h.hexdigest()}*/".encode())
    _NEN[ten] = (moc, noi_dung if khop else None)
    return _NEN[ten][1]


def css_dau():
    """CSS của thanh trên và phần mở đầu, chèn thẳng vào trang chủ (None nếu chưa đóng gói hoặc đã cũ)."""
    nen = ban_nen("dau.css", GOI_CSS)
    if nen is None:
        return None
    if _NEN.get("dau-bam", (None,))[0] != nen:
        _NEN["dau-bam"] = (nen, "sha256-" + base64.b64encode(hashlib.sha256(nen).digest()).decode())
    return nen.decode("utf-8"), _NEN["dau-bam"][1]


def bam_css_dau():
    dau = css_dau()
    return f" '{dau[1]}'".encode() if dau else b""


def noi_dung_js(ten):
    nen = ban_nen(ten, (ten,))
    return nen if nen is not None else (WEB / ten).read_bytes()


async def tep_js(request):
    return Response(noi_dung_js(request.url.path.lstrip("/")), media_type="text/javascript; charset=utf-8")


async def tep_goi_css(request):
    return Response(goi_css()["noi_dung"], media_type="text/css; charset=utf-8")


def _ma_phien_ban(duong):
    if duong == "/goi.css":
        return goi_css()["ma"]
    if duong in ("/app.js", "/ngon-ngu.js"):
        return hashlib.md5(noi_dung_js(duong[1:])).hexdigest()[:10]
    tep = WEB / duong.lstrip("/")
    try:
        moc = tep.stat().st_mtime_ns
    except OSError:
        return ""
    cu = _BAM.get(duong)
    if cu and cu[0] == moc:
        return cu[1]
    ma = hashlib.md5(tep.read_bytes()).hexdigest()[:10]
    _BAM[duong] = (moc, ma)
    return ma


def gan_phien_ban(trang):
    def thay(m):
        ma = _ma_phien_ban(m.group(2))
        return f'{m.group(1)}{m.group(2)}?v={ma}"' if ma else m.group(0)
    return re.sub(r'((?:href|src)=")(/[\w.-]+\.(?:css|js|webp|png|svg))"', thay, trang)


def dung_trang_chu(che_do_phieu=False, loai=""):
    # Gắn sẵn bộ câu hỏi và danh sách mẫu vào trang để trình duyệt không phải gọi thêm một lượt.
    du_lieu = json.dumps(du_lieu_cau_hinh(), ensure_ascii=False).replace("</", "<\\/")
    trang = gan_phien_ban((WEB / "index.html").read_text(encoding="utf-8")).replace("__CAU_HINH__", du_lieu)
    # Ảnh hai điện thoại bên ở màn hình đầu ghi sẵn trong trang (trước đây app.js mới gắn), để trình duyệt tải ngay:
    # PageSpeed tính một trong hai ảnh này là "nội dung lớn nhất". Thứ tự giống app.js: mẫu MAU_DAU đứng đầu.
    hien = mau_dang_hien()
    ds = [m["ma"] for m in hien]
    if MAU_DAU in ds:
        ds.remove(MAU_DAU); ds.insert(0, MAU_DAU)
    if ds:
        theo_ma = {m["ma"]: m for m in hien}
        mau_dau = theo_ma[ds[0]]
        # Ảnh bìa có thể là ảnh nhân viên tải lên: thay cả đường dẫn, không chỉ mã mẫu.
        for cho, ma in (("__ANH_TRAI__", ds[-1]), ("__ANH_PHAI__", ds[1 % len(ds)]), ("__MAU_DAU__", ds[0])):
            trang = (trang.replace(f"/anh-mau/nho/{cho}.webp", duong_anh_mau(theo_ma[ma], "nho"))
                     .replace(f"/anh-mau/{cho}.webp", duong_anh_mau(theo_ma[ma], "goc")))
        # Chữ dưới điện thoại (ngành, tên, kiểu) của mẫu đầu cũng ghi sẵn, để khung chữ không đổi cỡ khi app.js chạy (CLS).
        trang = (trang.replace("__ANH_TRAI__", ds[-1]).replace("__ANH_PHAI__", ds[1 % len(ds)])
                 .replace("__MAU_DAU__", html.escape(ds[0])).replace("__DT_NGANH__", html.escape(mau_dau.get("nhom", "")))
                 .replace("__DT_TEN__", html.escape(mau_dau.get("ten", ""))).replace("__DT_KIEU__", html.escape(mau_dau.get("kieu", ""))))
    # Dãy chấm đếm mẫu dưới điện thoại cũng ghi sẵn (app.js dùng lại vì đủ số chấm).
    trang = trang.replace("__DT_CHAM__", '<i class="hien"></i>' + "<i></i>" * (len(ds) - 1) if ds else "")
    trang = trang.replace("__DT_NGANH__", "").replace("__DT_TEN__", "").replace("__DT_KIEU__", "")
    if che_do_phieu:
        # Trang điền phiếu riêng (link gửi khách, mã QR): cùng mã nguồn với trang chủ nhưng chỉ hiện phiếu.
        # Không tải ảnh màn hình đầu: bỏ ảnh tải trước, ảnh trong các phần bị ẩn chuyển sang tải khi cần (không bao giờ tải).
        ten = LOAI[loai]["ten"] if loai in LOAI else ""
        trang = trang.replace('<body class="parent-brand">', f'<body class="parent-brand che-do-phieu" data-loai="{html.escape(loai)}">', 1)
        trang = re.sub(r"<title>.*?</title>", f"<title>Phiếu yêu cầu làm video{': ' + html.escape(ten) if ten else ''} | B PRODUCTIONS</title>", trang, count=1)
        trang = re.sub(r'<link rel="preload" href="[^"]*" as="image"[^>]*>\n?', "", trang)
        trang = re.sub(r'<img (?![^>]*\bloading=)(?![^>]*logo-anh)', '<img loading="lazy" ', trang).replace(' fetchpriority="high"', "")
        # CSS đầy đủ để ngay đầu trang: phiếu nằm ngoài "màn hình đầu" của trang chủ.
        return trang
    # CSS màn hình đầu chèn thẳng vào trang để trình duyệt vẽ ngay; tệp CSS đầy đủ chuyển xuống cuối trang
    # nên không còn chặn hiển thị (PageSpeed: "Yêu cầu chặn hiển thị"). Chưa đóng gói thì giữ như cũ.
    dau = css_dau()
    if dau:
        the_css = re.search(r'<link rel="stylesheet" href="/goi\.css[^"]*">\n?', trang)
        if the_css:
            trang = trang.replace(the_css.group(0), f"<style>{dau[0]}</style>\n", 1)
            trang = trang.replace('<script type="application/json" id="cau-hinh">', the_css.group(0) + '<script type="application/json" id="cau-hinh">', 1)
    return trang


async def trang_chu(request):
    return HTMLResponse(dung_trang_chu(), headers={"Cache-Control": TRANG_CONG_KHAI})


async def trang_dien_phieu(request):
    """/phieu và /phieu/<loại video>: khách vào thẳng phiếu, không qua trang chủ (link gửi khách, mã QR)."""
    loai = request.path_params.get("loai", "")
    if loai and loai not in LOAI:
        return RedirectResponse("/phieu", status_code=302)
    return HTMLResponse(dung_trang_chu(True, loai), headers={"Cache-Control": TRANG_CONG_KHAI})


def dia_chi_trang(request):
    """Địa chỉ gốc của trang (https://tên-miền) theo yêu cầu đang đến, để mã QR luôn đúng tên miền đang dùng."""
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    if not re.fullmatch(r"[A-Za-z0-9.\-]{1,200}(:\d{1,5})?", host):
        host = "localhost"
    giao_thuc = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    return f'{giao_thuc if giao_thuc in ("http", "https") else "https"}://{host}'


async def anh_ma_qr(request):
    """Mã QR mở trang điền phiếu (/phieu) theo tên miền đang mở; khách quét mã được ghi nguồn "ma-qr".
    /ma-qr.png: ảnh có logo ở giữa và chữ "Phiếu câu hỏi làm video" bên dưới (the_qr.py), bản gửi Zalo 1080 × 1350,
    ?co=in cho bản in 2480 × 3100. /ma-qr.svg: chỉ có mã. ?loai=<loại> cho mã của riêng một loại video; ?tai=1 để tải về."""
    loai = request.query_params.get("loai", "")
    loai = loai if loai in LOAI else ""
    url = dia_chi_trang(request) + "/phieu" + (f"/{loai}" if loai else "") + "?nguon=ma-qr"
    dau = {"Cache-Control": "public, max-age=3600"}
    if request.url.path.endswith(".png"):
        co = "in" if request.query_params.get("co") == "in" else "zalo"
        if request.query_params.get("tai"):
            dau["Content-Disposition"] = (f'attachment; filename="ma-qr-phieu-cau-hoi{"-" + loai if loai else ""}'
                                          f'{"-ban-in" if co == "in" else ""}.png"')
        chu = {"tieu_de": f"Phiếu câu hỏi: {LOAI[loai]['ten']}"} if loai else {}
        return Response(await run_in_threadpool(the_qr.png, url, co, **chu), media_type="image/png", headers=dau)
    return Response(ma_qr.svg(await run_in_threadpool(ma_qr.ma_tran, url, "H")), media_type="image/svg+xml", headers=dau)


async def trang_chinh_sach(request):
    trang = gan_phien_ban((WEB / "chinh-sach.html").read_text(encoding="utf-8"))
    lien_he = html.escape(LIEN_HE_HIEN_THI)
    if LINK_LIEN_HE:
        lien_he = f'<a href="{html.escape(LINK_LIEN_HE, quote=True)}">{lien_he}</a>'
    trang = trang.replace("__LIEN_HE_STUDIO__", lien_he)
    return HTMLResponse(trang, headers={"Cache-Control": TRANG_CONG_KHAI})


async def trang_nhan_vien(request):
    return FileResponse(WEB / "nhan-vien.html", headers={"Cache-Control": "no-store"})


async def suc_khoe(request):
    await run_in_threadpool(sql, "SELECT 1", (), "mot")
    return JSONResponse({"on": True})


class BaoVe:
    """Thêm các tiêu đề bảo mật cho mọi phản hồi."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        duong_vao = scope.get("path", "")
        if duong_vao == "/" or duong_vao.startswith(("/api/", "/phieu")):
            try:
                await run_in_threadpool(dam_bao_bo)
                await run_in_threadpool(dam_bao_mau)
            except Exception:   # cơ sở dữ liệu tạm lỗi: dùng tiếp bản đang có
                pass

        # Trang nhân viên: yêu cầu đổi dữ liệu (đăng nhập, sửa, xóa…) phải đến từ chính trang này. Cookie đăng nhập đã là
        # SameSite=Strict; đây là lớp chặn thứ hai, phòng trình duyệt cũ hoặc trang lạ giả yêu cầu (CSRF).
        if scope.get("method") in ("POST", "PUT", "PATCH", "DELETE") and duong_vao.startswith("/api/nhan-vien/"):
            tieu_de_vao = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            nguon_den = tieu_de_vao.get("origin", "")
            may = (tieu_de_vao.get("x-forwarded-host") if SAU_PROXY else "") or tieu_de_vao.get("host", "")
            khac_trang = tieu_de_vao.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")
            if nguon_den and nguon_den != "null":
                khac_trang = khac_trang or nguon_den.split("://", 1)[-1].rstrip("/").lower() != may.split(",")[0].strip().lower()
            elif nguon_den == "null":
                khac_trang = True
            if khac_trang:
                return await loi("KHAC_TRANG", "Yêu cầu không đến từ trang nhân viên nên bị chặn.", 403)(scope, receive, send)

        if scope.get("method") == "POST" and re.fullmatch(r"/api/phieu/[^/]+/anh", scope.get("path", "")):
            than = bytearray()
            while True:
                tin = await receive()
                if tin["type"] == "http.disconnect":
                    return
                than.extend(tin.get("body", b""))
                if len(than) > ANH_NANG_NHAT + 200_000:
                    return await loi("ANH_QUA_NANG", f"Ảnh nặng quá {MB_ANH} MB. Quý khách hàng vui lòng chọn ảnh nhẹ hơn.", 413)(scope, receive, send)
                if not tin.get("more_body", False):
                    break
            nhan_goc = receive
            da_doc = False
            async def nhan_anh():
                nonlocal da_doc
                if da_doc:
                    return await nhan_goc()
                da_doc = True
                return {"type": "http.request", "body": bytes(than), "more_body": False}
            receive = nhan_anh

        async def gui(tin):
            if tin["type"] == "http.response.start":
                tieu_de = list(tin.get("headers", []))
                duong = scope.get("path", "")
                if not any(ten.lower() == b"cache-control" for ten, _ in tieu_de):
                    # Phông, ảnh mẫu, video mẫu hầu như không đổi nên cho trình duyệt giữ 30 ngày; còn lại luôn hỏi lại máy chủ.
                    # s-maxage: CDN của Vercel giữ bản sao gần khách nên trang mở nhanh, không phải gọi Python mỗi lần;
                    # Vercel tự xóa bản sao này mỗi lần triển khai bản mới.
                    lau = duong.startswith(("/fonts/", "/anh-mau/", "/video-mau/")) or duong.endswith(".svg")
                    cong_khai = (tin.get("status") == 200 and scope.get("method") in ("GET", "HEAD")
                                 and not duong.startswith(("/api/", "/nhan-vien")))
                    co_ma = cong_khai and re.search(rb"(^|&)v=[0-9a-f]{10}($|&)", scope.get("query_string", b"")) is not None
                    tieu_de.append((b"cache-control", b"no-store" if duong.startswith("/api/")
                                    else b"public, max-age=31536000, immutable" if co_ma
                                    else b"public, max-age=2592000, s-maxage=2592000" if lau and cong_khai
                                    else b"public, max-age=0, must-revalidate, s-maxage=86400" if cong_khai
                                    else b"no-cache"))
                tieu_de += [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                            # Trang khách xem lại có mã riêng trong địa chỉ: không gửi địa chỉ trang sang nơi khác.
                            (b"referrer-policy", b"no-referrer" if duong.startswith("/xac-nhan/") else b"strict-origin-when-cross-origin"),
                            (b"cross-origin-opener-policy", b"same-origin"),
                            # Trang không dùng camera, micro, vị trí, thanh toán…: tắt hẳn (chọn ảnh vẫn qua hộp chọn tệp).
                            (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=(), usb=(), serial=(), bluetooth=(), hid=()"),
                            (b"content-security-policy", b"default-src 'self'; img-src 'self' data: blob: https://i.ytimg.com; style-src 'self'" + bam_css_dau() + b"; "
                                                         b"script-src 'self'; frame-src https://www.youtube-nocookie.com https://www.google.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")]
                if COOKIE_AN_TOAN and not os.environ.get("VERCEL"):   # chạy qua HTTPS (Render…): trình duyệt luôn dùng HTTPS 1 năm; Vercel tự thêm
                    tieu_de.append((b"strict-transport-security", b"max-age=31536000"))
                if duong.startswith(("/api/", "/nhan-vien", "/xac-nhan/")):   # dữ liệu khách, trang nhân viên: không cho máy tìm kiếm lưu
                    tieu_de.append((b"x-robots-tag", b"noindex, nofollow"))
                tin = {**tin, "headers": tieu_de}
            await send(tin)

        await self.app(scope, receive, gui)


tao_bang()

app = BaoVe(GZipMiddleware(Starlette(routes=[
    Route("/", trang_chu),
    Route("/nhan-vien", trang_nhan_vien),
    Route("/phieu", trang_dien_phieu),
    Route("/phieu/{loai}", trang_dien_phieu),
    Route("/ma-qr.svg", anh_ma_qr),
    Route("/ma-qr.png", anh_ma_qr),
    Route("/xac-nhan/{ma}", trang_xem_lai),
    Route("/chinh-sach", trang_chinh_sach),
    Route("/chinh-sach.html", trang_chinh_sach),
    Route("/goi.css", tep_goi_css),
    Route("/app.js", tep_js),
    Route("/ngon-ngu.js", tep_js),
    Route("/tu-dien.js", tep_js),   # từ điển Nhật, Anh: ngon-ngu.js chỉ tải khi khách chọn hai thứ tiếng này
    Route("/api/suc-khoe", suc_khoe),
    Route("/api/cau-hinh", cau_hinh),
    Route("/api/bo-cau-hoi", bo_cau_hoi_moi),
    Route("/api/nhan-vien/bo-cau-hoi", nv_bo_cau_hoi, methods=["GET", "PUT"]),
    Route("/api/nhan-vien/bo-cau-hoi/khoi-phuc", nv_khoi_phuc_bo, methods=["POST"]),
    Route("/api/nhan-vien/mau", nv_mau, methods=["GET", "PUT"]),
    Route("/api/nhan-vien/mau/anh", nv_tai_anh_mau, methods=["POST"]),
    Route("/anh-mau-tai/{ma}/{ban}/{ten}", anh_mau_tai),
    Route("/api/luot-xem", ghi_luot_xem, methods=["POST"]),
    Route("/api/tu-van", gui_tu_van, methods=["POST"]),
    Route("/api/tu-van/bo-sung", bo_sung_tu_van, methods=["POST"]),
    Route("/api/phieu", mo_phieu, methods=["POST"]),
    Route("/api/phieu/{ma}", xem_phieu, methods=["GET"]),
    Route("/api/phieu/{ma}", luu_phieu, methods=["PUT"]),
    Route("/api/phieu/{ma}/anh", tai_anh, methods=["POST"]),
    Route("/api/phieu/{ma}/anh/{anh}", xoa_anh, methods=["DELETE"]),
    Route("/api/phieu/{ma}/gui", gui_phieu, methods=["POST"]),
    Route("/api/nhan-vien/dang-nhap", dang_nhap, methods=["POST"]),
    Route("/api/nhan-vien/dang-xuat", dang_xuat, methods=["POST"]),
    Route("/api/nhan-vien/bao-mat", nv_bao_mat),
    Route("/api/nhan-vien/phieu", nv_phieu),
    Route("/api/nhan-vien/phieu/xoa-nhieu", nv_xoa_nhieu, methods=["POST"]),
    Route("/api/nhan-vien/phieu/khoi-phuc", nv_khoi_phuc, methods=["POST"]),
    Route("/api/nhan-vien/phieu/xoa-vinh-vien", nv_xoa_vinh_vien, methods=["POST"]),
    Route("/api/nhan-vien/phieu/ma", nv_ma_phieu),
    Route("/api/nhan-vien/phieu/{ma}", nv_xoa_phieu, methods=["DELETE"]),
    Route("/api/nhan-vien/phieu/{ma}/anh", nv_anh_cua_phieu),
    Route("/api/nhan-vien/phieu/{ma}/lien-he", nv_danh_dau_lien_he, methods=["POST"]),
    Route("/api/nhan-vien/anh/{anh}", nv_anh),
    Route("/api/nhan-vien/ho-so/{ma}", nv_ho_so),
    Route("/api/nhan-vien/ho-so/{ma}/xac-nhan", nv_ho_so_xac_nhan, methods=["POST"]),
    Route("/api/nhan-vien/ho-so/{ma}/gui-duyet", nv_ho_so_gui_duyet, methods=["POST"]),
    Route("/api/nhan-vien/ho-so/{ma}/quyet-dinh", nv_ho_so_quyet_dinh, methods=["POST"]),
    Route("/api/nhan-vien/ho-so/{ma}/tai", nv_ho_so_tai),
    Route("/api/nhan-vien/ho-so/{ma}/gui-xuong", nv_ho_so_gui_xuong, methods=["POST"]),
    Route("/api/nhan-vien/ho-so/{ma}/link-khach", nv_ho_so_link, methods=["POST"]),
    Route("/api/nhan-vien/ho-so/{ma}/link-khach/thu-hoi", nv_ho_so_link, methods=["POST"]),
    Route("/api/xac-nhan/{ma}", xn_xem, methods=["GET"]),
    Route("/api/xac-nhan/{ma}", xn_gui, methods=["POST"]),
    Route("/api/nhan-vien/xuat-excel", nv_excel, methods=["GET", "POST"]),
    Mount("/", StaticFiles(directory=WEB), name="web"),
]), minimum_size=600))
