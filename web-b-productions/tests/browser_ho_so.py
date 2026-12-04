"""Kiểm tra trên trình duyệt: hồ sơ thông tin và cổng duyệt 01 ở trang nhân viên.
Đi hết một vòng: mở hồ sơ, xác nhận từng câu và xác nhận nhiều câu, đánh dấu cần hỏi lại, gửi duyệt, yêu cầu sửa,
gửi duyệt lại, duyệt, tải thư mục giai đoạn 01 (ZIP), lọc danh sách theo trạng thái hồ sơ; tạo link cho khách xem lại,
khách mở link và báo cần sửa, nhân viên thấy và thu hồi link; khổ điện thoại không tràn ngang.
Chỉ chạy trên máy chủ thử cục bộ: bài thử gửi 3 phiếu giả qua chính trang web.
    python tests/browser_ho_so.py --base-url http://127.0.0.1:8000 --mat-khau <ADMIN_PASSWORD> [--anh thư-mục-ảnh] [--kenh chrome]
"""
import argparse
import io
import json
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('--base-url', default='http://127.0.0.1:8000')
ap.add_argument('--mat-khau', required=True)
ap.add_argument('--anh', default='')
ap.add_argument('--kenh', default='', help='chrome: dùng Chrome cài sẵn thay cho Chromium của Playwright')
args = ap.parse_args()
base = args.base_url.rstrip('/')
if urlsplit(base).hostname not in ('127.0.0.1', 'localhost', '::1'):
    raise SystemExit('Chỉ chạy bài kiểm tra này trên máy chủ thử cục bộ.')
anh = Path(args.anh) if args.anh else None
if anh:
    anh.mkdir(parents=True, exist_ok=True)


def goi(duong, than=None):
    yc = Request(base + duong, data=json.dumps(than).encode() if than is not None else None,
                 headers={'Content-Type': 'application/json'}, method='POST' if than is not None else 'GET')
    with urlopen(yc, timeout=20) as r:
        return json.loads(r.read() or b'{}')


_bo = goi('/api/cau-hinh')['bo_cau_hoi']
# Số câu của phiếu "Sản phẩm, dịch vụ": câu nào cũng có ô bắt buộc, trừ câu 13 mà bài thử có điền, nên đây cũng là số câu đã trả lời.
_cau = next(l for l in _bo['loai'] if l['id'] == _bo['bo_mac_dinh'])['cau']
SO_CAU = len(_cau)
# Nút và thông báo ghi số câu khách thấy trên trang (1, 2, 3…); data-so là số câu trong kho. Hai số khác nhau từ khi phiếu có thêm câu mới.
HIEN = {so: vt for vt, so in enumerate(_cau, start=1)}


def gui_phieu(san_pham, ten):
    """Gửi một phiếu "Sản phẩm, dịch vụ" đủ câu bắt buộc, như khách điền trên trang."""
    bo = goi('/api/cau-hinh')['bo_cau_hoi']
    theo_so = {c['so']: c for c in bo['cau_hoi']}
    loai = next(l for l in bo['loai'] if l['id'] == bo['bo_mac_dinh'])
    tl = {}
    for so in loai['cau']:
        for t in theo_so[so]['truong']:
            if not t.get('bat_buoc'):
                continue
            if t['kieu'] in ('chu', 'doan'):
                tl[f'{so}.{t["id"]}'] = 'Thông tin thử'
            else:
                lc = t['lua_chon'][0]
                lc = lc['ten'] if isinstance(lc, dict) else lc
                tl[f'{so}.{t["id"]}'] = [lc] if t['kieu'] == 'nhieu' else lc
    tl.update({'1.san_pham': san_pham, '1.thuong_hieu': 'Nắng Cosmetics', '19.ten': ten, '19.dia_chi': '0901234567',
               '13.can_tranh': 'Không nhắc tên đối thủ', '5.hien_dung': 'nang.vn, mã NANG10'})
    ma = goi('/api/phieu', {'dong_y_luu': True})['id']
    goi(f'/api/phieu/{ma}/gui', {'dong_y': True, 'tra_loi': tl})
    return ma


