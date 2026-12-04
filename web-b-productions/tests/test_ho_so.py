"""Hồ sơ thông tin và cổng duyệt 01: kiểm tra trên cơ sở dữ liệu tạm, không đụng dữ liệu đang vận hành."""
import hashlib
import io
import json
import os
import secrets
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from starlette.testclient import TestClient

if 'may_chu' not in sys.modules:      # chạy riêng tệp này; chạy cùng test_regressions.py thì dùng chung cơ sở dữ liệu tạm của nó
    _TMP = tempfile.TemporaryDirectory()
    os.environ.update(DATA_DIR=_TMP.name, DATABASE_URL='', ADMIN_PASSWORD='test-password', STUDIO_CONTACT='studio@example.test')
    os.environ.pop('RENDER', None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ho_so
import may_chu as m

BANG = ('anh', 'phieu', 'luot_xem', 'bo_cau_hoi', 'mau_video', 'anh_mau', 'lich_su_phieu', 'dang_nhap', 'ho_so', 'ban_chot', 'quyet_dinh', 'link_khach')


class HoSoTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(m.app)
        m._dem.clear()
        for table in BANG:
            m.sql('DELETE FROM ' + table)
        m.dam_bao_bo(ngay=True)
        m.dam_bao_mau(ngay=True)
        r = self.client.post('/api/nhan-vien/dang-nhap', json={'mat_khau': 'test-password'})
        self.assertEqual(r.status_code, 200)

    def tearDown(self):
        self.client.close()

    # ----- tiện ích -----
    def answers(self, bo=None):
        a = {'_bo': bo} if bo else {}
        for c in m.CAU_CUA_BO[bo or m.BO_MAC_DINH]:
            if not m.dang_hien(a, c):
                continue
            for t in c['truong']:
                if not t.get('bat_buoc'):
                    continue
                if t['kieu'] in ('chu', 'doan'):
                    v = 'Kiểm thử'
                else:
                    v = m.ten_lua_chon(t['lua_chon'][0])
                    if t['kieu'] == 'nhieu':
                        v = [v]
                a[f"{c['so']}.{t['id']}"] = v
        a['19.dia_chi'] = '0901234567'
        return a

    def image(self, color='green'):
        out = io.BytesIO()
        Image.new('RGB', (40, 60), color).save(out, format='PNG')
        return out.getvalue()

    def sent(self, extra=None, images=0, bo=None):
        """Một phiếu chi tiết đã gửi; trả mã phiếu."""
        r = self.client.post('/api/phieu', json={'dong_y_luu': True})
        self.assertEqual(r.status_code, 201, r.text)
        ma = r.json()['id']
        for i in range(images):
            r = self.client.post(f'/api/phieu/{ma}/anh', files={'anh': (f'san pham {i}.png', self.image(('green', 'red', 'blue')[i]), 'image/png')})
            self.assertEqual(r.status_code, 201, r.text)
        a = {**self.answers(bo), **(extra or {})}
        r = self.client.post(f'/api/phieu/{ma}/gui', json={'dong_y': True, 'tra_loi': a})
        self.assertEqual(r.status_code, 200, r.text)
        return ma

    def hs(self, ma):
        r = self.client.get(f'/api/nhan-vien/ho-so/{ma}')
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def post(self, ma, viec, **than):
        return self.client.post(f'/api/nhan-vien/ho-so/{ma}/{viec}', json=than)

    def confirm_all(self, ma):
        h = self.hs(ma)
        r = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], tat_ca=True, tt='xac-nhan', nguoi='Lan')
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def submitted(self, ma):
        h = self.confirm_all(ma)
        r = self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan')
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def approved(self, ma, qd='duyet', ghi_chu=''):
        h = self.submitted(ma)
        c = h['ban_chot'][0]
        r = self.post(ma, 'quyet-dinh', ban_chot=c['id'], bam=c['bam'], quyet_dinh=qd, nguoi='Chị Hà', ghi_chu=ghi_chu)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def zip(self, ma, ban_chot=''):
        r = self.client.get(f'/api/nhan-vien/ho-so/{ma}/tai' + (f'?ban_chot={ban_chot}' if ban_chot else ''))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers['content-type'], 'application/zip')
        return zipfile.ZipFile(io.BytesIO(r.content)), r.headers['content-disposition']

    # ----- quyền truy cập -----
    def test_requires_staff_login_and_sent_request(self):
        ma = self.sent()
        draft = self.client.post('/api/phieu', json={'dong_y_luu': True}).json()['id']
        self.assertEqual(self.client.get(f'/api/nhan-vien/ho-so/{draft}').status_code, 404)         # phiếu chưa gửi
        self.assertEqual(self.client.get('/api/nhan-vien/ho-so/' + 'x' * 30).status_code, 404)
        self.assertEqual(self.client.get('/api/nhan-vien/ho-so/ngan').status_code, 404)
        self.client.post('/api/nhan-vien/dang-xuat', json={})
        self.client.cookies.clear()
        for r in (self.client.get(f'/api/nhan-vien/ho-so/{ma}'), self.client.get(f'/api/nhan-vien/ho-so/{ma}/tai'),
                  self.post(ma, 'xac-nhan', phien_ban=0, tat_ca=True, tt='xac-nhan', nguoi='A'),
                  self.post(ma, 'gui-duyet', phien_ban=0, nguoi='A'),
                  self.post(ma, 'quyet-dinh', ban_chot='x', bam='y', quyet_dinh='duyet', nguoi='A')):
            self.assertEqual(r.status_code, 401, r.text)

    def test_cross_site_change_is_blocked(self):
        ma = self.sent()
        r = self.client.post(f'/api/nhan-vien/ho-so/{ma}/xac-nhan', json={'phien_ban': 0, 'tat_ca': True, 'tt': 'xac-nhan', 'nguoi': 'A'},
                             headers={'origin': 'https://trang-la.example'})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(self.hs(ma)['da_lap'])

    # ----- xác nhận từng câu -----
    def test_new_file_lists_every_question_and_blocks_until_confirmed(self):
        ma = self.sent()
        h = self.hs(ma)
        self.assertEqual((h['trang_thai'], h['da_lap'], h['phien_ban'], h['ban_chot']), ('dang-soan', False, 0, []))
        self.assertTrue(h['ma_ho_so'].startswith('HS-'))
        self.assertNotIn(ma, json.dumps(h))                                  # mã phiếu là chìa khóa của khách: không lộ trong hồ sơ
        self.assertEqual(len(h['cau']), len(m.cau_hien(self.answers())))
        can = [c for c in h['cau'] if c['bat_buoc']]
        self.assertEqual(h['dem'], {'can': len(can), 'da_xac_nhan': 0, 'can_hoi': 0, 'tat_ca': len(h['cau'])})
        self.assertEqual(len(h['viec_con']), len(can))
        self.assertFalse(h['du_dieu_kien'])
        r = self.post(ma, 'gui-duyet', phien_ban=0, nguoi='Lan')
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()['loi']['ma'], 'CON_VIEC')
        self.assertEqual(len(r.json()['loi']['viec_con']), len(can))

    def test_confirm_flag_and_clear_one_question(self):
        ma = self.sent()
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=0, cau=[1], tt='xac-nhan').status_code, 422)             # thiếu tên
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=0, cau=[1], tt='can-hoi', nguoi='Lan').status_code, 422)  # thiếu điều cần hỏi
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=0, cau=[9999], tt='xac-nhan', nguoi='Lan').status_code, 400)
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=0, cau=[True], tt='xac-nhan', nguoi='Lan').status_code, 400)
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=0, cau=[1], tt='la', nguoi='Lan').status_code, 400)
        h = self.post(ma, 'xac-nhan', phien_ban=0, cau=[1], tt='xac-nhan', nguoi=' Lan \n', ghi_chu='Khách gọi lại xác nhận').json()
        c1 = next(c for c in h['cau'] if c['so'] == 1)
        self.assertEqual((h['phien_ban'], h['da_lap'], c1['tt'], c1['nguoi'], c1['ghi_chu']), (1, True, 'xac-nhan', 'Lan', 'Khách gọi lại xác nhận'))
        self.assertTrue(c1['luc'])
        # làm lại đúng như cũ: không tạo phiên bản mới
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=1, cau=[1], tt='xac-nhan', nguoi='Lan', ghi_chu='Khách gọi lại xác nhận').json()['phien_ban'], 1)
        h = self.post(ma, 'xac-nhan', phien_ban=1, cau=[2], tt='can-hoi', nguoi='Lan', ghi_chu='Nhóm sản phẩm chưa rõ').json()
        self.assertEqual((h['phien_ban'], h['dem']['can_hoi']), (2, 1))
        self.assertIn('cần hỏi lại', next(v for v in h['viec_con'] if v['so'] == 2)['ly_do'])
        h = self.post(ma, 'xac-nhan', phien_ban=2, cau=[2], tt='bo').json()
        self.assertEqual((h['phien_ban'], h['dem']['can_hoi'], next(c for c in h['cau'] if c['so'] == 2)['tt']), (3, 0, ''))

    def test_stale_revision_is_rejected(self):
        ma = self.sent()
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=0, cau=[1], tt='xac-nhan', nguoi='Lan').status_code, 200)
        r = self.post(ma, 'xac-nhan', phien_ban=0, cau=[2], tt='xac-nhan', nguoi='Minh')       # máy khác còn giữ bản cũ
        self.assertEqual((r.status_code, r.json()['loi']['ma']), (409, 'DA_DOI'))
        self.assertEqual(self.post(ma, 'gui-duyet', phien_ban=0, nguoi='Minh').status_code, 409)
        self.assertEqual(self.hs(ma)['phien_ban'], 1)

    def test_confirm_all_skips_unanswered_and_flagged(self):
        ma = self.sent()
        h = self.post(ma, 'xac-nhan', phien_ban=0, cau=[3], tt='can-hoi', nguoi='Lan', ghi_chu='Hỏi lại').json()
        h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], tat_ca=True, tt='xac-nhan', nguoi='Lan').json()
        by = {c['so']: c for c in h['cau']}
        self.assertEqual(by[3]['tt'], 'can-hoi')
        self.assertEqual(by[13]['tt'], '')                                   # câu 13 không bắt buộc, khách bỏ trống
        self.assertTrue(all(c['tt'] == 'xac-nhan' for c in h['cau'] if c['tra_loi'] and c['so'] != 3))
        self.assertEqual([v['so'] for v in h['viec_con']], [3])
        self.assertEqual(self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], tat_ca=True, tt='can-hoi', nguoi='Lan', ghi_chu='x').status_code, 400)

    def test_quick_request_needs_staff_notes_for_missing_answers(self):
        data = dict(san_pham='Cà phê rang', lien_he='0901 234 567', dong_y=True, ma_gui=secrets.token_hex(24))
        self.assertEqual(self.client.post('/api/tu-van', json=data).status_code, 201)
        ma = 'tv_' + data['ma_gui']
        h = self.hs(ma)
        self.assertEqual(h['loai_yeu_cau'], 'tu-van-nhanh')
        thieu = [c for c in h['cau'] if c['bat_buoc'] and c['thieu']]
        self.assertGreater(len(thieu), 10)
        so = thieu[0]['so']
        r = self.post(ma, 'xac-nhan', phien_ban=0, cau=[so], tt='xac-nhan', nguoi='Lan')
        self.assertEqual((r.status_code, r.json()['loi']['ma']), (422, 'THIEU_TRA_LOI'))
        h = self.post(ma, 'xac-nhan', phien_ban=0, cau=[so], tt='xac-nhan', nguoi='Lan', ghi_chu='Khách nói qua điện thoại: mỹ phẩm').json()
        self.assertNotIn(so, [v['so'] for v in h['viec_con']])
        # xác nhận tất cả không tự xác nhận câu còn thiếu
        h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], tat_ca=True, tt='xac-nhan', nguoi='Lan').json()
        self.assertTrue(all(c['tt'] == '' for c in h['cau'] if c['thieu'] and c['so'] != so))
        self.assertFalse(h['du_dieu_kien'])

    # ----- gửi duyệt và quyết định -----
    def test_submit_creates_immutable_snapshot_with_hash(self):
        ma = self.sent(images=2)
        h = self.submitted(ma)
        self.assertEqual((h['trang_thai'], len(h['ban_chot'])), ('cho-duyet', 1))
        c = h['ban_chot'][0]
        self.assertTrue(c['hien_hanh'])
        self.assertEqual((c['nguoi'], c['phien_ban'], c['quyet_dinh']), ('Lan', h['phien_ban'], []))
        noi_dung = m.sql('SELECT noi_dung FROM ban_chot WHERE id=?', (c['id'],), 'mot')[0]
        self.assertEqual(hashlib.sha256(noi_dung.encode()).hexdigest(), c['bam'])
        nd = json.loads(noi_dung)
        self.assertEqual(noi_dung, ho_so.chuan(nd))                          # JSON chuẩn tắc
        self.assertEqual((nd['goi'], nd['cong'], nd['viec_con'], len(nd['anh'])), ('FOLDER_THONG_TIN', 'G1', [], 2))
        self.assertNotIn(ma, noi_dung)
        for a, (du,) in zip(nd['anh'], m.sql('SELECT du_lieu FROM anh WHERE phieu_id=? ORDER BY tao_luc, id', (ma,), 'tat')):
            self.assertEqual(a['sha256'], hashlib.sha256(bytes(du)).hexdigest())
        # bấm gửi duyệt lần nữa: vẫn một bản
        again = self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Minh').json()
        self.assertEqual([x['id'] for x in again['ban_chot']], [c['id']])
        self.assertEqual(self.post(ma, 'gui-duyet', phien_ban=h['phien_ban']).status_code, 422)   # thiếu tên

    def test_decision_rules(self):
        ma = self.sent()
        h = self.submitted(ma)
        c = h['ban_chot'][0]
        ok = dict(ban_chot=c['id'], bam=c['bam'], nguoi='Chị Hà')
        self.assertEqual(self.post(ma, 'quyet-dinh', **ok, quyet_dinh='xoa').status_code, 400)
        self.assertEqual(self.post(ma, 'quyet-dinh', **{**ok, 'nguoi': ' '}, quyet_dinh='duyet').status_code, 422)
        self.assertEqual(self.post(ma, 'quyet-dinh', **ok, quyet_dinh='can-sua').status_code, 422)            # thiếu lý do
        self.assertEqual(self.post(ma, 'quyet-dinh', **{**ok, 'bam': '0' * 64}, quyet_dinh='duyet').status_code, 409)
        self.assertEqual(self.post(ma, 'quyet-dinh', **{**ok, 'ban_chot': 'khac'}, quyet_dinh='duyet').status_code, 409)
        self.assertEqual(self.hs(ma)['trang_thai'], 'cho-duyet')
        r = self.post(ma, 'quyet-dinh', **ok, quyet_dinh='duyet', ghi_chu='Đủ thông tin')
        self.assertEqual(r.status_code, 200, r.text)
        h = r.json()
        self.assertEqual(h['trang_thai'], 'da-duyet')
        self.assertEqual([(q['quyet_dinh'], q['nguoi'], q['ghi_chu'], q['ten']) for q in h['ban_chot'][0]['quyet_dinh']],
                         [('duyet', 'Chị Hà', 'Đủ thông tin', 'Duyệt')])
        self.assertEqual(self.post(ma, 'quyet-dinh', **ok, quyet_dinh='tu-choi', ghi_chu='x').status_code, 409)   # đã có quyết định
        self.assertEqual(self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan').status_code, 409)       # đã duyệt
        lich_su = [x['viec'] for x in self.client.get('/api/nhan-vien/phieu').json()['phieu'][0]['lich_su']]
        self.assertEqual(lich_su, ['hs-duyet', 'hs-gui-duyet'])

    def test_changes_requested_then_resubmitted(self):
        ma = self.sent()
        h = self.approved(ma, 'can-sua', 'Hỏi lại ngân sách')
        self.assertEqual(h['trang_thai'], 'can-sua')
        h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], cau=[18], tt='xac-nhan', nguoi='Lan', ghi_chu='Khách chốt 10 triệu').json()
        self.assertEqual(h['trang_thai'], 'dang-soan')
        self.assertFalse(h['ban_chot'][0]['hien_hanh'])
        h = self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan').json()
        self.assertEqual((h['trang_thai'], len(h['ban_chot'])), ('cho-duyet', 2))
        self.assertNotEqual(h['ban_chot'][0]['bam'], h['ban_chot'][1]['bam'])
        # quyết định trên bản cũ bị từ chối
        cu = h['ban_chot'][1]
        self.assertEqual(self.post(ma, 'quyet-dinh', ban_chot=cu['id'], bam=cu['bam'], quyet_dinh='duyet', nguoi='Hà').status_code, 409)

    def test_edit_after_approval_makes_snapshot_historical(self):
        ma = self.sent()
        h = self.approved(ma)
        self.assertEqual(h['trang_thai'], 'da-duyet')
        chot = h['ban_chot'][0]
        h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], cau=[1], tt='can-hoi', nguoi='Lan', ghi_chu='Khách đổi tên sản phẩm').json()
        self.assertEqual((h['trang_thai'], h['ban_chot'][0]['hien_hanh']), ('dang-soan', False))
        self.assertEqual(h['ban_chot'][0]['quyet_dinh'][0]['quyet_dinh'], 'duyet')      # quyết định cũ còn nguyên
        z, ten = self.zip(ma, chot['id'])
        self.assertIn('-ban-cu.zip', ten)
        decision = json.loads(z.read(f'{ho_so.THU_MUC}/APPROVAL/decision.json'))
        self.assertEqual((decision['status'], decision['historical'], decision['decision']), ('HISTORICAL', True, 'APPROVED'))
        self.assertIn('BẢN CŨ', z.read(f'{ho_so.THU_MUC}/OUTPUT/FOLDER_THONG_TIN/00_BAT_DAU_TU_DAY.md').decode())
        z, ten = self.zip(ma)                                                # không ghi bản chốt: bản nháp hiện tại
        self.assertIn('-nhap.zip', ten)
        self.assertEqual(json.loads(z.read(f'{ho_so.THU_MUC}/APPROVAL/decision.json'))['status'], 'DRAFT')
        self.assertEqual(self.client.get(f'/api/nhan-vien/ho-so/{ma}/tai?ban_chot=khong-co').status_code, 404)

    def test_customer_follow_up_after_approval_reopens_file(self):
        data = dict(san_pham='Cà phê rang', lien_he='0901 234 567', dong_y=True, ma_gui=secrets.token_hex(24))
        self.assertEqual(self.client.post('/api/tu-van', json=data).status_code, 201)
        ma = 'tv_' + data['ma_gui']
        h = self.hs(ma)
        for c in [c for c in h['cau'] if c['bat_buoc']]:
            h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], cau=[c['so']], tt='xac-nhan', nguoi='Lan', ghi_chu='Đã hỏi qua điện thoại').json()
        self.assertTrue(h['du_dieu_kien'])
        h = self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan').json()
        c = h['ban_chot'][0]
        self.assertEqual(self.post(ma, 'quyet-dinh', ban_chot=c['id'], bam=c['bam'], quyet_dinh='duyet', nguoi='Hà').json()['trang_thai'], 'da-duyet')
        self.assertEqual(self.client.get('/api/nhan-vien/phieu?ho_so=da-duyet').json()['tong'], 1)
        # khách trả lời thêm trong 24 giờ: nội dung đổi, bản đã duyệt thành bản cũ
        self.assertEqual(self.client.post('/api/tu-van/bo-sung', json={'ma_gui': data['ma_gui'], 'ten': 'Chị Mai'}).status_code, 200)
        self.assertEqual(self.client.get('/api/nhan-vien/phieu?ho_so=da-duyet').json()['tong'], 0)
        h = self.hs(ma)
        self.assertEqual((h['trang_thai'], h['ban_chot'][0]['hien_hanh']), ('dang-soan', False))

    def test_approver_code_when_configured(self):
        ma = self.sent()
        h = self.submitted(ma)
        c = h['ban_chot'][0]
        self.assertFalse(h['can_ma_duyet'])
        with patch.object(m, 'MA_DUYET', 'ma-duyet-rieng-2026'), patch('may_chu.asyncio.sleep'):
            self.assertTrue(self.hs(ma)['can_ma_duyet'])
            than = dict(ban_chot=c['id'], bam=c['bam'], quyet_dinh='duyet', nguoi='Chị Hà')
            self.assertEqual(self.post(ma, 'quyet-dinh', **than).status_code, 403)
            self.assertEqual(self.post(ma, 'quyet-dinh', **than, ma_duyet='sai').status_code, 403)
            self.assertEqual(self.hs(ma)['trang_thai'], 'cho-duyet')
            self.assertEqual(self.post(ma, 'quyet-dinh', **than, ma_duyet='ma-duyet-rieng-2026').json()['trang_thai'], 'da-duyet')
        ma2 = self.sent()
        c2 = self.submitted(ma2)['ban_chot'][0]
        with patch.object(m, 'MA_DUYET', 'ma-duyet-rieng-2026'), patch('may_chu.asyncio.sleep'):
            than = dict(ban_chot=c2['id'], bam=c2['bam'], quyet_dinh='duyet', nguoi='Chị Hà', ma_duyet='sai')
            self.assertEqual([self.post(ma2, 'quyet-dinh', **than).status_code for _ in range(9)], [403] * 8 + [429])
            self.assertEqual(self.post(ma2, 'quyet-dinh', **{**than, 'ma_duyet': 'ma-duyet-rieng-2026'}).status_code, 429)

    # ----- thư mục giai đoạn 01 (ZIP) -----
    def test_brand_quality_and_music_reach_brief_and_package(self):
        # Góp ý 03/12/2026: video ra thiếu logo, chưa nêu được chất lượng sản phẩm, nhạc chưa hợp. Phiếu hỏi thêm các ý này,
        # và gói gửi Xưởng phải mang đủ: brief, tóm lược cho máy đọc, tệp logo ghi rõ vai trò.
        r = self.client.post('/api/phieu', json={'dong_y_luu': True})
        ma = r.json()['id']
        logo = io.BytesIO()
        Image.new('RGBA', (120, 60), (10, 90, 60, 0)).save(logo, format='PNG')
        self.assertEqual(self.client.post(f'/api/phieu/{ma}/anh', files={'anh': ('tra sua.png', self.image('green'), 'image/png')}).status_code, 201)
        self.assertEqual(self.client.post(f'/api/phieu/{ma}/anh', files={'anh': ('Logo Nắng Việt.png', logo.getvalue(), 'image/png')},
                                          data={'vai_tro': 'logo'}).status_code, 201)
        a = {**self.answers('mang-xa-hoi'), '50.san_pham': 'Trà sữa trân châu đường đen',
             '50.diem_manh': 'Trân châu nấu mới mỗi ngày\nTrà ủ lạnh 8 tiếng', '50.chung_minh': ['Chứng nhận, kiểm định', 'Đánh giá của khách hàng'],
             '50.chi_tiet': 'Hơn 2.000 đánh giá 5 sao', '49.logo': 'Cả hai vị trí', '49.ten_hien': 'NẮNG VIỆT', '49.slogan': 'Ngon từ hạt đầu tiên',
             '49.mau': 'Xanh lá đậm và trắng', '51.khong_khi': 'Sôi động, trẻ trung', '51.tham_khao': 'https://www.tiktok.com/@nangviet/video/1'}
        r = self.client.post(f'/api/phieu/{ma}/gui', json={'dong_y': True, 'tra_loi': a})
        self.assertEqual(r.status_code, 200, r.text)
        self.approved(ma)
        z, _ = self.zip(ma)
        goc = ho_so.THU_MUC + '/'
        names = [n[len(goc):] for n in z.namelist()]
        anh = sorted(n for n in names if n.startswith('INPUT/FILE_GOC_CUA_KHACH/'))
        self.assertEqual(len(anh), 2)
        ten_logo = [n for n in anh if '_LOGO_' in n]
        self.assertEqual(len(ten_logo), 1, anh)
        self.assertRegex(ten_logo[0], r'^INPUT/FILE_GOC_CUA_KHACH/0[12]_LOGO_Logo_Nắng_Việt\.png$')
        with Image.open(io.BytesIO(z.read(goc + ten_logo[0]))) as tep_logo:
            self.assertEqual((tep_logo.mode, tep_logo.getpixel((0, 0))[3]), ('RGBA', 0))       # logo tới Xưởng còn nền trong suốt
        snapshot = json.loads(z.read(goc + 'SNAPSHOT/snapshot.json'))
        self.assertEqual(sorted(x.get('vai_tro', '') for x in snapshot['anh']), ['', 'logo'])
        self.assertEqual(next(x['tep'] for x in snapshot['anh'] if x.get('vai_tro') == 'logo'), ten_logo[0].rsplit('/', 1)[1])
        tl = snapshot['tom_luoc']
        self.assertEqual((tl['san_pham'], tl['thuong_hieu'], tl['logo'], tl['slogan'], tl['mau_thuong_hieu'], tl['nhac']),
                         ('Trà sữa trân châu đường đen', 'NẮNG VIỆT', 'Cả hai vị trí', 'Ngon từ hạt đầu tiên', 'Xanh lá đậm và trắng', 'Sôi động, trẻ trung'))
        self.assertIn('Trân châu nấu mới mỗi ngày', tl['diem_manh'])
        self.assertEqual((tl['kieu_video'], tl['nganh']), (a['11.kieu'][0], a['22.nganh']))      # kiểu video khách thích tới được Xưởng
        self.assertEqual((tl['chung_minh'], tl['chung_minh_chi_tiet'], tl['nhac_tham_khao']),
                         ('Chứng nhận, kiểm định, Đánh giá của khách hàng', 'Hơn 2.000 đánh giá 5 sao', 'https://www.tiktok.com/@nangviet/video/1'))
        brief = z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/03_BRIEF_CHUAN_HOA.md').decode()
        for can in ('**Sản phẩm, dịch vụ hoặc chủ đề chính:** Trà sữa trân châu đường đen', '**Điểm mạnh cần thể hiện:** Trân châu nấu mới mỗi ngày / Trà ủ lạnh 8 tiếng',
                    '**Điều chứng minh chất lượng:** Chứng nhận, kiểm định, Đánh giá của khách hàng', '**Chi tiết chứng minh:** Hơn 2.000 đánh giá 5 sao',
                    '**Tệp logo gửi kèm phiếu:** Có', '**Vị trí logo trong video:** Cả hai vị trí', '**Tên thương hiệu ghi trong video:** NẮNG VIỆT',
                    '**Slogan hoặc câu chốt:** Ngon từ hạt đầu tiên', '**Màu thương hiệu:** Xanh lá đậm và trắng', '**Nhạc nền:** Sôi động, trẻ trung'):
            self.assertIn(can, brief)
        tai_nguyen = z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md').decode()
        self.assertIn('| Logo |', tai_nguyen)
        self.assertIn('**Tệp logo khách gửi:** ' + ten_logo[0].rsplit('/', 1)[1], tai_nguyen)
        tieu_chi = z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/07_TIEU_CHI_DANH_GIA_DUNG_SAI.md').decode()
        for can in ('Logo xuất hiện đúng vị trí khách chọn', 'Video thể hiện được từng điểm mạnh khách nêu', 'Nhạc nền đúng không khí khách chọn',
                    'không thêm chứng nhận hay số liệu'):
            self.assertIn(can, tieu_chi)
        # Excel của nhân viên: brief 17 mục có các ý mới, ảnh logo ghi rõ là logo
        from openpyxl import load_workbook
        r = self.client.get('/api/nhan-vien/xuat-excel')
        self.assertEqual(r.status_code, 200)
        chu_excel = '\n'.join(str(o.value) for trang in load_workbook(io.BytesIO(r.content)).worksheets for hang in trang.iter_rows() for o in hang if o.value)
        for can in ('Trân châu nấu mới mỗi ngày', 'Cả hai vị trí', 'Sôi động, trẻ trung', 'Logo: Logo Nắng Việt.png'):
            self.assertIn(can, chu_excel)

    def test_package_without_logo_says_logo_is_missing_and_old_snapshots_still_export(self):
        ma = self.sent(images=1)
        self.approved(ma)
        z, _ = self.zip(ma)
        goc = ho_so.THU_MUC + '/'
        snapshot = json.loads(z.read(goc + 'SNAPSHOT/snapshot.json'))
        self.assertNotIn('vai_tro', snapshot['anh'][0])                                # ảnh thường: bản chốt giữ đúng cấu trúc cũ
        tai_nguyen = z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md').decode()
        self.assertIn('**Tệp logo khách gửi:** Chưa có', tai_nguyen)
        # Bản chốt lập trước 03/12/2026 không có các khóa tóm lược mới: vẫn dựng được đủ tệp.
        cu = json.loads(json.dumps(snapshot))
        for khoa in ('san_pham', 'thuong_hieu', 'don_vi', 'diem_manh', 'diem_nhan', 'chung_minh', 'chung_minh_chi_tiet', 'logo', 'slogan',
                     'mau_thuong_hieu', 'nhac', 'nhac_tham_khao', 'kieu_video', 'nganh', 'noi_dung', 'thong_diep', 'vi_tri', 'chu_de',
                     'phan_them', 'su_kien', 'mo_ta'):
            cu['tom_luoc'].pop(khoa)
        tep = ho_so.cac_tep(cu, None, [], 'dang-soan', False)
        self.assertIn('OUTPUT/FOLDER_THONG_TIN/07_TIEU_CHI_DANH_GIA_DUNG_SAI.md', tep)
        self.assertIn('**Vị trí logo khách chọn:** —', tep['OUTPUT/FOLDER_THONG_TIN/05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md'])

    def test_package_matches_stage_folder_template_and_checksums(self):
        ma = self.sent(images=2, extra={'13.can_tranh': 'Không nhắc | đối thủ\nKhông dùng nhạc buồn', '5.hien_dung': '=HYPERLINK("x")'})
        h = self.approved(ma, ghi_chu='Đủ thông tin')
        chot = h['ban_chot'][0]
        z, ten = self.zip(ma)
        self.assertRegex(ten, r'filename="ho-so-HS-[0-9A-F]{10}-v\d+\.zip"')
        goc = ho_so.THU_MUC + '/'
        names = {n[len(goc):] for n in z.namelist()}
        self.assertTrue(all(n.startswith(goc) for n in z.namelist()))
        for can in ['00_DOC_GIAI_DOAN.md', 'stage_manifest.json', 'MANIFEST.json', 'WORK/01_BANG_TRA_LOI.md', 'OUTPUT/00_DAU_RA_CAN_CO.md',
                    'REVIEW/00_XEM_VA_DUYET.md', 'REVIEW/CHECKLIST.md', 'REVIEW/PHAN_HOI.md', 'APPROVAL/decision.json',
                    'SNAPSHOT/snapshot.json', 'SNAPSHOT/snapshot.sha256', 'OUTPUT/FOLDER_THONG_TIN/manifest.json'] + \
                   [f'OUTPUT/FOLDER_THONG_TIN/{t}' for t in ('00_BAT_DAU_TU_DAY.md', '01_THONG_TIN_DU_AN.md', '02_TRA_LOI_DA_XAC_NHAN.md',
                    '03_BRIEF_CHUAN_HOA.md', '04_MA_TRAN_VIDEO_BAN_GIAO.md', '05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md', '06_THIEU_MAU_THUAN_CAN_HOI.md',
                    '07_TIEU_CHI_DANH_GIA_DUNG_SAI.md', '08_NGUON_VA_PHAN_HOI.md', '09_PHIEU_DUYET_THONG_TIN.md')]:
            self.assertIn(can, names)
        # mã băm trong MANIFEST đúng với từng tệp; bản chốt trong gói đúng mã băm đã duyệt
        manifest = json.loads(z.read(goc + 'MANIFEST.json'))
        self.assertEqual({f['path'] for f in manifest['files']}, names - {'MANIFEST.json'})
        for f in manifest['files']:
            du = z.read(goc + f['path'])
            self.assertEqual((len(du), hashlib.sha256(du).hexdigest()), (f['bytes'], f['sha256']), f['path'])
        self.assertEqual((manifest['content_hash'], manifest['snapshot_id'], manifest['historical']), (chot['bam'], chot['id'], False))
        self.assertEqual(hashlib.sha256(z.read(goc + 'SNAPSHOT/snapshot.json')).hexdigest(), chot['bam'])
        self.assertTrue(z.read(goc + 'SNAPSHOT/snapshot.sha256').decode().startswith(chot['bam']))
        decision = json.loads(z.read(goc + 'APPROVAL/decision.json'))
        self.assertEqual((decision['status'], decision['decision'], decision['reviewer_id'], decision['content_hash'], decision['review_notes']),
                         ('APPROVED', 'APPROVED', 'Chị Hà', chot['bam'], 'Đủ thông tin'))
        info = json.loads(z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/manifest.json'))
        self.assertEqual((info['status'], info['approved_by'], info['missing_codes'], info['blocking_issues']), ('APPROVED', 'Chị Hà', [], []))
        self.assertEqual(json.loads(z.read(goc + 'stage_manifest.json'))['status'], 'APPROVED')
        # ảnh gốc của khách: đúng nội dung, tên tệp an toàn
        anh = sorted(n for n in names if n.startswith('INPUT/FILE_GOC_CUA_KHACH/'))
        self.assertEqual(len(anh), 2)                                        # hai ảnh tải cùng một giây: thứ tự theo mã ảnh
        for n in anh:
            self.assertRegex(n, r'^INPUT/FILE_GOC_CUA_KHACH/0[12]_san_pham_[01]\.png$')
        goc_db = [bytes(d[0]) for d in m.sql('SELECT du_lieu FROM anh WHERE phieu_id=? ORDER BY tao_luc, id', (ma,), 'tat')]
        self.assertEqual([z.read(goc + n) for n in anh], goc_db)
        # lời của khách không làm vỡ bảng; mã phiếu (chìa khóa của khách) không có trong tệp nào
        brief = z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/03_BRIEF_CHUAN_HOA.md').decode()
        self.assertIn('Không nhắc | đối thủ / Không dùng nhạc buồn', brief)
        bang = z.read(goc + 'WORK/01_BANG_TRA_LOI.md').decode()
        self.assertIn('Không nhắc \\| đối thủ<br>Không dùng nhạc buồn', bang)
        for n in z.namelist():
            self.assertNotIn(ma.encode(), z.read(n), n)
        tieu_chi = z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/07_TIEU_CHI_DANH_GIA_DUNG_SAI.md').decode()
        self.assertIn('=HYPERLINK("x")', tieu_chi)
        self.assertIn('| R-', tieu_chi)
        self.assertIn('ĐÃ DUYỆT', z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/09_PHIEU_DUYET_THONG_TIN.md').decode())

    def test_draft_package_before_any_confirmation(self):
        ma = self.sent(bo='su-kien')
        z, ten = self.zip(ma)
        self.assertIn('-v0-nhap.zip', ten)
        goc = ho_so.THU_MUC + '/'
        self.assertIn(goc + 'SNAPSHOT/CHUA_CO_BAN_CHOT.md', z.namelist())
        self.assertNotIn(goc + 'SNAPSHOT/snapshot.json', z.namelist())
        self.assertIn('BẢN NHÁP', z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/00_BAT_DAU_TU_DAY.md').decode())
        self.assertIn('Sự kiện', z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/01_THONG_TIN_DU_AN.md').decode())
        info = json.loads(z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/manifest.json'))
        self.assertEqual((info['status'], info['approved_by'], info['confirmed_question_codes']), ('DRAFT', None, []))
        self.assertGreater(len(info['blocking_issues']), 5)
        self.assertIn('Khách không gửi ảnh', z.read(goc + 'INPUT/FILE_GOC_CUA_KHACH/GHI_CHU.md').decode())

    def test_heavy_images_are_listed_but_not_bundled(self):
        ma = self.sent(images=1)
        with patch.object(m, 'GOI_ANH_TOI_DA', 10):
            z, _ = self.zip(ma)
        goc = ho_so.THU_MUC + '/'
        self.assertEqual([n for n in z.namelist() if '/INPUT/' in n], [goc + 'INPUT/FILE_GOC_CUA_KHACH/GHI_CHU.md'])
        self.assertIn('không kèm theo', z.read(goc + 'INPUT/FILE_GOC_CUA_KHACH/GHI_CHU.md').decode())
        self.assertIn('01_san_pham_0.png', z.read(goc + 'OUTPUT/FOLDER_THONG_TIN/05_TAI_NGUYEN_VA_QUYEN_SU_DUNG.md').decode())

    def test_every_video_type_can_reach_approval(self):
        for loai in m.LOAI:
            with self.subTest(loai=loai):
                ma = self.sent(bo=loai)
                self.assertEqual(self.approved(ma)['trang_thai'], 'da-duyet')
                z, _ = self.zip(ma)
                self.assertIn(m.LOAI[loai]['ten'], z.read(f'{ho_so.THU_MUC}/OUTPUT/FOLDER_THONG_TIN/04_MA_TRAN_VIDEO_BAN_GIAO.md').decode())
                # Xưởng lập đề bài sản xuất từ tóm lược: loại video nào cũng phải cho biết phim nói về điều gì.
                tl = json.loads(z.read(f'{ho_so.THU_MUC}/SNAPSHOT/snapshot.json'))['tom_luoc']
                chinh = {'doanh-nghiep': 'noi_dung', 'tuyen-dung': 'vi_tri', 'san-pham-dich-vu': 'san_pham', 'mang-xa-hoi': 'san_pham',
                         'giao-duc': 'diem_nhan', 'dao-tao': 'chu_de', 'su-kien': 'su_kien', 'khac': 'mo_ta'}[loai]
                self.assertTrue(tl[chinh], (loai, chinh))

    # ----- danh sách, số liệu, xóa -----
    def test_list_filter_and_counts_by_file_status(self):
        a, b, c, d = self.sent(), self.sent(), self.sent(), self.sent()
        self.confirm_all(a)
        self.submitted(b)
        self.approved(c)
        ds = lambda hs: {p['id'] for p in self.client.get(f'/api/nhan-vien/phieu?ho_so={hs}').json()['phieu']}
        self.assertEqual((ds('chua-lap'), ds('dang-soan'), ds('cho-duyet'), ds('da-duyet'), ds('tu-choi')), ({d}, {a}, {b}, {c}, set()))
        self.assertEqual(len(ds('khong-co')), 4)                             # giá trị lạ: bỏ qua bộ lọc
        du = self.client.get('/api/nhan-vien/phieu').json()
        self.assertEqual({p['id']: (p['ho_so'], p['ten_ho_so']) for p in du['phieu']},
                         {a: ('dang-soan', 'Đang soạn'), b: ('cho-duyet', 'Chờ duyệt'), c: ('da-duyet', 'Đã duyệt'), d: ('', 'Chưa lập')})
        self.assertEqual(du['thong_ke']['ho_so'], {'dang-soan': 1, 'cho-duyet': 1, 'da-duyet': 1, 'can-sua': 0, 'tu-choi': 0})
        self.assertEqual({x['id'] for x in self.client.get('/api/nhan-vien/phieu/ma?ho_so=cho-duyet').json()['ma']}, {b})
        r = self.client.post('/api/nhan-vien/xuat-excel', json={'loc': {'ho_so': 'da-duyet'}})
        self.assertEqual(r.status_code, 200)
        # xóa hết phiếu đang lọc theo trạng thái hồ sơ: chỉ đúng các phiếu đó
        r = self.client.post('/api/nhan-vien/phieu/xoa-nhieu', json={'loc': {'ho_so': 'cho-duyet'}, 'so_du_kien': 1, 'xac_nhan': True})
        self.assertEqual(r.json(), {'da_xoa': 1})
        self.assertEqual(self.client.get('/api/nhan-vien/phieu').json()['tong'], 3)
        self.assertEqual(self.client.get(f'/api/nhan-vien/ho-so/{b}').status_code, 404)       # phiếu trong thùng rác: không mở hồ sơ

    def test_permanent_delete_removes_file_snapshots_and_decisions(self):
        ma, giu = self.sent(), self.sent()
        self.approved(ma)
        self.approved(giu)
        for x in (ma, giu):
            self.assertEqual(self.post(x, 'link-khach', nguoi='Lan').status_code, 200)
        self.client.request('DELETE', f'/api/nhan-vien/phieu/{ma}', json={'xac_nhan': True})
        r = self.client.post('/api/nhan-vien/phieu/xoa-vinh-vien', json={'ma': [ma], 'xac_nhan': True})
        self.assertEqual(r.json(), {'da_xoa': 1})
        for bang in ('ho_so', 'ban_chot', 'quyet_dinh', 'link_khach'):
            self.assertEqual([d[0] for d in m.sql(f'SELECT phieu_id FROM {bang}', (), 'tat')], [giu], bang)

    def test_restored_request_keeps_its_file(self):
        ma = self.sent()
        self.approved(ma)
        self.client.request('DELETE', f'/api/nhan-vien/phieu/{ma}', json={'xac_nhan': True})
        self.client.post('/api/nhan-vien/phieu/khoi-phuc', json={'ma': [ma], 'xac_nhan': True})
        self.assertEqual(self.hs(ma)['trang_thai'], 'da-duyet')

    # ----- link riêng cho khách xem lại -----
    def link(self, ma, nguoi='Lan'):
        r = self.post(ma, 'link-khach', nguoi=nguoi)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()['link_khach']['duong_dan'].rsplit('/', 1)[1]

    def khach(self):
        """Trình duyệt của khách: không có cookie nhân viên."""
        c = TestClient(m.app)
        self.addCleanup(c.close)
        return c

    def test_customer_link_shows_own_answers_and_staff_notes_only(self):
        ma = self.sent()
        h = self.post(ma, 'xac-nhan', phien_ban=0, cau=[9], tt='xac-nhan', nguoi='Lan', ghi_chu='Khách chốt 3 video').json()
        h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], cau=[17], tt='can-hoi', nguoi='Lan', ghi_chu='Hạn cụ thể là ngày nào?').json()
        self.assertEqual((h['link_khach'], h['khach']), (None, None))
        self.assertEqual(self.post(ma, 'link-khach').status_code, 422)                    # thiếu tên người tạo
        token = self.link(ma)
        self.assertRegex(token, r'^[A-Za-z0-9_-]{43}$')
        khach = self.khach()
        r = khach.get(f'/api/xac-nhan/{token}')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers['cache-control'], 'no-store')
        self.assertIn('noindex', r.headers['x-robots-tag'])
        du = r.json()
        self.assertEqual((du['ten'], du['loai'], du['da_tra_loi']), ('Kiểm thử', 'Sản phẩm, dịch vụ', None))
        hien = {c['so']: c['hien'] for c in h['cau']}                                    # khách thấy số thứ tự trên trang, không phải số câu trong kho
        by = {c['so']: c for c in du['cau']}
        self.assertEqual((by[hien[9]]['ghi_them'], by[hien[9]]['can_hoi'], by[hien[17]]['ghi_them'], by[hien[17]]['can_hoi']),
                         ('Khách chốt 3 video', '', '', 'Hạn cụ thể là ngày nào?'))
        self.assertNotIn(hien[13], by)                                                   # câu khách bỏ trống, không có ghi chú: không hiện
        chu = json.dumps(du, ensure_ascii=False)
        for khong_co in (ma, 'Lan', 'HS-'):                                              # không lộ mã phiếu, tên nhân viên, mã hồ sơ
            self.assertNotIn(khong_co, chu)
        # trang của khách: không lưu đệm, không gửi địa chỉ có mã sang nơi khác
        r = khach.get(f'/xac-nhan/{token}')
        self.assertEqual((r.status_code, r.headers['cache-control'], r.headers['referrer-policy']), (200, 'no-store', 'no-referrer'))
        self.assertIn('noindex', r.headers['x-robots-tag'])
        self.assertIn('/xem-lai.js?v=', r.text)
        self.assertNotIn(token, r.text)
        for sai in ('x' * 43, 'ngan', token[:-1] + ('A' if token[-1] != 'A' else 'B')):
            self.assertEqual(khach.get(f'/api/xac-nhan/{sai}').status_code, 404)
            self.assertEqual(khach.post(f'/api/xac-nhan/{sai}', json={'ket_qua': 'dung'}).status_code, 404)

    def test_customer_confirms_once_and_it_is_recorded_in_snapshot(self):
        ma = self.sent()
        h = self.confirm_all(ma)
        token = self.link(ma)
        khach = self.khach()
        self.assertEqual(khach.post(f'/api/xac-nhan/{token}', json={'ket_qua': 'khac'}).status_code, 400)
        self.assertEqual(khach.post(f'/api/xac-nhan/{token}', json={'ket_qua': 'can-sua', 'gop_y': '  '}).status_code, 422)
        r = khach.post(f'/api/xac-nhan/{token}', json={'ket_qua': 'dung', 'gop_y': 'bỏ qua'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()['da_tra_loi']['ket_qua'], r.json()['da_tra_loi']['gop_y']), ('dung', ''))
        # trả lời lần hai không ghi đè lần đầu
        r = khach.post(f'/api/xac-nhan/{token}', json={'ket_qua': 'can-sua', 'gop_y': 'Đổi ý'})
        self.assertEqual(r.json()['da_tra_loi']['ket_qua'], 'dung')
        h = self.hs(ma)
        self.assertEqual((h['khach']['ket_qua'], h['khach']['khop'], h['khach']['phien_ban'], h['link_khach']['da_tra_loi']), ('dung', True, h['phien_ban'], True))
        self.assertTrue(h['du_dieu_kien'])
        h = self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan').json()
        nd = json.loads(m.sql('SELECT noi_dung FROM ban_chot WHERE id=?', (h['ban_chot'][0]['id'],), 'mot')[0])
        self.assertEqual(nd['khach_xac_nhan']['ket_qua'], 'dung')
        z, _ = self.zip(ma)
        self.assertIn('xác nhận thông tin đúng', z.read(f'{ho_so.THU_MUC}/OUTPUT/FOLDER_THONG_TIN/09_PHIEU_DUYET_THONG_TIN.md').decode())
        viec = [x['viec'] for x in self.client.get('/api/nhan-vien/phieu').json()['phieu'][0]['lich_su']]
        self.assertEqual(viec, ['hs-gui-duyet', 'hs-khach-dung', 'hs-link'])

    def test_customer_change_request_blocks_until_file_is_updated(self):
        ma = self.sent()
        h = self.confirm_all(ma)
        token = self.link(ma)
        r = self.khach().post(f'/api/xac-nhan/{token}', json={'ket_qua': 'can-sua', 'gop_y': 'Cần 3 video\nkhông phải 1'})
        self.assertEqual(r.status_code, 200, r.text)
        h = self.hs(ma)
        self.assertEqual((h['khach']['ket_qua'], h['khach']['gop_y'], h['du_dieu_kien']), ('can-sua', 'Cần 3 video\nkhông phải 1', False))
        self.assertEqual((h['viec_con'][0]['loai'], len(h['viec_con'])), ('khach-can-sua', 1))
        self.assertEqual(self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan').status_code, 422)
        ls = self.client.get('/api/nhan-vien/phieu').json()['phieu'][0]['lich_su'][0]
        self.assertEqual((ls['viec'], ls['nguoi'], ls['ghi_chu']), ('hs-khach-sua', 'Khách', 'Cần 3 video\nkhông phải 1'))
        # nhân viên sửa theo ý khách: nội dung đổi, câu trả lời cũ của khách không còn chặn
        h = self.post(ma, 'xac-nhan', phien_ban=h['phien_ban'], cau=[9], tt='xac-nhan', nguoi='Lan', ghi_chu='Khách sửa: 3 video').json()
        self.assertEqual((h['khach']['khop'], h['du_dieu_kien']), (False, True))
        h = self.post(ma, 'gui-duyet', phien_ban=h['phien_ban'], nguoi='Lan').json()
        self.assertEqual(h['trang_thai'], 'cho-duyet')
        self.assertIsNone(json.loads(m.sql('SELECT noi_dung FROM ban_chot WHERE id=?', (h['ban_chot'][0]['id'],), 'mot')[0])['khach_xac_nhan'])

    def test_customer_change_request_while_in_review_blocks_approval(self):
        ma = self.sent()
        token = self.link(ma)
        h = self.submitted(ma)
        c = h['ban_chot'][0]
        self.assertEqual(self.khach().post(f'/api/xac-nhan/{token}', json={'ket_qua': 'can-sua', 'gop_y': 'Sai số điện thoại'}).status_code, 200)
        than = dict(ban_chot=c['id'], bam=c['bam'], nguoi='Chị Hà')
        r = self.post(ma, 'quyet-dinh', **than, quyet_dinh='duyet')
        self.assertEqual((r.status_code, r.json()['loi']['ma']), (422, 'CON_VIEC'))
        self.assertEqual(self.post(ma, 'quyet-dinh', **than, quyet_dinh='can-sua', ghi_chu='Khách báo sai số').json()['trang_thai'], 'can-sua')

    def test_new_link_revokes_old_one_and_links_expire(self):
        ma = self.sent()
        cu = self.link(ma)
        moi = self.link(ma, 'Minh')
        self.assertNotEqual(cu, moi)
        khach = self.khach()
        self.assertEqual((khach.get(f'/api/xac-nhan/{cu}').status_code, khach.get(f'/api/xac-nhan/{moi}').status_code), (404, 200))
        self.assertEqual(self.hs(ma)['link_khach']['nguoi'], 'Minh')
        # hết hạn
        m.sql("UPDATE link_khach SET het_han='2020-01-01 00:00:00' WHERE ma=?", (moi,))
        self.assertEqual(khach.get(f'/api/xac-nhan/{moi}').status_code, 404)
        self.assertEqual(khach.post(f'/api/xac-nhan/{moi}', json={'ket_qua': 'dung'}).status_code, 404)
        self.assertIsNone(self.hs(ma)['link_khach'])
        # thu hồi; phiếu vào thùng rác thì link cũng hết hiệu lực
        ba = self.link(ma)
        r = self.post(ma, 'link-khach/thu-hoi')
        self.assertEqual((r.status_code, r.json()['link_khach']), (200, None))
        self.assertEqual(khach.get(f'/api/xac-nhan/{ba}').status_code, 404)
        bon = self.link(ma)
        self.client.request('DELETE', f'/api/nhan-vien/phieu/{ma}', json={'xac_nhan': True})
        self.assertEqual(khach.get(f'/api/xac-nhan/{bon}').status_code, 404)
        self.assertEqual(khach.post(f'/api/xac-nhan/{bon}', json={'ket_qua': 'dung'}).status_code, 404)

    def test_customer_link_is_rate_limited(self):
        ma = self.sent()
        token = self.link(ma)
        khach = self.khach()
        ket_qua = [khach.post(f'/api/xac-nhan/{"y" * 43}', json={'ket_qua': 'dung'}).status_code for _ in range(21)]
        self.assertEqual(ket_qua, [404] * 20 + [429])
        self.assertEqual(khach.post(f'/api/xac-nhan/{token}', json={'ket_qua': 'dung'}).status_code, 429)

    # ----- gửi sang Xưởng Dựng Phim -----
    def test_send_to_workshop_only_when_connected_and_approved(self):
        ma = self.sent(images=1)
        self.assertFalse(self.hs(ma)['xuong']['bat'])
        r = self.post(ma, 'gui-xuong', nguoi='Lan')
        self.assertEqual((r.status_code, r.json()['loi']['ma']), (409, 'CHUA_NOI_XUONG'))
        gui = []
        def xuong_gia(goi):
            gui.append(goi)
            return 201, {'project': 'bp-hs-abc-v1', 'existing': len(gui) > 1}
        with patch.multiple(m, CO_XUONG=True, XUONG_URL='https://xuong.example.test', XUONG_TOKEN='k'), patch.object(m, '_goi_xuong', xuong_gia):
            self.assertTrue(self.hs(ma)['xuong']['bat'])
            self.submitted(ma)
            r = self.post(ma, 'gui-xuong', nguoi='Lan')
            self.assertEqual((r.status_code, r.json()['loi']['ma']), (409, 'CHUA_DUYET'))
            self.assertEqual(self.post(ma, 'gui-xuong', nguoi='').status_code, 422)
            c = self.hs(ma)['ban_chot'][0]
            r = self.post(ma, 'quyet-dinh', ban_chot=c['id'], bam=c['bam'], quyet_dinh='duyet', nguoi='Chị Hà', ghi_chu='')
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(gui, [])
            r = self.post(ma, 'gui-xuong', nguoi='Lan')
            self.assertEqual(r.status_code, 200, r.text)
            du = r.json()
            self.assertEqual(du['gui_xuong_moi'], {'du_an': 'bp-hs-abc-v1', 'da_co': False, 'duong_dan': 'https://xuong.example.test/workshop/p/bp-hs-abc-v1'})
            self.assertEqual(du['xuong']['lan_gui']['du_an'], 'bp-hs-abc-v1')
            self.assertEqual(du['xuong']['lan_gui']['phien_ban'], du['phien_ban'])
            # gói gửi đi là gói đã duyệt hiện hành, đúng mã băm bản chốt
            z = zipfile.ZipFile(io.BytesIO(gui[0]))
            manifest = json.loads(z.read(ho_so.THU_MUC + '/MANIFEST.json'))
            self.assertEqual((manifest['content_hash'], manifest['historical']), (c['bam'], False))
            self.assertEqual(json.loads(z.read(ho_so.THU_MUC + '/OUTPUT/FOLDER_THONG_TIN/manifest.json'))['status'], 'APPROVED')
            self.assertTrue(any(n.startswith(ho_so.THU_MUC + '/INPUT/FILE_GOC_CUA_KHACH/') and n.endswith('.png') for n in z.namelist()))
            self.assertEqual([x['viec'] for x in m.lich_su_cua([ma])[ma]].count('hs-gui-xuong'), 1)
            # Xưởng không nhận: báo lỗi, không ghi lịch sử
            with patch.object(m, '_goi_xuong', lambda goi: (0, {})):
                r = self.post(ma, 'gui-xuong', nguoi='Lan')
            self.assertEqual((r.status_code, r.json()['loi']['ma']), (502, 'XUONG_LOI'))
            with patch.object(m, '_goi_xuong', lambda goi: (422, {'detail': 'Hồ sơ này chưa được duyệt ở cổng 01.'})):
                r = self.post(ma, 'gui-xuong', nguoi='Lan')
            self.assertIn('chưa được duyệt', r.json()['loi']['thong_bao'])
            self.assertEqual([x['viec'] for x in m.lich_su_cua([ma])[ma]].count('hs-gui-xuong'), 1)
            # gửi lại cùng bản: Xưởng trả dự án cũ
            r = self.post(ma, 'gui-xuong', nguoi='Lan')
            self.assertTrue(r.json()['gui_xuong_moi']['da_co'])

    # ----- phần tính toán thuần -----
    def test_pure_helpers(self):
        self.assertEqual(ho_so.chuan({'b': 1, 'a': ['é', None]}), '{"a":["é",null],"b":1}')
        self.assertEqual(ho_so.ten_tep_an_toan(3, '../../etc/pass wd.JPG', 'image/jpeg'), '03_etc_pass_wd.jpg')
        self.assertEqual(ho_so.ten_tep_an_toan(1, '', 'image/webp'), '01_anh.webp')
        self.assertEqual(ho_so.ten_tep_an_toan(1, 'ảnh sản phẩm.png', 'image/png'), '01_ảnh_sản_phẩm.png')
        self.assertEqual(ho_so._o('a|b\nc\\'), 'a\\|b<br>c\\\\')
        anh = [{'id': 'x', 'kich_thuoc': 5}]
        goc = ho_so.bam_du_lieu({'1.a': 'b'}, anh, {})
        self.assertEqual(goc, ho_so.bam_du_lieu({'1.a': 'b'}, anh, {'1': {'tt': '', 'nguoi': 'A'}}))
        self.assertEqual(ho_so.bam_du_lieu({'1.a': 'b'}, anh, {'1': {'tt': 'xac-nhan', 'nguoi': 'A', 'luc': '1'}}),
                         ho_so.bam_du_lieu({'1.a': 'b'}, anh, {'1': {'tt': 'xac-nhan', 'nguoi': 'B', 'luc': '2'}}))
        for khac in (ho_so.bam_du_lieu({'1.a': 'c'}, anh, {}), ho_so.bam_du_lieu({'1.a': 'b'}, [], {}),
                     ho_so.bam_du_lieu({'1.a': 'b'}, anh, {'1': {'tt': 'xac-nhan'}}),
                     ho_so.bam_du_lieu({'1.a': 'b'}, anh, {'1': {'tt': 'xac-nhan', 'ghi_chu': 'x'}})):
            self.assertNotEqual(goc, khac)
        chot = {'bam_du_lieu': goc}
        self.assertEqual(ho_so.trang_thai(None, goc, None), 'dang-soan')
        self.assertEqual(ho_so.trang_thai(chot, goc, None), 'cho-duyet')
        self.assertEqual(ho_so.trang_thai(chot, goc, {'quyet_dinh': 'can-sua'}), 'can-sua')
        self.assertEqual(ho_so.trang_thai(chot, 'khac', {'quyet_dinh': 'duyet'}), 'dang-soan')


if __name__ == '__main__':
    unittest.main()