for san_pham, ten in (('Son tint san hô', 'Chị Mai'), ('Kem chống nắng', 'Anh Tuấn'), ('Sữa rửa mặt', 'Chị Hoa')):
    gui_phieu(san_pham, ten)

loi_js = []
with sync_playwright() as p:
    trinh = p.chromium.launch(**({'channel': args.kenh} if args.kenh else {}))
    ctx = trinh.new_context(viewport={'width': 1366, 'height': 900}, reduced_motion='reduce', accept_downloads=True)
    page = ctx.new_page(); page.on('pageerror', lambda e: loi_js.append(str(e)))
    page.goto(base + '/nhan-vien', wait_until='networkidle')
    if page.locator('#form-dang-nhap').is_visible():
        page.fill('#mat-khau', args.mat_khau); page.click('#nv-dang-nhap-nut')
    expect(page.locator('#ds-phieu > .nv-hang')).to_have_count(3)

    # 1) Phiếu đã gửi có nhãn "Hồ sơ: chưa lập"; mở phiếu, mở hồ sơ
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Son tint san hô')
    expect(dong.locator('summary .hs-nhan')).to_have_text('Hồ sơ: chưa lập')
    dong.locator('summary').click()
    hs = dong.locator('.hs')
    hs.get_by_role('button', name='Mở hồ sơ').click()
    expect(hs.locator('.hs-tinh')).to_contain_text('phiên bản 0')
    so_cau = hs.locator('.hs-cau').count()
    assert so_cau == SO_CAU, so_cau
    expect(hs.get_by_role('button', name='Gửi duyệt')).to_be_disabled()
    if anh:
        dong.screenshot(path=str(anh / 'ho-so-01-chua-lap.png'))

    # 2) Xác nhận một câu: chưa có tên nhân viên thì hỏi tên, lần sau không hỏi nữa
    cau1 = hs.locator('.hs-cau[data-so="1"]')
    cau1.get_by_role('button', name='Xác nhận câu 1').click()
    hop = hs.locator('.nv-hoi')
    expect(hop).to_be_visible()
    hop.get_by_role('button', name='Xác nhận').click()                      # tên còn trống: giữ hộp
    expect(hop).to_be_visible()
    hop.locator('input').fill('Lan')
    hop.get_by_role('button', name='Xác nhận').click()
    expect(cau1.locator('.hs-tt')).to_have_text('Đã xác nhận')
    expect(hs.locator('.hs-tinh')).to_contain_text('phiên bản 1')
    expect(dong.locator('summary .hs-nhan')).to_have_text('Hồ sơ: đang soạn')
    hs.locator('.hs-cau[data-so="2"]').get_by_role('button', name='Xác nhận câu 2').click()
    expect(hs.locator('.hs-cau[data-so="2"] .hs-tt')).to_have_text('Đã xác nhận')    # đã nhớ tên: không hỏi lại

    # 3) Đánh dấu cần hỏi lại: phải ghi điều cần hỏi; hiện trong danh sách việc còn lại
    cau18 = hs.locator('.hs-cau[data-so="18"]')
    cau18.get_by_role('button', name=f'Đánh dấu câu {HIEN[18]} cần hỏi lại khách').click()
    hop = hs.locator('.nv-hoi')
    hop.get_by_role('button', name='Đánh dấu cần hỏi lại').click()
    expect(hop).to_be_visible()                                              # thiếu điều cần hỏi: giữ hộp
    hop.locator('textarea').fill('Khách chưa chốt ngân sách, hẹn trả lời thứ Sáu')
    hop.get_by_role('button', name='Đánh dấu cần hỏi lại').click()
    expect(cau18.locator('.hs-tt')).to_have_text('Cần hỏi lại')
    expect(hs.locator('.hs-con')).to_contain_text(f'Câu {HIEN[18]} đang đánh dấu cần hỏi lại khách')

    # 4) Xác nhận các câu còn lại một lượt (câu cần hỏi lại giữ nguyên)
    hs.get_by_role('button', name=f'Xác nhận {SO_CAU - 3} câu đã trả lời').click()   # đã xác nhận câu 1, 2; câu 18 đang cần hỏi lại
    hs.locator('.nv-hoi').get_by_role('button', name=f'Xác nhận {SO_CAU - 3} câu').click()
    expect(hs.locator('.hs-tt.xac-nhan')).to_have_count(SO_CAU - 1)
    expect(cau18.locator('.hs-tt')).to_have_text('Cần hỏi lại')
    expect(hs.get_by_role('button', name='Gửi duyệt')).to_be_disabled()
    if anh:
        dong.screenshot(path=str(anh / 'ho-so-02-dang-soan.png'))

    # 5) Hỏi xong: xác nhận câu 18 kèm ghi chú, gửi duyệt
    cau18.get_by_role('button', name=f'Xác nhận câu {HIEN[18]}').click()
    expect(cau18.locator('.hs-tt')).to_have_text('Đã xác nhận')
    expect(hs.locator('.hs-con')).to_have_count(0)
    hs.get_by_role('button', name='Gửi duyệt').click()
    hs.locator('.nv-hoi').get_by_role('button', name='Gửi duyệt').click()
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Son tint san hô')
    hs = dong.locator('.hs')
    expect(dong.locator('summary .hs-nhan')).to_have_text('Hồ sơ: chờ duyệt')
    expect(hs.locator('.hs-chot li')).to_have_count(1)                       # danh sách vẽ lại, hồ sơ vẫn mở
    expect(dong.locator('.lich-su')).to_contain_text('Gửi hồ sơ thông tin vào duyệt')
    if anh:
        dong.screenshot(path=str(anh / 'ho-so-03-cho-duyet.png'))

    # 6) Người duyệt yêu cầu sửa: phải ghi lý do
    hs.get_by_role('button', name='Yêu cầu sửa').click()
    hop = hs.locator('.nv-hoi')
    hop.get_by_role('button', name='Yêu cầu sửa').click()
    expect(hop).to_be_visible()
    hop.locator('input').first.fill('Chị Hà')
    hop.locator('textarea').fill('Hỏi lại khách số video cần giao')
    hop.get_by_role('button', name='Yêu cầu sửa').click()
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Son tint san hô')
    hs = dong.locator('.hs')
    expect(dong.locator('summary .hs-nhan')).to_have_text('Hồ sơ: cần sửa')
    expect(hs.locator('.hs-mo-ta')).to_contain_text('Hỏi lại khách số video cần giao')

    # 7) Sửa ghi chú câu 9, gửi duyệt lại, duyệt
    cau9 = hs.locator('.hs-cau[data-so="9"]')
    cau9.get_by_role('button', name=f'Sửa ghi chú câu {HIEN[9]}').click()
    hop = hs.locator('.nv-hoi')
    hop.locator('textarea').fill('Khách chốt 3 video')
    hop.get_by_role('button', name='Xác nhận').click()
    expect(cau9.locator('.hs-ghi')).to_have_text('Nhân viên ghi: Khách chốt 3 video')
    expect(hs.locator('.hs-chot li').first).to_contain_text('Bản cũ')
    hs.get_by_role('button', name='Gửi duyệt').click()
    hs.locator('.nv-hoi').get_by_role('button', name='Gửi duyệt').click()
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Son tint san hô')
    hs = dong.locator('.hs')
    expect(hs.locator('.hs-chot li')).to_have_count(2)
    hs.get_by_role('button', name='Duyệt', exact=True).click()
    hs.locator('.nv-hoi').get_by_role('button', name='Duyệt', exact=True).click()
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Son tint san hô')
    hs = dong.locator('.hs')
    expect(dong.locator('summary .hs-nhan')).to_have_text('Hồ sơ: đã duyệt')
    expect(hs.get_by_role('button', name='Gửi duyệt')).to_have_count(0)
    expect(dong.locator('.lich-su')).to_contain_text('Duyệt hồ sơ thông tin (cổng 01)')
    if anh:
        dong.screenshot(path=str(anh / 'ho-so-04-da-duyet.png'))

    # 8) Tải thư mục giai đoạn 01: ZIP mở được, là bản đã duyệt
    with page.expect_download() as tai:
        hs.get_by_role('button', name='Tải thư mục giai đoạn 01 (ZIP)').click()
    tep = tai.value
    assert tep.suggested_filename.startswith('ho-so-HS-') and tep.suggested_filename.endswith('.zip'), tep.suggested_filename
    z = zipfile.ZipFile(io.BytesIO(Path(tep.path()).read_bytes()))
    goc = '01_TIEP_NHAN_VA_FOLDER_THONG_TIN/'
    assert json.loads(z.read(goc + 'APPROVAL/decision.json'))['status'] == 'APPROVED'
    assert 'Khách chốt 3 video' in z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/02_TRA_LOI_DA_XAC_NHAN.md').decode()

    # 9) Dòng tổng và bộ lọc theo trạng thái hồ sơ
    expect(page.locator('#hs-tong')).to_contain_text('1 đã duyệt')
    page.locator('#hs-tong').get_by_role('button', name='1 đã duyệt').click()
    expect(page.locator('#ds-phieu > .nv-hang')).to_have_count(1)
    expect(page.locator('#loc-ho-so')).to_have_value('da-duyet')
    page.select_option('#loc-ho-so', 'chua-lap')
    expect(page.locator('#ds-phieu > .nv-hang')).to_have_count(2)
    page.click('#dat-lai-loc')
    expect(page.locator('#ds-phieu > .nv-hang')).to_have_count(3)
    assert page.evaluate('document.documentElement.scrollWidth') <= 1366, 'tràn ngang ở khổ máy tính'

    # 10) Link cho khách xem lại: nhân viên ghi thêm vào câu 9, tạo link; khách mở link (trình duyệt khác, không đăng nhập)
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Sữa rửa mặt')
    dong.locator('summary').click()
    hs = dong.locator('.hs')
    hs.get_by_role('button', name='Mở hồ sơ').click()
    hs.get_by_role('button', name=f'Xác nhận {SO_CAU} câu đã trả lời').click()
    hs.locator('.nv-hoi').get_by_role('button', name=f'Xác nhận {SO_CAU} câu').click()
    expect(hs.locator('.hs-tt.xac-nhan')).to_have_count(SO_CAU)
    hs.locator('.hs-cau[data-so="9"]').get_by_role('button', name=f'Sửa ghi chú câu {HIEN[9]}').click()
    hs.locator('.nv-hoi textarea').fill('Qua điện thoại: khách cần 2 video')
    hs.locator('.nv-hoi').get_by_role('button', name='Xác nhận').click()
    expect(hs.locator('.hs-cau[data-so="9"] .hs-ghi')).to_contain_text('khách cần 2 video')
    hs.get_by_role('button', name='Tạo link cho khách xem lại').click()
    hs.locator('.nv-hoi').get_by_role('button', name='Tạo link').click()
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Sữa rửa mặt')
    hs = dong.locator('.hs')
    link = hs.locator('.hs-link input').input_value()
    assert '/xac-nhan/' in link and link.startswith(base), link
    expect(dong.locator('.lich-su')).to_contain_text('Tạo link cho khách xem lại thông tin')
    if anh:
        hs.locator('.hs-khach').screenshot(path=str(anh / 'ho-so-06-link-khach.png'))

    for rong, cao in ((1366, 900), (390, 844)):
        khach = trinh.new_context(viewport={'width': rong, 'height': cao}, reduced_motion='reduce')
        trang = khach.new_page(); trang.on('pageerror', lambda e: loi_js.append(str(e)))
        trang.goto(link, wait_until='networkidle')
        expect(trang.locator('#xl-tieu-de')).to_be_visible()
        expect(trang.locator('#xl-mo-dau')).to_contain_text('Kính gửi Chị Hoa')
        expect(trang.locator('#xl-ds li')).to_have_count(SO_CAU)
        expect(trang.locator('#xl-ds .xl-them')).to_have_text('B PRODUCTIONS ghi thêm: Qua điện thoại: khách cần 2 video')
        assert trang.evaluate('document.documentElement.scrollWidth') <= rong, f'trang khách tràn ngang ở khổ {rong}'
        if anh:
            trang.screenshot(path=str(anh / f'khach-xem-lai-{rong}.png'), full_page=True)
        if rong > 760:
            khach.close()
            continue
        # Khổ điện thoại: khách trả lời. Chưa chọn, chưa ghi điều cần sửa thì báo lỗi tại chỗ
        trang.get_by_role('button', name='Gửi trả lời').click()
        expect(trang.locator('#xl-bao-loi')).to_contain_text('vui lòng chọn')
        trang.get_by_role('radio', name='Có điều cần sửa').check()
        trang.get_by_role('button', name='Gửi trả lời').click()
        expect(trang.locator('#xl-bao-loi')).to_contain_text('ghi điều cần sửa')
        trang.fill('#xl-gop-y', 'Chúng tôi cần 3 video, không phải 2')
        trang.get_by_role('button', name='Gửi trả lời').click()
        expect(trang.locator('#xl-xong-tieu-de')).to_have_text('Chúng tôi đã nhận điều cần sửa')
        expect(trang.locator('#xl-xong-gop-y')).to_have_text('Chúng tôi cần 3 video, không phải 2')
        expect(trang.locator('#xl-form')).to_be_hidden()
        if anh:
            trang.screenshot(path=str(anh / 'khach-xem-lai-da-gui.png'), full_page=True)
        trang.reload(wait_until='networkidle')                               # mở lại link: vẫn thấy câu trả lời đã gửi, không gửi lại được
        expect(trang.locator('#xl-xong-gop-y')).to_have_text('Chúng tôi cần 3 video, không phải 2')
        expect(trang.locator('#xl-form')).to_be_hidden()
        khach.close()

    # Nhân viên thấy khách báo cần sửa; hồ sơ chưa gửi duyệt được cho tới khi sửa
    page.reload(wait_until='networkidle')
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Sữa rửa mặt')
    dong.locator('summary').click()
    hs = dong.locator('.hs')
    hs.get_by_role('button', name='Mở hồ sơ').click()
    expect(hs.locator('.hs-khach-tl')).to_contain_text('Khách báo cần sửa')
    expect(hs.locator('.hs-khach-tl')).to_contain_text('Chúng tôi cần 3 video, không phải 2')
    expect(hs.get_by_role('button', name='Gửi duyệt')).to_be_disabled()
    expect(dong.locator('.lich-su')).to_contain_text('Khách xem lại và báo cần sửa')
    # Thu hồi link: khách mở lại thì thấy báo link không còn hiệu lực
    hs.get_by_role('button', name='Thu hồi link').click()
    hs.locator('.nv-hoi').get_by_role('button', name='Thu hồi link').click()
    expect(page.locator('#ds-phieu > .nv-hang').filter(has_text='Sữa rửa mặt').locator('.hs-link')).to_have_count(0)
    khach = trinh.new_context(viewport={'width': 390, 'height': 844})
    trang = khach.new_page(); trang.goto(link, wait_until='networkidle')
    expect(trang.locator('#xl-loi-tieu-de')).to_have_text('Link không còn hiệu lực')
    expect(trang.locator('#xl-noi-dung')).to_be_hidden()
    khach.close()
    ctx.close()

    # 11) Khổ điện thoại: hồ sơ và hộp hỏi không tràn ngang
    ctx = trinh.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    page = ctx.new_page(); page.on('pageerror', lambda e: loi_js.append(str(e)))
    page.goto(base + '/nhan-vien', wait_until='networkidle')
    if page.locator('#form-dang-nhap').is_visible():
        page.fill('#mat-khau', args.mat_khau); page.click('#nv-dang-nhap-nut')
    dong = page.locator('#ds-phieu > .nv-hang').filter(has_text='Kem chống nắng')
    dong.locator('summary').click()
    hs = dong.locator('.hs')
    hs.get_by_role('button', name='Mở hồ sơ').click()
    expect(hs.locator('.hs-cau')).to_have_count(SO_CAU)
    hs.locator('.hs-cau[data-so="3"]').get_by_role('button', name='Đánh dấu câu 3 cần hỏi lại khách').click()
    expect(hs.locator('.nv-hoi')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth') <= 390, 'tràn ngang ở khổ điện thoại'
    if anh:
        hs.screenshot(path=str(anh / 'ho-so-05-dien-thoai.png'))
    ctx.close()
    trinh.close()

assert not loi_js, loi_js
print('Đạt: hồ sơ thông tin, cổng duyệt 01 và link khách xem lại chạy đúng trên trình duyệt.')
