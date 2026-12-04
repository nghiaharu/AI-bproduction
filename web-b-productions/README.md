# B PRODUCTIONS — Trang tiếp nhận yêu cầu video AI

Trang web công khai giúp chủ shop và doanh nghiệp xem video mẫu làm bằng AI, chọn phong cách, rồi gửi yêu cầu để B PRODUCTIONS tư vấn, lên phương án và báo giá. Khách không cần tạo tài khoản. Nhân viên xem và xử lý yêu cầu tại `/nhan-vien`: theo dõi liên hệ, lập **hồ sơ thông tin** cho từng yêu cầu, duyệt ở **cổng duyệt 01** rồi tải thư mục giai đoạn 01 cho bước viết kịch bản (Chặng A của quy trình 2 chặng, 8 giai đoạn trong “Dự án tự động”).

- Trang đang chạy: https://ks-bpro.vercel.app (trang nhân viên: https://ks-bpro.vercel.app/nhan-vien)
- Công ty: B PRODUCTIONS — https://www.bprovn.com
- Mã nguồn: https://github.com/khanh22102004/d-n-web-t-ng

## Mục lục

1. [Tổng quan](#1-tổng-quan)
2. [Tính năng](#2-tính-năng)
3. [Nhận diện và giao diện](#3-nhận-diện-và-giao-diện)
4. [Cấu trúc thư mục](#4-cấu-trúc-thư-mục)
5. [Kiến trúc kỹ thuật](#5-kiến-trúc-kỹ-thuật)
6. [Chạy trên máy](#6-chạy-trên-máy)
7. [Cấu hình](#7-cấu-hình)
8. [Nội dung: mẫu, câu hỏi, đánh giá, số liệu](#8-nội-dung-mẫu-câu-hỏi-đánh-giá-số-liệu)
9. [API](#9-api)
10. [Triển khai](#10-triển-khai)
11. [Cập nhật một bản đang dùng](#11-cập-nhật-một-bản-đang-dùng)
12. [Dữ liệu, ảnh và quyền riêng tư](#12-dữ-liệu-ảnh-và-quyền-riêng-tư)
13. [Kiểm thử](#13-kiểm-thử)
14. [Giới hạn và việc chờ xác nhận](#14-giới-hạn-và-việc-chờ-xác-nhận)
15. [Lịch sử thay đổi](#15-lịch-sử-thay-đổi)

---

## 1. Tổng quan

**Mục tiêu:** biến người xem thành người để lại số điện thoại, bằng cách cho họ thấy ngay video mẫu thật và chỉ hỏi những gì cần để tư vấn.

**Hành trình của khách:**

```
Màn hình đầu  →  Thư viện 13 video mẫu  →  Tư vấn nhanh (2 ô)  →  Studio liên hệ
     │                    │                        │
     │                    └─ Khung xem video ──────┤  (form ngay dưới video)
     └─ "Tôi đã có yêu cầu cụ thể" → Chọn loại video (8 loại) → Khoảng 20 câu của loại đó → Xác nhận
```

**Hành trình của yêu cầu sau khi khách gửi (Chặng A, giai đoạn 01):**

```
Phiếu đã gửi → Nhân viên xác nhận từng câu với khách → (Khách xem lại trên link riêng) → Gửi duyệt: chốt bản có mã băm
     → Người phụ trách: Duyệt / Yêu cầu sửa / Từ chối → Tải thư mục 01_TIEP_NHAN_VA_FOLDER_THONG_TIN (ZIP) → giai đoạn 02
```

**Người dùng:**

| Ai | Làm gì | Ở đâu |
|---|---|---|
| Khách | Xem mẫu, gửi tư vấn nhanh hoặc phiếu chi tiết | `/` |
| Khách được gửi link hoặc quét mã QR | Vào thẳng trang điền phiếu, không qua trang chủ | `/phieu`, `/phieu/<loại video>` |
| Nhân viên studio | Xem, tìm, lọc theo trạng thái và loại video, đánh dấu đã liên hệ, tích chọn nhiều phiếu để xuất Excel hoặc xóa, lấy link phiếu theo loại video; lập hồ sơ thông tin, gửi duyệt, tải thư mục giai đoạn 01 | `/nhan-vien` |
| Người phụ trách (PM) | Duyệt, yêu cầu sửa hoặc từ chối hồ sơ đang chờ duyệt | `/nhan-vien`, mục Hồ sơ thông tin của phiếu |
| Khách được gửi link xem lại | Xem lại thông tin studio đã ghi nhận, bấm “Thông tin đã đúng” hoặc ghi điều cần sửa | `/xac-nhan/<mã>` |
| Mọi người | Đọc cách dùng thông tin | `/chinh-sach` |

**Giọng văn:** tiếng Việt, xưng "chúng tôi", gọi khách là "Quý khách hàng" (viết hoa chữ Q), lịch sự, không dùng "ạ"; câu đã có "Quý khách hàng" thì câu ngay sau không lặp lại (ví dụ "Vui lòng thử lại sau."). Trang nhân viên giữ cách gọi nội bộ. Không đưa lời chứng thực, số liệu, giá hay khách hàng chưa được studio xác nhận.

## 2. Tính năng

### Phía khách

- **Màn hình đầu:** tiêu đề "Video AI chân thật chất lượng cao", ba điện thoại xòe quạt phát video mẫu, nền là tường poster các mẫu trôi chậm. Mẫu đầu tiên là ST025 (hoạt hình giới thiệu món ăn).
- **Điện thoại có tiếng:** video chạy không tiếng khi vào trang; tiếng chỉ bật khi khách bấm vào video trên điện thoại hoặc nút "Bật tiếng" (chạm chỗ khác, như ô điền thông tin, không bật tiếng). Đây là giới hạn của trình duyệt: không trang nào tự phát có tiếng khi khách chưa tương tác.
- **Thư viện mẫu:** 13 mẫu. Khu "Tìm video mẫu" lọc theo ba nhóm như trang công ty mẹ: mục đích (8 loại video của phiếu), ngành (13 ngành) và phong cách (Video bằng AI, Quay thực tế, Hoạt hình, Infographic); ngành và phong cách chỉ hiện mục có mẫu, kèm số mẫu; loại chưa có mẫu thì mời điền phiếu đúng loại đó. Mỗi thẻ mẫu có nhãn loại video, ngành, phong cách. Khung lọc gọn (số video phù hợp và "Xóa bộ lọc" ở dòng tiêu đề; trên điện thoại 8 loại video là một hàng lướt ngang); khi đang lọc, kết quả hiện thành thẻ ngang (ảnh nhỏ bên trái; mã, tên, nhãn, kiểu video, "Xem video", "Tư vấn kiểu này" bên phải) để vừa chọn là thấy ngay thông tin. Bấm ảnh mở khung xem video có tiếng, lướt qua các mẫu đang lọc, có nút "Nhận báo giá làm video như mẫu này".
- **Ba câu hỏi gợi ý loại video** (nút "Trả lời 3 câu" trên thư viện mẫu): mục đích, ngành, phong cách → gợi ý loại video, tối đa 4 video mẫu gần nhất, nút "Điền phiếu <loại>" mở `/phieu/<loại>?phong=<phong cách>` (phiếu điền sẵn câu "cách làm video"; "Chưa biết" thì chọn sẵn "Nhờ chúng tôi tư vấn") và nút lọc thư viện theo loại đó.
- **Chân trang:** biểu tượng Facebook của công ty (https://www.facebook.com/bproductionsdanang), mở thẻ mới.
- **Tư vấn nhanh:** chỉ cần tên sản phẩm và số điện thoại, chọn Zalo hoặc gọi điện, đánh dấu đồng ý. Gửi xong có thể trả lời thêm (tên, thời hạn, ngân sách, nơi đăng), không bắt buộc, trong 24 giờ.
- **Phiếu chi tiết theo loại video:** bước đầu khách chọn 1 trong 8 loại như trang công ty mẹ (Video doanh nghiệp, Video tuyển dụng, Sản phẩm, dịch vụ, Video mạng xã hội, Giáo dục, tuyển sinh, Video đào tạo nhân viên, Sự kiện, Khác); mỗi loại một bộ 20–23 câu, số câu đánh lại từ 1 theo bộ. Cả 8 loại hỏi về logo và thương hiệu trong video (vị trí logo, tên ghi trong video, slogan, màu; có ô gửi tệp logo riêng) và về nhạc nền; loại "Sản phẩm, dịch vụ" và "Video mạng xã hội" hỏi thêm điểm mạnh cần thể hiện và điều chứng minh chất lượng. Câu về buổi quay (địa điểm, số ngày, diễn viên, flycam) chỉ hiện khi khách chọn "Quay thực tế". Loại "Sản phẩm, dịch vụ" giữ 20 câu cũ và thêm 3 câu mới, phiếu cũ vẫn mở và xuất đúng. Lưu nháp sau khi khách đồng ý, Back/Forward của trình duyệt dùng được, khôi phục khi tải lại hoặc mất mạng, gửi kèm tối đa 3 ảnh và 1 tệp logo (logo giữ nguyên nền trong suốt, không bị thu nhỏ).
- Giới thiệu B PRODUCTIONS, Góc chia sẻ gồm đường dẫn blog công ty và một bài đọc thêm.
- **Trang điền phiếu riêng và mã QR:** `/phieu` (mã QR chung: khách chọn loại video ở bước đầu) và `/phieu/<loại>` (vào thẳng bộ câu hỏi của loại đó). Trang chỉ có logo, nút đổi ngôn ngữ, khung đồng ý lưu nháp ngay trên trang (không phải hộp nổi), phiếu và lời cảm ơn; không tải ảnh mẫu, video hay phần nào của trang chủ (máy yếu tải khoảng 213 KB). Có phiếu dở cùng loại thì mở tiếp ngay. Nguồn ghi "link-phieu". Mã QR: `/ma-qr.svg`, `/ma-qr.png` (thêm `?tai=1` để tải về, `?loai=<loại>` cho mã riêng một loại), tự theo tên miền đang mở.
- **Gửi link phiếu cho người khác:** nút "Gửi link phiếu này cho người khác" dưới phiếu (điện thoại mở bảng chia sẻ, máy tính chép link) cho link ngắn `/phieu/<loại>`; người nhận điền phiếu mới của riêng họ (không thấy câu trả lời của người gửi). Phiếu gửi về cùng danh sách và Excel.
- **Gộp yêu cầu:** khách gửi tư vấn nhanh rồi gửi phiếu chi tiết với cùng số điện thoại thì hai yêu cầu thành một.
- **Nguồn khách:** đọc `?nguon=tiktok|facebook|zalo` hoặc `utm_source`.
- **Xem lại thông tin trên link riêng** (`/xac-nhan/<mã>`, nhân viên tạo và gửi cho khách): trang chỉ có logo, danh sách câu hỏi kèm câu trả lời của chính khách, phần “B PRODUCTIONS ghi thêm” và “Chúng tôi cần hỏi thêm” do nhân viên ghi, rồi hai lựa chọn “Thông tin đã đúng” hoặc “Có điều cần sửa” (phải ghi điều cần sửa). Mỗi link trả lời một lần, dùng được 14 ngày; mở lại thì thấy câu trả lời đã gửi. Link hết hạn, bị thu hồi hoặc phiếu đã xóa thì báo “Link không còn hiệu lực”. Trang không lưu đệm, không cho máy tìm kiếm lưu, không gửi địa chỉ có mã sang trang khác. Chỉ có tiếng Việt.

### Phía nhân viên

- Đăng nhập bằng mật khẩu chung (`ADMIN_PASSWORD`).
- Danh sách yêu cầu có tìm kiếm, lọc trạng thái và loại video, phân trang, xem chi tiết và ảnh.
- **Đánh dấu đã liên hệ** phải xác nhận ngay trong phiếu: ghi tên người liên hệ (trang nhớ tên trên máy đó) và ghi chú không bắt buộc; bỏ đánh dấu cũng hỏi lại, có ô lý do. Mỗi phiếu có **Lịch sử**: khách gửi phiếu, đánh dấu, bỏ đánh dấu, xóa, khôi phục (lúc nào, ai làm, ghi chú). Trang nhân viên dùng mật khẩu chung nên "ai làm" là tên nhân viên tự ghi.
- **Thùng rác:** xóa phiếu (một phiếu, phiếu đã chọn, hay hết phiếu đang lọc) là chuyển vào thùng rác cùng ảnh, khôi phục được trong 30 ngày rồi tự xóa hẳn. Nút "Thùng rác (n)" cạnh bộ lọc; trong thùng rác có "Khôi phục phiếu đã chọn", "Xóa vĩnh viễn" (cho khách yêu cầu xóa thông tin; có nút tải Excel trước). Khách không mở, không sửa được phiếu đang nằm trong thùng rác.
- Tích chọn nhiều phiếu (giữ khi chuyển trang). Ô **"Chọn tất cả n phiếu"** chọn mọi phiếu khớp bộ lọc, ở mọi trang, ngay lần bấm đầu (tối đa 1000 mỗi lần); bỏ tích là bỏ chọn hết. Rồi tải Excel, xóa, hoặc khôi phục các phiếu đã chọn. Làm theo bộ lọc chỉ chạy khi số phiếu trên máy chủ đúng bằng số nhân viên đang thấy.
- Khung "Mã QR điền phiếu": ảnh mã QR có logo B PRODUCTIONS ở giữa và dòng chữ "Phiếu câu hỏi làm video" bên dưới, theo tên miền đang mở trang nhân viên (đổi tên miền thì mã tự đổi theo); nút "Tải ảnh gửi Zalo" (1080 × 1350) và "Tải ảnh để in" (2480 × 3100, 300 dpi); link `/phieu` có nút chép; 8 link riêng từng loại video, mỗi loại có ảnh mã QR riêng. Khách quét mã được ghi nguồn "ma-qr".
- Thẻ **Video mẫu**: thêm video mẫu bằng link YouTube và ảnh bìa dọc (máy chủ cắt giữa về khổ 9:16 và làm đủ các cỡ ảnh trang dùng); sửa tên, loại video, ngành, phong cách (chọn trong danh sách, là các nhóm khách lọc ở trang chủ), kiểu chi tiết, cách hiện trên thẻ, ảnh bìa, số liệu bài đăng thật; đổi thứ tự; ẩn khỏi trang khách và hiện lại (không xóa hẳn, vì phiếu cũ và Excel còn nhắc mã mẫu). Video đang là lựa chọn ở câu chọn kiểu video của phiếu không ẩn được; trang khách cần ít nhất 3 video đang hiện. Bấm "Lưu và áp dụng" thì trang khách đổi theo trong khoảng 5 phút (CDN giữ trang 5 phút rồi làm mới ngầm).
- Thẻ **Bộ câu hỏi**: xem câu hỏi của từng loại video và sửa ngay trên trang: chữ câu hỏi, gợi ý, tên ô, chữ mẫu trong ô, các lựa chọn (thêm, bớt, đổi tên), bắt buộc hay không, ô cho khách tự ghi, số lựa chọn tối đa; thêm câu mới (chọn một, chọn nhiều, chữ ngắn, đoạn văn) hoặc câu có sẵn trong kho vào một phần; bỏ câu khỏi một loại; đổi thứ tự câu trong cùng phần; đổi tên và mô tả loại video. Bấm "Lưu và áp dụng" là khách thấy ngay; mỗi lần lưu có ghi chú và nằm trong lịch sử (30 bản gần nhất), khôi phục được bản cũ hoặc bản gốc. Ai đăng nhập trang nhân viên cũng sửa được. Chỉ sửa tiếng Việt: câu sửa chữ hoặc câu mới hiện bằng tiếng Việt cả ở trang tiếng Nhật và tiếng Anh.
- **Hồ sơ thông tin** (trong từng phiếu đã gửi, nút “Mở hồ sơ”): mọi câu của phiếu kèm câu trả lời và tình trạng **Chưa xác nhận / Đã xác nhận / Cần hỏi lại**. Nhân viên bấm Xác nhận từng câu (kèm ghi chú bổ sung nếu muốn), hoặc “Xác nhận n câu đã trả lời” một lượt; “Cần hỏi lại” phải ghi điều cần hỏi. Câu bắt buộc khách chưa trả lời (ví dụ yêu cầu tư vấn nhanh) chỉ xác nhận được khi nhân viên ghi câu trả lời đã hỏi được. Mỗi lần đổi là một **phiên bản** mới; hai máy cùng sửa thì máy sau được báo tải lại (không ghi đè). Trang nhớ tên nhân viên trên máy đó.
- **Cổng duyệt 01:** “Gửi duyệt” chỉ bấm được khi mọi câu bắt buộc đã xác nhận, không còn câu cần hỏi lại và khách không báo cần sửa. Lúc gửi, máy chủ **chốt một bản không đổi**: JSON chuẩn tắc kèm mã băm SHA-256 (gồm câu trả lời, xác nhận, mã băm từng ảnh khách gửi). Người phụ trách chọn **Duyệt**, **Yêu cầu sửa** (phải ghi lý do) hoặc **Từ chối** (phải ghi lý do); quyết định chỉ nhận khi đúng bản đang chờ và đúng mã băm, và chỉ được thêm, không sửa. Sửa xác nhận sau khi gửi duyệt hoặc sau khi duyệt, hay khách trả lời thêm, thì hồ sơ trở lại **Đang soạn** và bản đã chốt thành **bản cũ** (vẫn tải được, có nhãn HISTORICAL). Đặt `APPROVER_PASSWORD` thì quyết định cần thêm **mã duyệt**.
- **Thư mục giai đoạn 01 (ZIP):** đúng cấu trúc `01_TIEP_NHAN_VA_FOLDER_THONG_TIN` của bộ thư mục mẫu 8 giai đoạn: `INPUT/FILE_GOC_CUA_KHACH/` (ảnh gốc), `WORK/01_BANG_TRA_LOI.md`, `OUTPUT/FOLDER_THONG_TIN/00…09` (thông tin dự án, câu trả lời đã xác nhận, brief theo khuôn 17 mục, ma trận video bàn giao, tài nguyên và quyền, điều còn thiếu, tiêu chí đúng sai, nguồn và phản hồi, phiếu duyệt) cùng `manifest.json`, `REVIEW/`, `APPROVAL/decision.json`, `SNAPSHOT/snapshot.json` + `.sha256`, `stage_manifest.json` và `MANIFEST.json` ghi SHA-256 từng tệp. Tải được bản nháp (nhãn BẢN NHÁP), bản đang chờ, bản đã duyệt và từng bản cũ. Nội dung lấy thẳng từ câu trả lời và ghi chú, **không dùng AI, không tự suy diễn**; mã phiếu (chìa khóa của khách) không nằm trong gói, gói dùng mã hồ sơ `HS-…`.
- **Link cho khách xem lại:** trong hồ sơ, “Tạo link cho khách xem lại” cho một link riêng để chép gửi khách; trả lời của khách (đúng / cần sửa kèm nội dung) hiện ngay trong hồ sơ và Lịch sử. Khách báo cần sửa thì chưa gửi duyệt, chưa duyệt được cho tới khi hồ sơ được sửa. Tạo link mới thì link cũ hết hiệu lực; có nút “Thu hồi link”. Không bắt buộc: vẫn xác nhận với khách qua điện thoại, Zalo được.
- Danh sách phiếu có nhãn “Hồ sơ: …” trên từng phiếu đã gửi, bộ lọc **Hồ sơ thông tin** (Chưa lập, Đang soạn, Chờ duyệt, Đã duyệt, Cần sửa, Từ chối) và dòng tổng số hồ sơ theo trạng thái (bấm để lọc). Xuất Excel, chọn tất cả, xóa theo bộ lọc đều theo được bộ lọc này. Lịch sử phiếu ghi thêm: gửi duyệt, duyệt, yêu cầu sửa, từ chối, tạo/thu hồi link, khách xác nhận, khách báo cần sửa.
- Thống kê lượt mở trang, phiếu bắt đầu/gửi, khách dừng ở phần nào, theo nguồn.
- Xuất Excel toàn bộ yêu cầu, hoặc chỉ phiếu đã chọn / đang lọc (gồm cột "Loại video", "Loại yêu cầu" và "Mẫu tham khảo"). Trang từng khách theo khuôn 17 mục lấy câu trả lời của mọi loại video (buổi quay, khung hình, sự kiện, tuyển dụng…). **Ảnh khách gửi nằm ngay trong trang của khách** (mục "ẢNH KHÁCH GỬI", ảnh thu nhỏ tối đa 380 × 300, xem được khi gửi file cho người khác); bấm tên ảnh để mở ảnh gốc (cần đăng nhập trang nhân viên). Tổng ảnh trong một file giữ dưới 3 MB vì Vercel trả tối đa 4,5 MB mỗi lần; quá mức thì ảnh còn lại chỉ có link.

## 3. Nhận diện và giao diện

Giao diện theo nhận diện của công ty mẹ B PRODUCTIONS. Nguồn và quyết định chi tiết ở [BRAND_SOURCES.md](BRAND_SOURCES.md).

### Màu

Một hệ màu cho cả trang. **Màu chính lấy từ màn hình đầu**: giấy trắng, đá ấm, mực than. **Màu phụ lấy từ logo**: đen tuyền và họa tiết mã vạch. Màu sắc còn lại chỉ đến từ chính video và ảnh mẫu.

| Vai trò | Biến CSS | Mã | Dùng cho |
|---|---|---|---|
| Giấy | `--bp-giay` | `#ffffff` | Nền chính, thẻ form |
| Đá 1 | `--bp-da-1` | `#f5f3ef` | Phần "Về B Productions", nút phụ khi rê chuột |
| Đá 2 | `--bp-da-2` | `#ebe7e1` | Đường kẻ, nhãn mã mẫu |
| Đá 3 | `--bp-da-3` | `#dad6cf` | Cuối dải nền màn hình đầu |
| Mực than | `--bp-muc` | `#202224` | Chữ, nút chính, dải thư viện mẫu, dải tư vấn |
| Mực nhạt | `--bp-muc-2` / `--bp-muc-3` | `#505255` / `#6b6d70` | Chữ mô tả, chú thích |
| Logo | `--bp-logo` | `#111111` | Cột "B Productions làm", chân trang, khung điện thoại, thanh tiến độ |
| Báo lỗi | `--do` | `#b3261e` | Chỉ dùng cho lỗi |

Nhịp các phần: màn hình đầu (giấy → đá) · thư viện (mực than) · về B Productions (đá) · tư vấn (mực than) · Góc chia sẻ (giấy) · chân trang (đen logo).

### Logo và điểm nhấn

- Logo gốc của công ty: `web/logo-b-productions.png` (ở đầu trang chính, chính sách, nhân viên); logo **luôn giữ chữ đen gốc**, không đảo màu: ở chân trang nền tối, logo đặt trên một ô trắng; ở phần "Về B Productions", logo nằm trên thẻ nền giấy trắng. Favicon: `web/bieu-tuong.png`.
- **Họa tiết mã vạch** đo đúng từ logo gốc (biến `--bp-ma-vach`): 11 vạch cách đều, dày dần từ trái sang phải, khung tỉ lệ 365 : 205. Đây là điểm nhấn xuyên suốt: dưới tiêu đề lớn (kèm vạch quét) và phía trên tiêu đề mỗi phần. Bốn góc khung ngắm máy quay ôm tiêu đề màn hình đầu và thẻ logo ở phần "Về B Productions".
- Chữ: Inter và Inter Display (tệp cục bộ trong `web/fonts/`, giấy phép OFL).

### Hiệu ứng

Một nhịp chung, vừa phải:

| Ở đâu | Hiệu ứng |
|---|---|
| Màn hình đầu (một lần khi tải) | Ba dòng tiêu đề trồi lên lần lượt; vạch mã vạch vẽ ra; mô tả và nút hiện lên; hai điện thoại bên xòe ra từ máy giữa |
| Mỗi phần khi cuộn tới (một lần) | Phần mờ → rõ, trồi lên 22 px; vạch mã vạch trên tiêu đề vẽ ra; thẻ và dòng bên trong nối đuôi nhau |
| Rê chuột | Thẻ mẫu và bài đọc nhấc lên; mũi tên trong nút nhích |
| Liên tục | Tường poster ở màn hình đầu trôi chậm; điện thoại tự chuyển mẫu |

Khách bật **giảm chuyển động** thì mọi hiệu ứng tắt, nội dung hiện đầy đủ ngay. Nút "Dừng chuyển động" dưới điện thoại dừng tường poster và việc tự chuyển mẫu. Tường poster cũng dừng khi khách rê chuột lên điện thoại, mở hộp thoại, chuyển tab hoặc bật tiết kiệm dữ liệu.

### Thứ tự lớp CSS

| Trang | Thứ tự nạp |
|---|---|
| Trang chủ `/`, chính sách `/chinh-sach` | `style.css` → `brand.css` → `desktop.css` → `can-doi.css` |
| Nhân viên `/nhan-vien` | `style.css` → `brand.css` → `nhan-vien.css` → `can-doi.css` |

- `style.css`: cấu trúc, bố cục và mọi thành phần (tích lũy qua các bản).
- `brand.css`: nhận diện công ty mẹ, chỉ áp dụng trên `body.parent-brand`.
- `desktop.css`: bố cục màn hình rộng cho khung xem video, phiếu, chính sách.
- `nhan-vien.css`: riêng trang nhân viên.
- `can-doi.css`: bảng màu thống nhất, họa tiết logo và hiệu ứng; luôn nạp sau cùng.

Muốn đổi màu, chỉ sửa các biến `--bp-*` ở đầu `web/can-doi.css`.

## 4. Cấu trúc thư mục

```
web-b-productions/
├── app.py                  # Điểm vào cho Vercel (import app từ may_chu)
├── may_chu.py              # Máy chủ Starlette: trang, API, lưu trữ, Excel, hồ sơ thông tin
├── ho_so.py                # Hồ sơ thông tin và cổng duyệt 01: phần tính toán thuần (trạng thái, bản chốt, mã băm, gói ZIP)
├── cau_hoi.json            # Kho câu hỏi và 8 bộ câu hỏi theo loại video
├── mau.json                # 13 video mẫu (mã, tên, ngành, kiểu, YouTube, số liệu)
├── danh_gia.json           # Đánh giá thật của khách (đang trống → phần đánh giá ẩn)
├── requirements.txt        # Thư viện chạy
├── requirements-test.txt   # Thư viện kiểm thử
├── render.yaml             # Cấu hình Render (cách triển khai thay thế)
├── CHAY-WEB.bat            # Chạy nhanh trên Windows
├── .env.example            # Mẫu cấu hình; CHAY-WEB.bat tự chép thành .env
├── BRAND_SOURCES.md        # Nguồn và quyết định nhận diện
├── KIEM_TRA_GIAO_DIEN.md   # Kết quả kiểm tra giao diện
├── cong-cu/
│   ├── dong_goi.py         # Nén JS/CSS vào web/da-nen/ (chạy lại sau mỗi lần sửa CSS hoặc JS)
│   └── tao_ma_qr_in.py     # Ảnh mã QR có logo và chữ bên dưới, để in hoặc gửi khách
├── ma_qr.py                # Tạo mã QR (mức sửa lỗi M, hoặc H khi có logo), không cần thư viện ngoài
├── the_qr.py               # Ảnh mã QR có logo và chữ bên dưới (dùng cho /ma-qr.png và cong-cu/tao_ma_qr_in.py)
├── tests/
│   ├── test_regressions.py # 58 kiểm thử máy chủ
│   ├── test_ho_so.py       # 30 kiểm thử hồ sơ thông tin, cổng duyệt 01, gói ZIP, link khách xem lại
│   ├── browser_ho_so.py    # Hồ sơ, gửi duyệt, quyết định, tải ZIP, link khách xem lại (trình duyệt)
│   ├── browser_history.py  # Kiểm thử Back/Forward bằng Chromium
│   ├── browser_loai_video.py  # Trang điền phiếu riêng, loại video, trang nhân viên
│   ├── browser_sua_cau_hoi.py # Thẻ Bộ câu hỏi ở trang nhân viên
│   ├── browser_video_mau.py   # Thẻ Video mẫu ở trang nhân viên
│   ├── browser_tim_mau.py     # Bộ lọc thư viện mẫu, ba câu hỏi gợi ý loại video
│   └── browser_nhan_vien.py   # Chọn tất cả, xác nhận và lịch sử liên hệ, thùng rác
└── web/
    ├── index.html          # Trang khách
    ├── chinh-sach.html     # Cách dùng thông tin
    ├── nhan-vien.html/.js  # Trang nhân viên
    ├── ho-so.js            # Hồ sơ thông tin và cổng duyệt 01 trong từng phiếu ở trang nhân viên
    ├── xem-lai.html/.js/.css  # Trang khách xem lại thông tin (/xac-nhan/<mã>)
    ├── sua-cau-hoi.js      # Thẻ Bộ câu hỏi ở trang nhân viên
    ├── sua-video-mau.js    # Thẻ Video mẫu ở trang nhân viên
    ├── app.js              # Toàn bộ tương tác phía khách
    ├── ngon-ngu.js         # Đổi ngôn ngữ Việt / Nhật / Anh (nhỏ, tải mọi lần)
    ├── tu-dien.js          # Từ điển Nhật, Anh: chỉ tải khi khách chọn hai thứ tiếng này (ngon-ngu.js, tu-dien.js do /tmp/i18n/tao.py sinh)
    ├── da-nen/             # Bản nén do cong-cu/dong_goi.py tạo: app.js, ngon-ngu.js, tu-dien.js, goi.css (đã bỏ quy tắc của lớp không còn dùng), dau.css (CSS màn hình đầu)
    ├── style.css, brand.css, desktop.css, can-doi.css, nhan-vien.css
    ├── logo-b-productions.png/.webp, bieu-tuong.png
    ├── ma-vach.svg            # Mã vạch đo từ logo, dùng làm họa tiết điểm nhấn
    ├── fonts/              # Inter, Inter Display (OFL)
    ├── anh-mau/            # Ảnh bìa mẫu (và nho/ bản nhỏ .webp)
    └── video-mau/          # Đặt video gốc .mp4/.webm của studio vào đây
```

## 5. Kiến trúc kỹ thuật

- **Máy chủ:** Python 3.12, Starlette, Uvicorn. Một tiến trình phục vụ cả trang tĩnh lẫn API.
- **Lưu trữ:** SQLite trong `du-lieu/` khi chạy trên máy; PostgreSQL (Neon) khi có `DATABASE_URL`. Bảng và chỉ mục tự tạo khi khởi động; mã nâng cấp không xóa dữ liệu cũ.
- **Phía khách:** HTML, CSS, JavaScript thuần, không thư viện, không bước build.
- **Video:** YouTube nhúng (`youtube-nocookie.com`); đặt tệp vào `web/video-mau/` để phát tại chỗ.
- **Bảo mật:** Content-Security-Policy (thêm `object-src 'none'`), `Permissions-Policy` tắt camera, micro, vị trí, thanh toán…, `Cross-Origin-Opener-Policy`, `X-Robots-Tag: noindex` cho trang nhân viên và API, HSTS (Vercel tự thêm; chỗ khác máy chủ thêm khi chạy HTTPS). Cookie đăng nhập: `HttpOnly`, `SameSite=Strict`, `Secure` và tên `__Host-nv` khi chạy HTTPS (tự bật trên Vercel/Render), ký bằng `SECRET_KEY` kèm dấu vân tay của `ADMIN_PASSWORD` nên **đổi mật khẩu là mọi máy bị đăng xuất**. Yêu cầu đổi dữ liệu ở `/api/nhan-vien/*` phải đến từ chính trang (kiểm `Origin`, `Sec-Fetch-Site`; chặn CSRF). **Chặn đoán mật khẩu** đếm trong cơ sở dữ liệu (đúng cả khi Vercel chạy nhiều bản máy chủ): 8 lần sai mỗi 15 phút từ một địa chỉ thì chặn địa chỉ đó; 100 lần sai mỗi 15 phút trên toàn trang thì tạm khóa đăng nhập 15 phút (máy đang đăng nhập vẫn dùng được); mỗi lần sai chờ thêm 0,4 giây. Nhật ký đăng nhập giữ 90 ngày (bảng `dang_nhap`: giờ, đúng/sai, thiết bị, địa chỉ rút gọn). Thẻ **Bảo mật** ở trang nhân viên hiện tình trạng các cài đặt và 15 lần đăng nhập gần nhất. Còn lại như trước: giới hạn tần suất gửi, chống gửi trùng, ô bẫy chống bot, ảnh tải lên được giải mã và tạo lại, chống công thức Excel.
- **Bộ nhớ đệm:** trang công khai: CDN của Vercel giữ 5 phút rồi làm mới ngầm (`s-maxage=300, stale-while-revalidate`), khách không phải chờ máy chủ; tệp tĩnh có `s-maxage` dài hơn, tệp có `?v=` giữ một năm.

### Hồ sơ thông tin và cổng duyệt 01

- **Bảng:** `ho_so` (mỗi phiếu một dòng: phiên bản, trạng thái, việc xác nhận từng câu), `ban_chot` (mỗi lần gửi duyệt một bản không đổi: JSON chuẩn tắc, mã băm), `quyet_dinh` (duyệt, yêu cầu sửa, từ chối; chỉ thêm), `link_khach` (link khách xem lại và câu trả lời của khách). Xóa vĩnh viễn phiếu thì xóa cả bốn.
- **Trạng thái** tính lại mỗi lần đọc (`ho_so.trang_thai`): Đang soạn → Chờ duyệt → Đã duyệt / Cần sửa / Từ chối. Bản chốt ghi “dấu vân tay” của nội dung (câu trả lời, ảnh, xác nhận); nội dung hiện tại khác dấu đó thì hồ sơ trở lại Đang soạn và bản chốt thành bản cũ. Sửa chữ câu hỏi ở thẻ Bộ câu hỏi không làm bản đã duyệt thành bản cũ.
- **Không đổi được bản đã chốt:** không có địa chỉ nào sửa hay xóa riêng `ban_chot`, `quyet_dinh`; lúc quyết định và lúc xuất, máy chủ băm lại nội dung và từ chối nếu không khớp.
- **Ai làm:** trang nhân viên dùng mật khẩu chung nên tên người xác nhận, người duyệt là tên tự ghi. `APPROVER_PASSWORD` tách quyền quyết định ở cổng duyệt cho người biết mã duyệt (sai 8 lần trong 15 phút thì chặn).
- **Phạm vi:** chỉ Chặng A (giai đoạn 01). Giai đoạn 02–08 (kịch bản, style, keyframe, clip, dựng, QA, bàn giao) không nằm trong web này; gói ZIP là đầu vào cho các giai đoạn đó.

### Hiệu năng cho máy yếu

- **Nhận biết máy yếu** (`app.js`, biến `mayYeu`, lớp `html.may-yeu`): RAM từ 4 GB trở xuống, CPU từ 4 nhân trở xuống, hoặc bật tiết kiệm dữ liệu. Khi đó: tường ảnh nền đứng yên, không làm mờ nền (`backdrop-filter`), tiêu đề thư viện không dùng làm mờ khi lấy nét, không có ánh kim và vạch quét lặp, ảnh mẫu không trôi kiểu Ken Burns, không có tim/bình luận bay lên, không nghiêng 3D theo chuột, và **không tự tải trình phát YouTube**, ở cả điện thoại đầu trang lẫn thẻ thư viện: khách bấm vào thì video mới tải và phát. Điện thoại đổi mẫu thưa hơn (6,5 giây thay vì 4 giây), không có thanh đếm giờ, sóng âm và con trỏ chữ đứng yên.
- **Mọi máy:** tường ảnh nền chỉ dựng cho loại màn hình đang xem (máy tính cột dọc, điện thoại hàng ngang), tự dựng lại khi đổi khổ qua 760px; số ảnh lặp vừa đủ cho vòng trôi liền mạch; bỏ lớp tường thứ hai chỉ để vẽ viền, bỏ bộ lọc màu và bóng đổ trên tường. Phần nào khuất khỏi màn hình thì dừng mọi hiệu ứng CSS bên trong (lớp `.khuat`); các phần phía dưới dùng `content-visibility: auto`.
- **Tải về nhẹ hơn (25/11/2026):** phông chữ WOFF2 (4 kiểu 129 → 105 KB; WOFF giữ làm dự phòng và để vẽ ảnh mã QR); từ điển Nhật, Anh tách ra `tu-dien.js`, khách đọc tiếng Việt không tải (mã JS 57 → 29 KB khi nén); `dong_goi.py` bỏ 249 quy tắc CSS của lớp không còn xuất hiện trong mã nguồn (CSS gộp 40,8 → 37,4 KB khi nén); logo phần "Về B PRODUCTIONS" và ảnh quy trình chỉ tải khi cách màn hình dưới 600px (`data-src`, `taiKhiGan` trong `app.js`). Đã thử hoãn cả ảnh dải thẻ thư viện (đỡ thêm khoảng 150 KB trên điện thoại) nhưng bỏ: trên mạng 3G, thẻ chưa có ảnh làm trình duyệt vẽ lại liên tục, CPU khi đứng yên của điện thoại yếu tăng 0,8% → 4,4%.
- **Tải về nhẹ hơn:** ảnh mẫu dùng WebP 360×640 (13 ảnh từ 464KB còn 205KB, JPG giữ làm dự phòng); logo dùng `logo-b-productions.webp` 560px (8,7KB thay vì PNG 54KB); máy yếu không tải ảnh bìa YouTube độ nét cao.
- **Lưu đệm:** máy chủ gắn mã phiên bản (băm nội dung) vào đường dẫn CSS, JS, logo trong trang (`/style.css?v=…`, hàm `gan_phien_ban` trong `may_chu.py`); tệp có mã được giữ 1 năm (`immutable`), tệp đổi thì mã đổi. Phông chữ và ảnh mẫu giữ 30 ngày như trước.
- **Số đo** (Chromium, CPU chậm 4 lần): máy yếu từ 17 lên 60 khung/giây khi cuộn trên máy tính, 0 khung giật; số phần tử trên trang từ 1.728 còn khoảng 850–980; ảnh từ 160 còn 62–84. Máy mạnh từ 17 lên 43 khung/giây (máy tính), 46 lên 58 (điện thoại).
- **Số đo khắc nghiệt** (CPU chậm 6 lần, RAM 2 GB, mạng 3G, `/tmp/v4/may-yeu.py`): điện thoại yếu hiện nội dung chính sau 1,4 giây, tải về 448KB, bộ nhớ trang 1 MB, cuộn 51 khung/giây với 3 lần giật (trước là 44 và 13); CPU khi đứng yên ở đầu trang trung bình khoảng 7% (trước là 21–24%), ở cuối trang gần 0%.

## 6. Chạy trên máy

### Windows

1. Cài Python 3.12, bấm đúp `CHAY-WEB.bat`. Lần đầu cần mạng để cài thư viện.
2. Mở `.env`, đặt `ADMIN_PASSWORD` và `SECRET_KEY` (chuỗi ngẫu nhiên dài). `STUDIO_CONTACT` đã có sẵn 0938248891.
3. Chạy lại `CHAY-WEB.bat`. Trang khách: http://localhost:8000 · Nhân viên: http://localhost:8000/nhan-vien

### Dòng lệnh

```bash
python -m venv .venv
# Kích hoạt môi trường theo hệ điều hành, rồi:
python -m pip install -r requirements.txt
python -m uvicorn may_chu:app --host 127.0.0.1 --port 8000
```

## 7. Cấu hình

| Biến | Bắt buộc | Mục đích |
|---|---|---|
| `ADMIN_PASSWORD` | Có | Mật khẩu trang nhân viên |
| `SECRET_KEY` | Có (khi triển khai) | Ký phiên đăng nhập; dùng giá trị cố định, ngẫu nhiên, dài |
| `DATABASE_URL` | Có trên Vercel/Render | Chuỗi kết nối PostgreSQL. Để trống khi chạy trên máy (SQLite) |
| `STUDIO_CONTACT` | Không | Số điện thoại/email hiển thị; mặc định `0938248891`, số điện thoại có nút bấm gọi |
| `ZALO_LINK` | Không | Liên kết Zalo thật của studio |
| `REPLY_WITHIN` | Không | Thời gian phản hồi hiển thị; mặc định "một ngày làm việc" |
| `STUDIO_NAME` | Không | Tên studio trong nội dung; mặc định "B PRODUCTIONS" (in hoa như logo) |
| `DATA_DIR` | Không | Thư mục dữ liệu SQLite và ảnh; mặc định `du-lieu/` |
| `APPROVER_PASSWORD` | Không | Mã duyệt riêng cho người phụ trách. Đặt thì Duyệt / Yêu cầu sửa / Từ chối ở cổng duyệt 01 phải nhập đúng mã này; để trống thì ai đăng nhập trang nhân viên cũng quyết định được |
| `XUONG_URL`, `XUONG_TOKEN` | Không | Nối với Xưởng Dựng Phim: địa chỉ Xưởng (ví dụ `https://xuong.example.com`) và khoá trùng `XDP_INTAKE_TOKEN` bên Xưởng. Đặt đủ hai biến thì hồ sơ đã duyệt ở cổng 01 có nút **Gửi sang Xưởng**: gửi đúng gói ZIP giai đoạn 01, Xưởng mở dự án `bp-<mã hồ sơ>-v<phiên bản>` với brief 17 mục và ảnh khách gửi |
| `COOKIE_SECURE`, `TRUST_PROXY` | Khi chạy HTTPS sau proxy khác Vercel/Render | Trên Vercel/Render tự bật (máy chủ nhận ra biến `VERCEL`, `RENDER`), không cần đặt |

Máy chủ từ chối khởi động trên Vercel hoặc Render nếu thiếu `DATABASE_URL` PostgreSQL, vì ổ đĩa ở đó không giữ dữ liệu.

## 8. Nội dung: mẫu, câu hỏi, đánh giá, số liệu

| Muốn đổi | Sửa ở đâu |
|---|---|
| Danh sách video mẫu | `mau.json`: `ma`, `ten`, `loai` (mã loại video trong `cau_hoi.json`), `nhom` (ngành, một trong `NGANH` của `may_chu.py`), `phong_cach` (một trong `PHONG_CACH`, trùng lựa chọn câu 27), `kieu` (kiểu chi tiết, hiện dưới điện thoại mẫu), `id` (YouTube), `hien` (`"video"` để tự phát thử trong thư viện). **Khi nhân viên đã sửa video mẫu trên trang**, danh sách nằm trong bảng `mau_video` (mỗi lần lưu một dòng) và được dùng thay `mau.json`; mẫu mới thêm vào `mau.json` sau đó vẫn tự hiện ở cuối, còn sửa mẫu đã có trong `mau.json` thì sửa ở thẻ Video mẫu. Mẫu ẩn có `"an": true`. Ảnh bìa nhân viên tải lên nằm trong bảng `anh_mau` (bốn cỡ: 360 × 640 WebP, 270 × 480, 180 × 320, 360 × 640 JPG), mẫu ghi `"anh_moi": "<bản>"` và trang lấy ảnh ở `/anh-mau-tai/<mã>/<bản>/…` (đường dẫn đổi theo mỗi lần tải nên trình duyệt giữ ảnh lâu được) |
| Ba mẫu nổi bật, mẫu đầu tiên trên điện thoại | `web/app.js` → `maNoiBat` (mẫu đầu danh sách cũng đứng đầu thư viện) |
| Ảnh bìa nét hơn | Thêm `"anh_bia": "/anh-mau/<mã>-hd.webp"` vào mẫu; nên dùng ảnh dọc 9:16 |
| Video phát tại chỗ (có tiếng cả trên iPhone) | Đặt `web/video-mau/<mã>.mp4` hoặc `.webm` (xem `DOC-TOI.txt`) |
| Câu hỏi phiếu chi tiết | `cau_hoi.json`: `cau_hoi` là kho câu chung, mỗi câu một số `so` riêng (khóa câu trả lời là `<so>.<trường>`); `loai` là 8 loại video, mỗi loại liệt kê số câu theo thứ tự hiện; `nhom` là thứ tự các phần. `hien_khi` cho câu chỉ hiện khi câu khác có lựa chọn cần; `anh_nhan` đổi nhãn ô gửi ảnh. Không đổi số câu đã dùng để dữ liệu cũ vẫn đọc được; thêm câu mới thì thêm bản dịch tiếng Nhật, tiếng Anh vào từ điển trong `web/ngon-ngu.js` (khóa là câu tiếng Việt) rồi chạy `cong-cu/dong_goi.py`. **Khi nhân viên đã sửa câu hỏi trên trang**, bản sửa nằm trong bảng `bo_cau_hoi` của cơ sở dữ liệu và được dùng thay `cau_hoi.json`: sửa `cau_hoi.json` rồi triển khai thì phải bấm "Khôi phục bản gốc" ở thẻ Bộ câu hỏi mới có hiệu lực (câu nhân viên thêm vẫn giữ trong kho để đọc phiếu cũ). Câu thêm trong `cau_hoi.json` đánh số dưới 1000; câu nhân viên thêm đánh số từ 1001 nên không trùng. Máy chủ không cho: xóa câu khỏi kho (chỉ bỏ khỏi loại), đổi mã hay kiểu ô của câu đã có, bỏ câu liên hệ (19) khỏi loại nào, bỏ các câu 1, 2, 4, 7, 11, 17, 18 khỏi loại "Sản phẩm, dịch vụ" (tư vấn nhanh và chọn mẫu dùng), sửa lựa chọn câu 11 (gắn video mẫu) và cách liên hệ, xóa hay đổi tên lựa chọn đang làm điều kiện hiện câu khác ("Quay thực tế", "Tiếng Việt", "Không cần giọng đọc") |
| Ảnh mã QR để in | Tải ở trang nhân viên (theo tên miền đang mở), hoặc `python cong-cu/tao_ma_qr_in.py [--url …] [--ra thư-mục]` để tạo và đọc thử bằng ba bộ đọc QR của OpenCV ở nhiều cỡ. Mã mức sửa lỗi H, logo ở giữa, chữ "Phiếu câu hỏi làm video" bên dưới; bản 1080 × 1350 (gửi Zalo/Facebook) và 2480 × 3100 (in, 300 dpi). Đường dẫn trong mã có `?nguon=ma-qr` (mặc định của công cụ: `https://ks-bpro.vercel.app/phieu?nguon=ma-qr`) |

Sửa xong khởi động lại máy chủ.

### Đánh giá và số liệu: chỉ dữ liệu thật

Trang không tự tạo đánh giá, số sao hay số lượt tương tác. Khi trống, phần tương ứng tự ẩn.

**Đánh giá** — `danh_gia.json`. Chỉ hiện mục có `"da_dong_y": true`, đủ tên, nội dung và số sao 1–5:

```json
[{"ten": "Chị Lan", "doanh_nghiep": "Tiệm bánh ...", "sao": 5, "noi_dung": "Lời khách viết ...",
  "ma_mau": "ST029", "ngay": "11/2026", "nguon": "https://...", "da_dong_y": true}]
```

**Số liệu bài đăng của một mẫu** — thêm `so_lieu` vào mẫu trong `mau.json`:

```json
"so_lieu": {"nen_tang": "TikTok", "xem": 125000, "tim": 10100, "binh_luan": 2123, "chia_se": 534,
            "ngay": "11/2026", "nguon": "https://www.tiktok.com/@.../video/..."}
```

Điện thoại ở màn hình đầu hiện số dưới các nút tim, bình luận, chia sẻ (từ 10.000 ghi gọn kiểu 10.1K) và một dòng ghi nguồn.

## 9. API

| Phương thức | Đường dẫn | Mục đích |
|---|---|---|
| GET | `/phieu`, `/phieu/{loai}` | Trang điền phiếu riêng (loại không có thì chuyển về `/phieu`) |
| GET | `/ma-qr.png`, `/ma-qr.svg` | Mã QR mở `/phieu?nguon=ma-qr` theo tên miền đang dùng. PNG: ảnh có logo và chữ (1080 × 1350; `?co=in` cho 2480 × 3100); SVG: chỉ có mã. `?loai=` cho từng loại video, `?tai=1` để tải về |
| GET | `/anh-mau-tai/{ma}/{ban}/{goc.webp\|nho.webp\|tuong.webp\|jpg.jpg}` | Ảnh bìa video mẫu nhân viên tải lên (giữ lâu trong trình duyệt) |
| GET | `/api/suc-khoe` | Kiểm tra máy chủ, trả `{"on": true}` |
| GET | `/api/cau-hinh` | Câu hỏi, mẫu, thông tin liên hệ cho trang |
| POST | `/api/luot-xem` | Ghi một lượt mở trang (thống kê) |
| POST | `/api/tu-van` | Gửi tư vấn nhanh |
| POST | `/api/tu-van/bo-sung` | Trả lời thêm sau tư vấn nhanh (24 giờ, kèm mã bí mật) |
| POST | `/api/phieu` | Mở phiếu chi tiết |
| GET / PUT | `/api/phieu/{ma}` | Đọc / lưu nháp phiếu |
| POST | `/api/phieu/{ma}/anh` | Tải ảnh lên phiếu |
| DELETE | `/api/phieu/{ma}/anh/{anh}` | Xóa ảnh của phiếu |
| POST | `/api/phieu/{ma}/gui` | Gửi phiếu |
| POST | `/api/nhan-vien/dang-nhap`, `/dang-xuat` | Đăng nhập / đăng xuất nhân viên (sai quá nhiều: 429 `QUA_NHIEU` hoặc `TAM_KHOA`; yêu cầu từ trang khác: 403 `KHAC_TRANG`) |
| GET | `/api/nhan-vien/bao-mat` | Tình trạng cài đặt bảo mật (đạt / cần làm, cách sửa) và 15 lần đăng nhập gần nhất |
| GET | `/api/nhan-vien/phieu` | Danh sách, tìm, lọc, phân trang, thống kê |
| GET | `/api/nhan-vien/phieu?trang_thai=da-xoa` | Thùng rác (các trạng thái khác chỉ xét phiếu chưa xóa); `thong_ke.thung_rac` là số phiếu trong thùng rác; mỗi phiếu có `xoa_luc`, `lich_su` |
| GET | `/api/nhan-vien/phieu/ma?tim=&trang_thai=&bo=` | Mã và tên mọi phiếu khớp bộ lọc (tối đa 1000), cho "Chọn tất cả" |
| DELETE | `/api/nhan-vien/phieu/{ma}` | Chuyển một phiếu vào thùng rác `{"xac_nhan": true, "nguoi": "…"}` |
| POST | `/api/nhan-vien/phieu/xoa-nhieu` | Chuyển nhiều phiếu vào thùng rác: `{"ma": [...], "xac_nhan": true}` hoặc theo bộ lọc `{"loc": {...}, "so_du_kien": n, "xac_nhan": true}` |
| POST | `/api/nhan-vien/phieu/khoi-phuc` | Khôi phục từ thùng rác (cùng dạng dữ liệu như trên) |
| POST | `/api/nhan-vien/phieu/xoa-vinh-vien` | Xóa hẳn phiếu, ảnh, lịch sử; chỉ phiếu đang trong thùng rác (cùng dạng dữ liệu như trên) |
| GET | `/api/nhan-vien/phieu/{ma}/anh`, `/api/nhan-vien/anh/{anh}` | Xem ảnh của phiếu |
| POST | `/api/nhan-vien/phieu/{ma}/lien-he` | Đánh dấu / bỏ đánh dấu đã liên hệ `{"da_lien_he": true/false, "xac_nhan": true, "nguoi": "…", "ghi_chu": "…"}`; ghi lịch sử, trả `lien_he_luc` và `lich_su` |
| GET / POST | `/api/nhan-vien/xuat-excel` | Tải Excel: GET toàn bộ; POST `{"ma": [...]}` phiếu đã chọn hoặc `{"loc": {...}}` phiếu đang lọc |
| GET | `/api/bo-cau-hoi?v=<phiên bản>` | Bộ câu hỏi mới nhất; cùng phiên bản thì trả 204. Trang gọi khi mở, vì trang có thể lấy từ bản lưu sẵn của CDN |
| GET / PUT | `/api/nhan-vien/bo-cau-hoi` | Xem bộ câu hỏi đang dùng, lịch sử, các phần bị khóa / lưu bản sửa `{"bo": …, "phien_ban": …, "ghi_chu": …}` (409 nếu người khác vừa lưu, 422 kèm câu báo lỗi nếu sửa không hợp lệ) |
| POST | `/api/nhan-vien/bo-cau-hoi/khoi-phuc` | Khôi phục `{"ma": "<mã bản>" hoặc "goc", "phien_ban": …}`; lưu thành bản mới |
| GET / PUT | `/api/nhan-vien/mau` | Danh sách video mẫu (cả mẫu đang ẩn), gợi ý ngành và kiểu, mẫu không ẩn được / lưu `{"mau": […], "phien_ban": …, "ghi_chu": …}` (409 nếu người khác vừa lưu, 422 kèm câu báo lỗi) |
| POST | `/api/nhan-vien/mau/anh?ma=<mã>` | Tải ảnh bìa (biểu mẫu, ô `anh`; JPG, PNG, WebP), trả `{"anh_moi": "<bản>"}` để ghi vào mẫu rồi lưu |

| GET | `/api/nhan-vien/phieu?ho_so=<trạng thái>` | Lọc theo hồ sơ: `chua-lap`, `dang-soan`, `cho-duyet`, `da-duyet`, `can-sua`, `tu-choi` (dùng được với `/phieu/ma`, xuất Excel và xóa theo bộ lọc). Mỗi phiếu có `ho_so`, `ten_ho_so`; `thong_ke.ho_so` là số hồ sơ theo trạng thái |
| GET | `/api/nhan-vien/ho-so/{ma}` | Hồ sơ của một phiếu đã gửi: từng câu kèm tình trạng xác nhận, việc còn lại, các bản đã chốt và quyết định, link và trả lời của khách |
| POST | `/api/nhan-vien/ho-so/{ma}/xac-nhan` | `{"phien_ban": n, "cau": [số câu], "tt": "xac-nhan"\|"can-hoi"\|"bo", "nguoi": "…", "ghi_chu": "…"}` hoặc `{"tat_ca": true, "tt": "xac-nhan", …}`; 409 `DA_DOI` nếu phiên bản đã khác |
| POST | `/api/nhan-vien/ho-so/{ma}/gui-duyet` | `{"phien_ban": n, "nguoi": "…", "ghi_chu": "…"}`: chốt bản và chuyển Chờ duyệt; 422 `CON_VIEC` kèm `viec_con` nếu chưa đủ điều kiện |
| POST | `/api/nhan-vien/ho-so/{ma}/quyet-dinh` | `{"ban_chot": "<mã>", "bam": "<SHA-256>", "quyet_dinh": "duyet"\|"can-sua"\|"tu-choi", "nguoi": "…", "ghi_chu": "…", "ma_duyet": "…"}`; 409 `BAN_CU` nếu không còn là bản chờ duyệt hiện hành, 403 `SAI_MA_DUYET` |
| GET | `/api/nhan-vien/ho-so/{ma}/tai` | Tải thư mục giai đoạn 01 (ZIP): bản chốt hiện hành, không có thì bản nháp; `?ban_chot=<mã>` cho đúng một bản (bản cũ có nhãn HISTORICAL) |
| POST | `/api/nhan-vien/ho-so/{ma}/link-khach`, `/link-khach/thu-hoi` | Tạo link khách xem lại `{"nguoi": "…"}` (link đang dùng bị thu hồi) / thu hồi link |
| GET | `/xac-nhan/{mã}` | Trang khách xem lại thông tin |
| GET / POST | `/api/xac-nhan/{mã}` | Nội dung khách thấy / khách trả lời `{"ket_qua": "dung"}` hoặc `{"ket_qua": "can-sua", "gop_y": "…"}` (một lần mỗi link; link sai, hết hạn, đã thu hồi: 404) |

Mọi đường dẫn `/api/nhan-vien/*` (trừ đăng nhập) cần phiên đăng nhập. `/api/xac-nhan/{mã}` không cần đăng nhập: ai có mã trong link thì xem và trả lời được, có giới hạn tần suất theo địa chỉ.

## 10. Triển khai

### Vercel + Neon (đang dùng)

Mỗi lần đẩy lên nhánh `main`, Vercel tự triển khai lại.

1. Trên Neon, tạo cơ sở dữ liệu riêng cho web này và chép chuỗi kết nối.
2. Vercel → **Settings → Build and Deployment**: Framework Preset **Python** (không chọn Other), Root Directory để trống, tắt các ô Override.
3. **Settings → Environment Variables** (Production): `DATABASE_URL`, `ADMIN_PASSWORD` (từ 12 ký tự, có chữ và số), `SECRET_KEY` (chuỗi ngẫu nhiên từ 32 ký tự); thêm `STUDIO_CONTACT`, `ZALO_LINK`, `REPLY_WITHIN` nếu cần.
4. **Deployments → Redeploy**. Mở `/api/suc-khoe` phải thấy `{"on":true}`.

### Render + Neon (cách thay thế)

Tạo dịch vụ qua Blueprint `render.yaml`, điền `ADMIN_PASSWORD` và `DATABASE_URL`. Gói miễn phí có thể ngủ, lượt truy cập đầu sẽ chậm.

### Google Cloud Run + Cloud SQL

Dịch vụ `b-productions` (vùng `asia-southeast1`) chạy image từ `Dockerfile`, lưu ở Artifact Registry `b-productions/web`. Dữ liệu nằm trên Cloud SQL `b-productions-db` (PostgreSQL 16, sao lưu mỗi ngày, bật chống xóa nhầm), database `bproductions`, tài khoản `web`. Cloud SQL không mở cho địa chỉ IP nào; Cloud Run nối qua `--add-cloudsql-instances` (tài khoản chạy Cloud Run cần role **Cloud SQL Client**), nên `DATABASE_URL` dùng socket:

`postgresql://web:<mật khẩu>@/bproductions?host=/cloudsql/<project>:asia-southeast1:b-productions-db`

Biến môi trường: `DATABASE_URL`, `ADMIN_PASSWORD`, `SECRET_KEY`, `COOKIE_SECURE=true`, `TRUST_PROXY=true`, `STUDIO_CONTACT`, và `XUONG_URL`, `XUONG_TOKEN` nếu nối Xưởng Dựng Phim. Đưa bản mới lên: build image, đẩy lên Artifact Registry, rồi `gcloud run deploy b-productions --image=… --region=asia-southeast1` (biến môi trường và kết nối Cloud SQL giữ nguyên). Xem dữ liệu trực tiếp: chạy Cloud SQL Auth Proxy (`cloud-sql-proxy <project>:asia-southeast1:b-productions-db --port 5433`) rồi dùng `psql`.

### Đưa thay đổi lên

Trong GitHub Desktop: kiểm tra danh sách tệp đổi → ghi tóm tắt → **Commit to main** → **Push origin**. Đợi 1–2 phút rồi mở trang bằng tab mới.

## 11. Cập nhật một bản đang dùng

1. Sao lưu dữ liệu: SQLite thì chép cả thư mục `du-lieu/` khi máy chủ đã dừng; Neon thì dùng chức năng sao lưu của Neon.
2. Thay mã nguồn, giữ nguyên `.env`, `du-lieu/`, ảnh và video riêng của studio.
3. Cài lại `requirements.txt`, khởi động lại.
4. Tải lại trang để nhận CSS/JS mới. Thử tư vấn nhanh, chọn mẫu, phiếu chi tiết, trang nhân viên và Excel.

## 12. Dữ liệu, ảnh và quyền riêng tư

- Tư vấn nhanh chỉ gửi khi khách đánh dấu đồng ý và bấm gửi; không lưu lúc đang gõ. Gửi lại cùng yêu cầu sau khi mất phản hồi không tạo bản trùng.
- Phiếu chi tiết chỉ lưu nháp sau khi khách đồng ý; nhân viên xem được phiếu dở như đã thông báo. Lưu đến muộn không ghi đè phiếu đã gửi.
- Ảnh: tối đa 3 ảnh/phiếu, mỗi ảnh 5 MB (4 MB trên Vercel), tối đa 20 triệu điểm ảnh. Trình duyệt tự thu nhỏ ảnh trên 3 MB. Máy chủ chỉ nhận JPEG/PNG/WebP, tạo lại ảnh để bỏ metadata và chặn tệp giả.
- Lịch sử trình duyệt không chứa mã truy cập phiếu hay câu trả lời.
- Không tự xóa phiếu theo lịch, trừ thùng rác: phiếu nhân viên đã xóa được giữ 30 ngày rồi tự xóa hẳn cùng ảnh và lịch sử (`don_thung_rac`, chạy khi mở trang nhân viên, tối đa 6 giờ một lần). Khách yêu cầu xóa thông tin thì vào Thùng rác, chọn Xóa vĩnh viễn. Trang `/chinh-sach` có ghi việc giữ 30 ngày này. Studio tự quyết thời hạn lưu phiếu, quản lý bản Excel.
- **Hồ sơ thông tin:** tên nhân viên, ghi chú khi xác nhận, bản chốt và quyết định lưu cùng phiếu; xóa vĩnh viễn phiếu thì xóa hết. Gói ZIP chứa thông tin liên hệ và ảnh của khách: chỉ chuyển cho người làm video, không đưa lên nơi công khai.
- **Link khách xem lại:** ai có link đều xem được câu trả lời của khách và phần nhân viên ghi thêm, ghi cần hỏi (không có tên nhân viên, mã phiếu, mã hồ sơ). Vì vậy không ghi nhận xét nội bộ vào ghi chú xác nhận nếu định gửi link. Link hết hạn sau 14 ngày, thu hồi được, hết hiệu lực khi phiếu vào thùng rác. `/chinh-sach` có mục nói rõ việc này.
- Nội dung `/chinh-sach` ghi rõ thu gì, dùng để làm gì và quyền của khách; cần kiểm lại trước khi chạy quảng cáo.

## 13. Kiểm thử

```bash
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

88 kiểm thử máy chủ chạy trên SQLite tạm, không đọc dữ liệu khách. 30 kiểm thử trong `tests/test_ho_so.py` cho hồ sơ thông tin: quyền truy cập và chặn yêu cầu từ trang khác, xác nhận / cần hỏi lại / bỏ, xung đột phiên bản, yêu cầu tư vấn nhanh cần ghi bổ sung, bản chốt và mã băm, các luật quyết định, yêu cầu sửa rồi gửi lại, sửa sau duyệt thành bản cũ, khách bổ sung sau duyệt, mã duyệt và giới hạn nhập sai, cấu trúc gói ZIP và mã băm từng tệp, ảnh nặng không kèm, đủ 8 loại video, bộ lọc và số liệu, xóa vĩnh viễn, link khách (chỉ thấy thông tin của mình, trả lời một lần, báo cần sửa thì chặn, thu hồi, hết hạn, giới hạn tần suất), thương hiệu, điểm mạnh, logo và nhạc đi đủ vào brief và gói ZIP, hồ sơ không có logo ghi rõ là chưa có, ý chính của từng loại video có trong tóm lược gửi Xưởng. 27 kiểm thử lập ngày 02/12/2026 cũng đã chạy đạt trên PostgreSQL 16 với psycopg 3.3.8 (cơ sở dữ liệu thử cục bộ, mã hóa UTF-8); các kiểm thử thêm ngày 03/12/2026 mới chạy trên SQLite. 58 kiểm thử còn lại: ảnh (đồng thời, tệp giả, giới hạn), quyền xóa, lưu đến muộn, phân trang, Excel, tư vấn nhanh (đồng ý, dữ liệu sai, giới hạn tần suất, gửi lại, gửi đồng thời, trả lời bổ sung, gộp với phiếu chi tiết), đánh giá chỉ hiện khi đủ điều kiện, 8 bộ câu hỏi theo loại video (cấu trúc, gửi đủ 8 loại, số câu khách thấy, câu ngoài bộ bị bỏ, câu quay thực tế), lọc, xuất Excel và xóa nhiều phiếu, trang điền phiếu riêng, mã QR (đọc thử bằng OpenCV nếu máy có), mã QR có logo, sửa bộ câu hỏi (khách thấy ngay, phiếu cũ vẫn đọc được câu đã bỏ, các sửa đổi làm hỏng trang bị từ chối, lịch sử và khôi phục), video mẫu (thêm với ảnh bìa tải lên, ẩn, hiện lại, ảnh bìa ở màn hình đầu, các sửa đổi bị từ chối), ô logo riêng (mỗi phiếu một tệp, giữ nền trong suốt), bảng ảnh lập trước đó tự thêm cột vai trò, câu hỏi mới tự vào bộ câu hỏi nhân viên đã sửa.

**Back/Forward bằng Chromium** (chỉ chạy trên máy chủ thử có `DATA_DIR` riêng, vì bài thử tạo phiếu giả):

```bash
python -m pip install -r requirements-test.txt playwright
python -m playwright install chromium
python -m uvicorn may_chu:app --host 127.0.0.1 --port 8000     # cửa sổ khác, DATA_DIR thử
python tests/browser_history.py --base-url http://127.0.0.1:8000
python tests/browser_loai_video.py --base-url http://127.0.0.1:8000 --mat-khau <ADMIN_PASSWORD>   # trang điền phiếu riêng, mã QR, câu hiện theo điều kiện, tiếng Nhật, trang nhân viên
python tests/browser_sua_cau_hoi.py --base-url http://127.0.0.1:8000 --mat-khau <ADMIN_PASSWORD>  # thẻ Bộ câu hỏi; cần máy chủ thử mới tạo (bộ câu hỏi là bản gốc)
python tests/browser_video_mau.py --base-url http://127.0.0.1:8000 --mat-khau <ADMIN_PASSWORD>    # thẻ Video mẫu; cần máy chủ thử mới tạo
python tests/browser_tim_mau.py --base-url http://127.0.0.1:8000     # bộ lọc thư viện (thấy ngay tên, nhãn ở 1536×730, 390×700), ba câu hỏi gợi ý, Facebook, tiếng Nhật/Anh
python tests/browser_nhan_vien.py --base-url http://127.0.0.1:8000 --mat-khau <ADMIN_PASSWORD> --du-lieu <DATA_DIR>/du_lieu.db   # chọn tất cả, xác nhận và lịch sử liên hệ, thùng rác; ghi 23 phiếu giả vào tệp dữ liệu thử
python tests/browser_ho_so.py --base-url http://127.0.0.1:8000 --mat-khau <ADMIN_PASSWORD>   # hồ sơ thông tin, gửi duyệt, yêu cầu sửa, duyệt, tải ZIP, bộ lọc hồ sơ, link khách xem lại (1366 và 390); cần máy chủ thử mới tạo; thêm --kenh chrome để dùng Chrome cài sẵn
```

Các bài thử tạo phiếu giả; máy chủ giới hạn 8 phiếu mới mỗi giờ cho một địa chỉ, nên chạy lại nhiều lần thì khởi động lại máy chủ thử với `DATA_DIR` trống.

**Đóng gói sau khi sửa CSS hoặc JS.** Trang chủ dùng bản nén trong `web/da-nen/` và chèn thẳng CSS màn hình đầu vào trang (mã băm của nó tự thêm vào chính sách bảo mật CSP). Sửa `web/*.css`, `web/app.js` hoặc `web/ngon-ngu.js` xong thì chạy lại:

```bash
python cong-cu/dong_goi.py      # cần esbuild (npm i -g esbuild) và Playwright Chromium
```

Quên chạy thì trang vẫn đúng: máy chủ thấy mã băm không khớp nên dùng tệp gốc và CSS trong thẻ đầu trang như trước, chỉ chậm hơn; kiểm thử `test_packed_files_match_sources` sẽ báo.

Kết quả kiểm tra giao diện theo từng bản ở [KIEM_TRA_GIAO_DIEN.md](KIEM_TRA_GIAO_DIEN.md).

## 14. Giới hạn và việc chờ xác nhận

- **YouTube:** máy kiểm tra không có mạng ra ngoài, nên việc phát video và bật tiếng thật cần thử trên trang đang chạy. iPhone không cho trang bật tiếng video YouTube hộ khách; đặt video gốc vào `web/video-mau/` để khắc phục.
- **Số liệu ST029** (10.100 tim, 2.123 bình luận, 534 chia sẻ) do studio cung cấp là số thật của một bài đăng; cần bổ sung `nen_tang`, `ngay`, `nguon` cho đúng bài.
- **Thông tin công ty mẹ** (số điện thoại, email, tên pháp nhân đầy đủ, năm thành lập) chưa đưa lên trang khi chưa được ban lãnh đạo xác nhận. Xem [BRAND_SOURCES.md](BRAND_SOURCES.md).
- Chưa thử trên Safari/iPhone thật; chỉ giả lập kích thước màn hình trong Chromium.
- **Hồ sơ thông tin (02/12/2026):** chưa triển khai lên Vercel/Neon và chưa chạy trên trang thật; mới kiểm trên máy thử (SQLite, PostgreSQL 16 cục bộ, Chrome). Tên người xác nhận và người duyệt là tên tự ghi vì trang nhân viên dùng mật khẩu chung; muốn phân quyền thật theo từng người cần tài khoản riêng (chưa làm). Bộ đếm nhập sai mã duyệt nằm trong bộ nhớ từng bản máy chủ (trên Vercel nhiều bản thì lỏng hơn bộ đếm đăng nhập). Trang khách xem lại chỉ có tiếng Việt. Gói ZIP trên Vercel không kèm ảnh gốc khi tổng ảnh trên 3 MB (chỉ ghi danh sách và mã băm). Ma trận video bàn giao ghi theo khoảng khách chọn trên phiếu; con số cuối do PM chốt. Chưa có giai đoạn 02–08 trong web.
- Chưa có số liệu chuyển đổi thật; bố cục cần được đo bằng lượt khách thật.

## 15. Lịch sử thay đổi

| Ngày | Bản | Thay đổi chính |
|---|---|---|
| 03/12/2026 | Đề bài sản xuất chi tiết cho Xưởng; nguyên tắc theo nơi đăng | Góp ý: prompt khi hồ sơ sang Xưởng còn sơ sài, và video cần làm theo cơ chế xếp hạng của TikTok, YouTube, Shorts. **Web:** tóm lược cho máy đọc (`tom_luoc`) thêm 9 ý để Xưởng lập danh sách nội dung phải có cho cả 8 loại video: kiểu video khách thích, ngành, nội dung cần nói, thông điệp chính, vị trí cần tuyển, chủ đề đào tạo, phần làm thêm, sự kiện, mô tả tự do. Phiếu, trang khách và trang nhân viên không đổi; bản đã chốt giữ nguyên mã băm. **Xưởng dựng phim:** dự án từ web mở sẵn *đề bài sản xuất* 8 phần (yêu cầu có mã R1, R2…, quỹ thời gian, mạch phim theo giây, nguyên tắc theo nơi đăng, điều khách chưa nêu, tiêu chí duyệt); storyboard phải báo mỗi yêu cầu nằm ở góc quay nào và viết sẵn chữ ghép, caption, từ khóa, ảnh bìa; giao diện có hộp đối chiếu yêu cầu và hộp gợi ý khi đăng (xem `OpenMontage/HUONG-DAN-XUONG-DUNG.md`). Kiểm: 88 kiểm thử máy chủ đạt, 51 kiểm thử Xưởng đạt. Chưa triển khai |
| 03/12/2026 | Thương hiệu, chất lượng sản phẩm, logo và nhạc | Góp ý của sếp: video làm từ thông tin trên phiếu chưa có logo, chưa nêu được chất lượng sản phẩm, nhạc chưa hợp, vì phiếu hỏi quá ít về các ý này. **Phiếu:** thêm câu "Logo và thương hiệu" (vị trí logo, tên ghi trong video, slogan, màu; ô gửi tệp logo riêng, giữ nền trong suốt, không tính vào 3 ảnh) và câu "Nhạc nền" (không khí, nhạc tham khảo) cho cả 8 loại; thêm câu điểm mạnh và điều chứng minh chất lượng cho loại "Sản phẩm, dịch vụ" và "Video mạng xã hội". Bộ câu hỏi nhân viên đã sửa tự nhận các câu mới, câu nhân viên đã bỏ vẫn bỏ. **Hồ sơ và gói gửi Xưởng:** brief 17 mục, tóm lược cho máy đọc (`tom_luoc`), bảng tài nguyên và tiêu chí đúng sai có các ý mới; tệp logo đặt tên `NN_LOGO_…` và ghi `vai_tro: logo` trong bản chốt; hồ sơ không có logo ghi rõ là chưa có. Trang nhân viên và Excel đánh dấu tệp logo. Bản dịch Nhật, Anh cho 49 câu chữ mới. Bảng `anh` thêm cột `vai_tro`, tự thêm khi khởi động. **Xưởng dựng phim** (`OpenMontage/workshop`): đưa các ý này vào prompt storyboard, ghép tệp logo thật ở bước xuất, viết định hướng nhạc; giao diện Xưởng đổi theo nhận diện của web này (xem `OpenMontage/HUONG-DAN-XUONG-DUNG.md`). Kiểm: 88 kiểm thử máy chủ đạt (83 cũ + 5 mới), 7 bài kiểm tra trình duyệt đạt. **Lưu ý khi đưa lên:** phiếu đã gửi nhưng chưa duyệt sẽ hiện các câu bắt buộc mới là chưa có câu trả lời; nhân viên hỏi khách rồi ghi bổ sung trước khi gửi duyệt. Hồ sơ đã duyệt giữ nguyên trạng thái và mã băm. Chưa triển khai lên Vercel |
| 02/12/2026 | Hồ sơ thông tin, cổng duyệt 01, link khách xem lại | Gộp Chặng A (giai đoạn 01) của “Dự án tự động” (AI Video Production OS, bộ thư mục mẫu 8 giai đoạn) vào web này; phần khách và phần nhân viên cũ giữ nguyên. **Trang nhân viên:** mỗi phiếu đã gửi có Hồ sơ thông tin: xác nhận từng câu (kèm ghi chú bổ sung), cần hỏi lại, xác nhận nhiều câu một lượt, phiên bản và chặn ghi chồng; Gửi duyệt chốt bản không đổi có mã băm SHA-256; Duyệt / Yêu cầu sửa / Từ chối, sửa sau duyệt thì bản đã chốt thành bản cũ; tải thư mục `01_TIEP_NHAN_VA_FOLDER_THONG_TIN` (ZIP) đúng cấu trúc bộ thư mục mẫu, có `MANIFEST.json` ghi mã băm từng tệp; nhãn, bộ lọc và dòng tổng theo trạng thái hồ sơ; lịch sử phiếu ghi các việc ở cổng duyệt; `APPROVER_PASSWORD` cho mã duyệt riêng. **Trang khách:** link riêng `/xac-nhan/<mã>` để khách xem lại thông tin và trả lời đúng hoặc cần sửa (một lần, 14 ngày, thu hồi được); khách báo cần sửa thì chặn gửi duyệt và duyệt. `/chinh-sach` thêm mục về link xem lại. Tệp mới: `ho_so.py`, `web/ho-so.js`, `web/xem-lai.html/.js/.css`, `tests/test_ho_so.py`, `tests/browser_ho_so.py`; bốn bảng mới tự tạo khi khởi động, dữ liệu cũ không đổi. Không đổi `app.js` và các tệp CSS của trang chủ nên không cần đóng gói lại. Kiểm: 82 kiểm thử máy chủ đạt (55 cũ + 27 mới), 27 kiểm thử mới đạt trên PostgreSQL 16; 7 bài kiểm tra trình duyệt đạt (6 bài cũ + `browser_ho_so.py`, Chrome, khổ 1366 và 390, không lỗi JavaScript). Chưa triển khai lên Vercel |
| 25/11/2026 | Tăng bảo mật trang nhân viên | Chặn đoán mật khẩu bằng bộ đếm trong cơ sở dữ liệu (trước chỉ đếm trong bộ nhớ từng bản máy chủ, Vercel chạy nhiều bản nên dễ lách); khóa chung khi nhiều địa chỉ cùng đoán; nhật ký đăng nhập. Đổi `ADMIN_PASSWORD` là mọi máy bị đăng xuất. Chặn yêu cầu đổi dữ liệu nhân viên từ trang khác (CSRF). Cookie `__Host-nv`, `Secure` tự bật trên Vercel; đọc địa chỉ người dùng qua `X-Forwarded-For` tự bật trên Vercel (Vercel ghi đè tiêu đề này nên không giả được). Thêm `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `object-src 'none'`, `X-Robots-Tag: noindex` cho trang nhân viên và API. Thẻ "Bảo mật" ở trang nhân viên: tình trạng 5 cài đặt (mật khẩu đủ mạnh, `SECRET_KEY`, cookie HTTPS, đọc đúng địa chỉ, PostgreSQL) và 15 lần đăng nhập gần nhất. Đã rà lịch sử git: không có mật khẩu, khóa hay chuỗi kết nối cơ sở dữ liệu nào bị commit. Sau khi triển khai, nhân viên phải đăng nhập lại một lần |
| 25/11/2026 | Trang chủ trên điện thoại gọn hơn | Góp ý: thiết kế lại giao diện điện thoại cho dễ nhìn. Chỉ đổi khổ ≤ 760px (khối "Giao diện điện thoại" cuối `can-doi.css`), máy tính giữ nguyên. Đầu trang bỏ nút "Nhận báo giá" (phần mở đầu đã có "Gửi yêu cầu làm video", cuộn qua thì thanh nút dưới đáy hiện "Nhận báo giá"), đầu trang thấp 66 → 58 px. Phần video mẫu: khoảng trên 82 → 44 px; lời nhắc "Bấm vào ảnh…" thành dòng chữ nhỏ; ô "Chưa biết chọn loại video nào?" thành một dòng câu hỏi + nút (169 → 72 px; chữ dài như tiếng Nhật thì nút xuống dòng); nhãn trên thẻ mẫu nhỏ lại, thẻ 463 → 442 px. Thẻ logo phần Về B PRODUCTIONS 395 → 325 px; thẻ bài viết, ô bản đồ chân trang (168 → 120 px) gọn lại; chữ trên thanh nút dưới đáy căn giữa, tự cân dòng. Cả trang trên điện thoại 390 px cao 6.400 → 6.047 px. Máy yếu: điện thoại 447 KB, LCP 600 ms, 60 khung/giây, 0 lần giật |
| 25/11/2026 | Trang nhân viên: ảnh trong Excel, chọn tất cả, xác nhận và lịch sử liên hệ, thùng rác; khung lọc gọn; trang nhẹ hơn | Góp ý của Khánh. **Excel**: ảnh khách gửi nằm ngay trong trang của từng khách (trước chỉ có số ảnh), bấm tên ảnh mở ảnh gốc. **Chọn tất cả** chọn hết phiếu khớp bộ lọc ở mọi trang ngay lần bấm đầu (trước chỉ chọn trang đang xem). **Đánh dấu đã liên hệ** phải xác nhận, ghi người liên hệ và ghi chú; bỏ đánh dấu hỏi lại kèm lý do; mỗi phiếu có Lịch sử. **Thùng rác**: xóa là chuyển vào thùng rác 30 ngày, khôi phục được, xóa vĩnh viễn khi cần; `/chinh-sach` ghi thêm việc giữ 30 ngày. **Khung "Tìm video mẫu"** còn hai dòng: tiêu đề cùng ô chọn Ngành, Phong cách (kèm số mẫu) và số video phù hợp; 8 loại video là nút tròn một dòng. Cao 221 → 122 px ở khổ 1680 và 1366, điện thoại 242 → 203 px (đang lọc). **Nhẹ hơn**: phông WOFF2, từ điển Nhật/Anh chỉ tải khi cần, bỏ CSS không dùng, hoãn ảnh tĩnh phía dưới. Lần mở đầu: điện thoại yếu 549 → 490 KB, laptop 548 → 456 KB, máy tính 1920 px 491 → 399 KB. Máy yếu: điện thoại 446 KB, LCP 556 ms, 60 khung/giây, 0 lần giật, CPU đứng yên 0,8% |
| 25/11/2026 | Dải thẻ video mẫu cân đối | Góp ý: tên mẫu dài 1 dòng hay 2 dòng làm nhãn ở các thẻ lệch nhau. Tên mẫu luôn chiếm đủ 2 dòng (tối đa 2 dòng), nên nhãn ở mọi thẻ bắt đầu cùng một hàng; nút "Tư vấn kiểu này" vẫn sát đáy thẻ. Độ lệch đầu nhãn giữa các thẻ: 23 → 0 px (khổ 1880, 1366, 390). Kiểm thử trình duyệt mới cho việc này |
| 25/11/2026 | Lối vào phiếu không nêu số câu, số phút | Góp ý: thấy "khoảng 20 câu, 5–7 phút" nhiều người ngại, bỏ qua. Ba chỗ bỏ con số: khung bắt đầu phiếu (cả trang `/phieu` của mã QR) thành "Video của Quý khách hàng sẽ trông thế nào? Chọn loại video, trả lời các câu hỏi dành riêng cho loại đó, chúng tôi gửi lại phương án và báo giá. Có thể dừng và quay lại làm tiếp."; khung "Quý khách đã có yêu cầu rõ ràng?" ở trang chủ; dòng gợi ý ở bước chọn loại video. Không viết "vài câu" hay "1 phút" để không hứa sai. Thanh tiến độ trong phiếu vẫn ghi phần, câu đang làm. Bản dịch tiếng Nhật, tiếng Anh |
| 25/11/2026 | Kết quả lọc hiện ngay thông tin video | Góp ý: chọn "Video mạng xã hội" thì khung lọc chiếm gần hết màn hình, không thấy tên và nhãn video. Khung lọc gọn lại (số video phù hợp và "Xóa bộ lọc" lên dòng tiêu đề, ngành và phong cách chung một hàng; điện thoại: 8 loại video thành hàng lướt ngang, loại đang chọn tự cuộn vào giữa). Khi đang lọc, kết quả là thẻ ngang: ảnh nhỏ bên trái; mã, tên, nhãn, kiểu video, nút "Xem video" và "Tư vấn kiểu này" bên phải. Đo khi khung lọc nằm sát dưới thanh đầu trang: laptop 1536 × 730 khung lọc cao 351 → 187 px, nhãn video kết thúc ở 988 → 418 px (trong màn hình); điện thoại 390 × 700 khung lọc 615 → 242 px, nhãn 1098 → 481 px. Kiểm thử trình duyệt mới cho hai khổ này. Máy yếu: điện thoại 501 KB, LCP 576 ms, 59 khung/giây, 0 lần giật |
| 25/11/2026 | Tìm video mẫu theo mục đích, ngành, phong cách; ba câu hỏi gợi ý; Facebook | Theo khu "Tìm dự án tiêu biểu" của trang công ty mẹ: thư viện mẫu lọc theo 8 loại video, 13 ngành, 4 phong cách; thẻ mẫu có nhãn ba nhóm; loại chưa có mẫu thì mời điền phiếu đúng loại. Ba câu hỏi gợi ý loại video, video mẫu gần nhất và mở phiếu đúng loại, điền sẵn phong cách. 13 mẫu được phân loại theo tên mẫu (sửa được ở thẻ Video mẫu); danh sách nhân viên đã lưu trước đó lấy phân loại theo `mau.json`. Chân trang có Facebook. Bản dịch tiếng Nhật, tiếng Anh cho phần mới. Đo máy yếu: điện thoại 501 KB, LCP 628 ms, 59 khung/giây, 0 lần giật |
| 25/11/2026 | Video mẫu sửa trên trang nhân viên; mã QR có logo ngay trên trang nhân viên | Thẻ "Video mẫu": thêm video bằng link YouTube và ảnh bìa (máy chủ cắt 9:16, làm bốn cỡ ảnh, lưu trong bảng `anh_mau`), sửa, đổi thứ tự, ẩn và hiện lại; máy chủ chặn ẩn video đang là lựa chọn trong phiếu, chặn xóa hẳn, kiểm link YouTube và ảnh bìa. Màn hình đầu dùng đúng ảnh bìa tải lên (cả ảnh tải trước). Trang công khai: CDN giữ 5 phút rồi làm mới ngầm thay cho 1 ngày, để video mẫu sửa xong hiện ra sau vài phút. Mã QR ở trang nhân viên là ảnh có logo và chữ "Phiếu câu hỏi làm video" (the_qr.py), theo tên miền đang mở (ks-bpro.vercel.app), nguồn "ma-qr"; tải bản gửi Zalo, bản in và mã riêng từng loại. Bộ chuyển thẻ trang nhân viên chuyển vào nhan-vien.js (ba thẻ, phím mũi tên, Home, End) |
| 25/11/2026 | Nhân viên xem và sửa bộ câu hỏi; mã QR có logo | Trang nhân viên có thẻ "Bộ câu hỏi": xem câu hỏi từng loại video, sửa chữ, lựa chọn, bắt buộc, thêm câu mới hoặc câu có sẵn, bỏ câu khỏi loại, đổi thứ tự, đổi tên loại. Lưu là khách thấy ngay (bản sửa lưu trong bảng `bo_cau_hoi`, máy chủ đọc lại tối đa 10 giây một lần; trang khách hỏi bản mới nhất khi mở vì trang có thể lấy từ CDN); lịch sử 30 bản, khôi phục bản cũ hoặc bản gốc. Máy chủ kiểm mọi bản sửa và từ chối những thay đổi làm hỏng tư vấn nhanh, chọn mẫu, kiểm tra liên hệ, câu hiện theo điều kiện hay dữ liệu cũ. Phiếu cũ vẫn hiện câu trả lời của câu đã bỏ (trang nhân viên và Excel). Khách đang điền dở lúc nhân viên sửa: gửi phiếu thì trang lấy bộ mới và đưa khách tới câu mới còn thiếu. Mã QR: thêm mức sửa lỗi H vào `ma_qr.py` và `cong-cu/tao_ma_qr_in.py` tạo ảnh có logo ở giữa, chữ "Phiếu câu hỏi làm video" bên dưới, đọc thử trước khi lưu. Nút phụ ở trang nhân viên (Tải ảnh mã QR…) nền trắng viền xám thay cho nền đen |
| 19/11/2026 | Ô thông tin ghi trong video dễ hiểu hơn | Ô phụ dưới câu "Sau khi xem video… muốn người xem làm gì?" đổi từ "Thông tin cần hiện đúng từng chữ" thành "Số điện thoại, website hoặc mã ưu đãi cần ghi trong video, nếu có"; bộ tuyển dụng: "Email, số điện thoại hoặc hạn nộp hồ sơ cần ghi trong video, nếu có". Giữ nguyên khóa câu trả lời; Excel ghi "Thông tin ghi trong video"; có bản dịch Nhật, Anh |
| 19/11/2026 | Trang điền phiếu riêng và mã QR | Link gửi khách và mã QR mở thẳng trang điền phiếu `/phieu` (một mã QR chung) hoặc `/phieu/<loại>`, không qua trang chủ: chỉ còn khung đồng ý ngay trên trang, phiếu và lời cảm ơn; không tải ảnh mẫu, video YouTube. Máy yếu: 213 KB, hiện nội dung chính 1,35 giây. Mã QR tự tạo trên máy chủ (`ma_qr.py`, không cần thư viện ngoài), đọc thử đúng ở mọi độ dài link đến 210 ký tự. Trang nhân viên có khung mã QR, nút tải ảnh, link chung và 8 link riêng. Nút "Gửi link" dưới phiếu cho link ngắn `/phieu/<loại>` |
| 19/11/2026 | Bộ câu hỏi theo loại video, gửi link phiếu, xuất và xóa nhiều phiếu | Theo yêu cầu của sếp: phiếu bắt đầu bằng bước chọn 1 trong 8 loại video như trang công ty mẹ, mỗi loại một bộ 18–20 câu (câu chung: đơn vị, ngành, nơi dùng, số lượng, độ dài, khung hình, cách làm, buổi quay khi chọn quay thực tế, tư liệu, ngôn ngữ, giọng, AI, thời hạn, ngân sách, liên hệ; câu riêng theo loại). Bộ "Sản phẩm, dịch vụ" giữ nguyên 20 câu cũ. Nút "Gửi link phiếu này cho người khác": người nhận mở phiếu mới cùng loại, phiếu về cùng Excel. Trang nhân viên: lọc theo loại video, tích chọn nhiều phiếu để tải Excel hoặc xóa, xóa hết phiếu đang lọc (hỏi lại kèm số phiếu, có nút tải Excel trước), 8 link phiếu theo loại để chép gửi khách. Excel thêm cột loại video, khuôn 17 mục lấy câu của mọi loại. Bản dịch Nhật, Anh cho 219 câu chữ mới và 3 mẫu câu. Sửa phần "Quy trình làm video" vẫn hiện phía trên phiếu khi đang điền. Đo máy yếu: điện thoại 483 → 496 KB, laptop 478 → 491 KB, cuộn 60/59 khung hình/giây, 0 lần giật |
| 19/11/2026 | Báo đúng cỡ ảnh cho trình duyệt | Đo cỡ hiển thị thật ở 19 khổ màn hình rồi sửa sizes: thẻ thư viện (điện thoại 44vw, máy tính 196–236px), hai điện thoại bên (200px / 258px), điện thoại giữa (190px / 240px, trùng imagesizes của preload). Trước đây cửa sổ hẹp 500–760px báo thẻ rộng 172px trong khi thật là 238–334px nên trình duyệt lấy ảnh nhỏ và phóng lên (mờ). Máy tính phóng 100–150% giờ luôn có ảnh đủ điểm ảnh; máy yếu vẫn giữ ảnh 270 cho thẻ |
| 19/11/2026 | Ảnh mẫu bớt mờ trên màn hình nét, máy yếu giữ nguyên | Thẻ thư viện và hai điện thoại bên dùng srcset: màn hình nét (máy tính phóng 125–150%, điện thoại mật độ cao) lấy ảnh 360×640 thay vì 270×480; màn hình thường và máy yếu vẫn lấy ảnh 270 (máy yếu bỏ srcset khi xoay). Mỗi ảnh nặng thêm khoảng 2 KB. Đo máy yếu: điện thoại 480 → 483 KB, laptop 477 → 478 KB, cuộn 60/56 khung hình/giây, 0 lần giật |
| 19/11/2026 | Tiếng Anh theo chuẩn quốc tế, nhận số điện thoại nước ngoài | Rà 424 câu tiếng Anh: thống nhất tiếng Anh Mỹ (check the box, fill out, one business day, store), sửa cụm dễ hiểu nhầm ("Stop motion" → "Pause animations", "Let us advise" → "Not sure, please advise", "Please quote me" → "Not sure, please send a quote"), "Golf driving range ad", địa chỉ "134 30 Thang 4 Street…", Men/Women cho người xem, ví dụ thương hiệu không còn dấu tiếng Việt. Thẻ "Video AI" trong khung xem mẫu bị dịch nhầm thành "Realistic," (chữ đó dành cho tiêu đề màn hình đầu) → đổi thành "Làm bằng AI" / "Made with AI" / "AI制作". Số điện thoại: ngoài số Việt Nam, nhận số nước ngoài có mã nước (ví dụ +81 90 1234 5678) ở tư vấn nhanh và phiếu chi tiết; lời báo lỗi ghi rõ hai cách nhập |
| 19/11/2026 | Bản đồ đúng địa điểm B PRODUCTIONS | Khung bản đồ ở chân trang (trang chủ, trang chính sách) mở thẳng ghim "B Productions Đà Nẵng" theo mã địa điểm Google Maps, không còn tìm theo địa chỉ (trước đây hiện kết quả tìm kiếm). Thanh chạy dưới điện thoại mẫu dùng Web Animations, bỏ một lần buộc trình duyệt tính lại kiểu cả trang lúc mở trang (PageSpeed máy tính) |
| 19/11/2026 | Góp ý nhóm (đợt 3) và PageSpeed | Thư viện mẫu: bấm ngành nào thì chỉ hiện mẫu ngành đó, có nút Tất cả (khung xem lớn cũng chỉ lướt trong ngành đang chọn). Quy trình: bỏ kiểu tự sáng lần lượt; bấm từng bước để xem bước đó (mở sẵn bước 1). Thứ tự phần: phần "Có ý tưởng. Có hướng bắt đầu." (bài viết) lên trước, phần tư vấn để khách chốt nằm cuối. Phần tư vấn giãn khoảng cách. Ba dịch vụ TVC, Animation, Video giới thiệu doanh nghiệp là liên kết tới đúng phần trên trang dịch vụ video của B PRODUCTIONS. Bản đồ chân trang mở thẳng địa điểm B PRODUCTIONS trên Google Maps. Khung xem mẫu có thẻ ngành (bấm để xem mẫu cùng ngành), phong cách, Video AI. Tốc độ: CSS màn hình đầu chèn thẳng vào trang, tệp CSS đầy đủ chuyển xuống cuối trang (hết chặn hiển thị); JS và CSS nén bằng esbuild (cong-cu/dong_goi.py, web/da-nen/); ảnh, chữ và dãy chấm của điện thoại mẫu đầu ghi sẵn trong trang; đoạn giới thiệu và hàng nút màn hình đầu không bắt đầu từ trong suốt; bỏ các lần đo bố cục lúc mở trang (bay tim, dòng chữ đổi kiểu, thư viện, chạy lại hiệu ứng); tia quét tiêu đề và vạch mã vạch chạy bằng dịch chuyển (bộ xử lý đồ họa tự chạy). Đo giả lập điện thoại 4G chậm, CPU chậm 4 lần: hiện chữ đầu tiên 1,8 → 0,5 giây, nội dung lớn nhất 2,2 → 0,5 giây; kiểu chữ toàn trang khớp bản cũ ở 3 khổ màn hình |
| 19/11/2026 | Điện thoại hiện ra không từ trong suốt | Ba điện thoại ở màn hình đầu vẫn trồi lên và xòe ra nhưng không bắt đầu từ trong suốt (trình duyệt không tính phần tử trong suốt là nội dung lớn nhất). Đo giả lập điện thoại 4G chậm: nội dung lớn nhất là ảnh điện thoại, hiện sau 2,0 giây (trước 2,3 giây) |
| 19/11/2026 | Ảnh hai điện thoại bên có sẵn trong trang | Máy chủ ghi sẵn ảnh hai điện thoại bên ở màn hình đầu vào HTML (thứ tự giống app.js, MAU_DAU = ST025) và ưu tiên tải, vì PageSpeed tính ảnh này là nội dung lớn nhất mà trước đây phải chờ app.js mới biết để tải |
| 19/11/2026 | Ảnh vừa khung | Theo PageSpeed (điện thoại 92 điểm): logo đầu trang và chân trang dùng bản nhỏ (logo-chu-den-nho.webp, logo-chu-trang-nho.webp); ảnh dẫn chứng quy trình còn 120 điểm ảnh ngang; điện thoại mẫu giữa có srcset để điện thoại tải ảnh 270 thay cho 360 điểm ảnh. Ảnh thừa cỡ khi tải trang trên điện thoại: khoảng 105 KB → 24 KB |
| 19/11/2026 | Quy trình cân đối | Máy tính: 4 cột quy trình chia hàng chung (vòng số, tiêu đề, mô tả, ô dẫn chứng) nên 4 ô dẫn chứng thẳng hàng và cao bằng nhau dù mô tả dài ngắn khác nhau |
| 19/11/2026 | Góp ý nhóm (đợt 2) và PageSpeed | Thư viện mẫu: hàng nút theo ngành (Thực phẩm, Làm đẹp…) và một dải thẻ lướt ngang xếp theo ngành; bấm ngành nào dải lướt tới ngành đó, lướt tới đâu nút ngành sáng tới đó (bỏ bộ lọc Tất cả/Nổi bật). Menu: Kiểu video là liên kết thẳng tới thư viện, bỏ bảng ô nhỏ bật ra khi rê chuột; mọi liên kết trong trang cuộn mượt và dừng đúng dưới thanh đầu trang. Phần tư vấn: bỏ điện thoại minh họa. Bỏ dòng "Số liệu bài đăng thật của mẫu…" dưới điện thoại. Quy trình: mỗi bước có dẫn chứng thật (ảnh phiếu trên trang, ảnh câu chọn kiểu, video mẫu ST025, ST029) và các bước sáng lần lượt 1 → 4 khi cuộn tới (web/anh-quy-trinh). Nút nổi "Quay lại trả lời thêm" / "Tiếp tục điền phiếu" khi khách đang dở yêu cầu mà đi xem mẫu. Tốc độ: CSS gộp một tệp /goi.css (bỏ chú thích, khoảng trắng; 4 lượt tải còn 1, 39 KB khi nén), video YouTube trên điện thoại mẫu chỉ nạp khi khách tương tác (không tải sẵn khoảng 560 KB mã YouTube, không phát sinh cookie YouTube), lượt xoay đầu chờ khách tương tác hoặc 12 giây, bỏ đổi ảnh bìa YouTube độ nét cao; đo giả lập điện thoại 4G chậm: nội dung lớn nhất 7,2 → 2,6 giây |
| 19/11/2026 | Sửa theo góp ý của nhóm | Câu 11: dưới mỗi ảnh mẫu có vòng tròn chọn, mở video mẫu từ phiếu thì trình xem có nút "Chọn kiểu này" để chọn rồi quay lại phiếu (trước đây phiếu đang mở thì trình xem không có nút nào, khách không chọn được). Câu 15: giọng vùng chỉ hỏi khi video có tiếng Việt (máy chủ kiểm cùng điều kiện qua `chi_khi` trong cau_hoi.json). Logo đầu trang, thẻ Về B PRODUCTIONS và chân trang dùng ảnh logo gốc (web/logo-chu-den.webp, web/logo-chu-trang.webp) thay cho chữ SVG bị ép ngang; chân trang dùng logo chữ trắng trên nền đen như logo công ty. Máy nhận là mạnh nhưng vẽ không kịp (dưới khoảng 42 khung/giây trong 2 giây đầu) tự chuyển chế độ nhẹ như máy yếu và ghi nhớ; đo trên máy không có card đồ họa: 34,5 → 17,9 ms mỗi khung khi đứng yên, xoay cụm điện thoại 13 → 2 lần giật |
| 19/11/2026 | Điện thoại: thư viện mẫu gọn lại | Sửa lỗi luật "thu gọn" bị đè nên điện thoại hiện cả 13 mẫu liền nhau (phần mẫu cao 3553px); nay hiện 6 mẫu đầu + nút "Xem thêm 7 mẫu", phần mẫu còn 1855px, cả trang ngắn hơn khoảng 1700px |
| 19/11/2026 | Quy trình gọn hơn | 4 bước dạng các vòng tròn số nối nhau bằng đường mảnh (điện thoại: xếp dọc, đường nối dọc); bỏ đường kẻ ngang và các vạch dọc, bớt khoảng trắng trên dưới |
| 19/11/2026 | Giữ điện thoại minh họa ở phần tư vấn | Máy tính: hàng dưới cột trái = điện thoại minh họa + (phản hồi, gọi trực tiếp, khung phiếu chi tiết); đầu điện thoại ngang dòng "Phản hồi", đáy ngang khung phiếu chi tiết; hai cột thẳng đầu, thẳng đáy |
| 19/11/2026 | Phần tư vấn gọn hơn | Máy tính: bỏ điện thoại minh họa ở cột trái; "Phản hồi trong… · Gọi trực tiếp…" một hàng; khung "Quý khách đã có yêu cầu rõ ràng?" nằm ngang (chữ bên trái, nút bên phải); hai cột thẳng đầu và thẳng đáy |
| 19/11/2026 | Cân hai cột phần tư vấn | Màn rộng: đầu và chân cột trái thẳng hàng với khung điền thông tin; "Phản hồi trong…" và "Gọi trực tiếp…" chung một hàng khi đủ chỗ; khung phiếu chi tiết và điện thoại minh họa thẳng đáy; màn 901–1180px khung bên phải đứng giữa |
| 19/11/2026 | Lối vào phiếu chi tiết nổi rõ hơn | Phần tư vấn: "Quý khách đã có yêu cầu rõ ràng?" thành một khung có viền, dòng giải thích (20 câu, khoảng 5–7 phút) và nút trắng "Gửi yêu cầu chi tiết →"; có bản dịch Nhật, Anh |
| 19/11/2026 | Nút đổi ngôn ngữ có cờ | Mỗi nút có lá cờ vẽ bằng SVG (Việt Nam, Nhật Bản, Anh) cạnh chữ VI/JA/EN; màn hình dưới 1180px chỉ còn cờ; trong menu điện thoại mỗi ngôn ngữ một hàng: cờ + Tiếng Việt / 日本語 / English. Sửa "1 samples" thành "1 sample" |
| 18/11/2026 | Chân trang gọn, có bản đồ | Chân trang 3 khối: thương hiệu + năm thành lập, liên hệ, bản đồ Google Maps định vị 134 đường 30/4 (máy mạnh tự tải khi cuộn tới, máy yếu bấm "Xem bản đồ" mới tải); hàng cuối gồm tên công ty và các liên kết. CSP cho phép khung www.google.com |
| 18/11/2026 | Soát lại bản dịch Nhật, Anh | Viết lại khoảng 130 câu cho tự nhiên hơn: tiếng Nhật dùng kính ngữ kinh doanh (お見積もり依頼, ご依頼を承りました…), tiêu đề đầu trang theo đúng trật tự từng thứ tiếng (リアルで / 高品質な / AI動画; Realistic, / high-quality / AI videos), địa chỉ, chân trang, câu hỏi phiếu và tên mẫu. Bảng dịch sinh ra web/ngon-ngu.js |
| 18/11/2026 | Hết giật trên máy yếu | Máy yếu: bỏ hiệu ứng trượt/hiện dần khi cuộn và hiệu ứng lấy nét tiêu đề thư viện, không bật/tắt lớp "khuat" khi cuộn, khung minh họa ở phần tư vấn không tự đổi ảnh, trang mở ở trạng thái đứng yên (bấm nút phát để máy minh họa tự đổi mẫu). Đo bằng do-may-yeu.py: điện thoại yếu 45→59 khung/giây, laptop yếu 41→57 khung/giây và 13→1 lần giật, CPU khi đứng yên 11–12% → 0,1% |
| 18/11/2026 | Giảm bộ nhớ cho máy yếu | Tường ảnh nền dùng ảnh 180×320 riêng (web/anh-mau/tuong) trên điện thoại và máy yếu; chỉ vài ô đầu mỗi cột tải ngay; tường đứng yên (máy yếu, giảm chuyển động) chỉ dựng một bản thay vì hai; khung điện thoại chỉ giữ 3 cảnh (trước, đang xem, kế tiếp) thay vì giữ ảnh mọi mẫu đã chiếu. Ảnh giải nén sau 1 phút: máy yếu 32–35MB → 16–17MB, điện thoại thường 44MB → 22MB |
| 18/11/2026 | Thang cỡ chữ chung | Gom 23 cỡ chữ lẻ ở trang chủ về một thang 12/13/14/15/16/18px cùng một cỡ tiêu đề phụ và một cỡ tiêu đề mục: tiêu đề các mục bằng nhau (48px máy tính, 27px điện thoại), hai tiêu đề phụ cùng kiểu; đoạn văn 16px, chữ phụ 14px, nhãn biểu mẫu và nút lọc 15px, nút chính 16px; chữ trong khung điện thoại mô phỏng không dưới 12px. Tiêu đề thư viện giữ cỡ riêng để nằm một dòng |
| 18/11/2026 | Logo bằng chữ thật, kiểm mọi cỡ chữ | Logo không còn là ảnh: mã vạch vẽ vector, “B PRODUCTIONS” và dòng phụ là chữ SVG ép đúng khổ đo từ logo gốc nên giống biển hiệu, chọn và đọc được, phóng to không vỡ; nhãn ngành xuống dòng thay vì cắt “…”; tiêu đề thư viện xuống dòng trên điện thoại khi chữ lớn; chân trang chừa chỗ cho thanh nút đáy. Kiểm 3 trang × 4 khổ (320–1366) × cỡ chữ trình duyệt 100/125/150% và phóng to 200%: không tràn, không cắt, không chữ dưới 11px |
| 17/11/2026 | Đầu thư viện nổi | Tiêu đề "Anh chị muốn sản phẩm xuất hiện như thế nào?" đặt trong khung ngắm trắng, nổi lên và có vạch sáng quét qua một lần khi cuộn tới; dòng "Bấm vào ảnh để xem video có tiếng" thành thẻ kính mờ có biểu tượng sóng âm nhấp nhô |
| 17/11/2026 | Đầu thư viện: dòng thời gian | Bên phải tiêu đề thư viện là dòng thời gian dựng phim thu nhỏ: rãnh hình gồm các đoạn clip mang tên kiểu video có trong thư viện (dài theo số mẫu), rãnh tiếng có sóng âm, kim phát chạy ngang; kim tới đoạn nào thì đoạn sáng lên và dòng chữ tự gõ dưới tiêu đề đổi sang kiểu đó; thẻ "Bấm vào ảnh để xem video có tiếng" có sóng âm nhấp nhô; dừng theo nút dừng và chế độ giảm chuyển động |
| 17/11/2026 | Tối ưu thêm cho máy yếu | Thẻ thư viện không tự phát YouTube trên máy yếu; điện thoại đổi mẫu thưa hơn, bỏ thanh đếm giờ; sóng âm và con trỏ đứng yên; ảnh khung tư vấn chuyển sang WebP |
| 17/11/2026 | Tối ưu tải về | Ảnh mẫu WebP (−56%), logo WebP (54KB → 8,7KB), máy yếu không tải ảnh bìa YouTube độ nét cao; CSS/JS/logo có mã phiên bản và lưu đệm 1 năm nên lần quay lại không phải hỏi lại máy chủ |
| 17/11/2026 | Tối ưu cho máy yếu | Chế độ máy yếu (RAM ≤ 4 GB, CPU ≤ 4 nhân, tiết kiệm dữ liệu) tắt hiệu ứng nặng và không tự tải YouTube; tường ảnh chỉ dựng cho màn hình đang xem, bỏ lớp viền trùng, bộ lọc màu, bóng đổ; dừng hiệu ứng ở phần khuất; `content-visibility` cho phần dưới; sửa 4 quy tắc CSS sai cú pháp (phần tử giả trong `:is()`) khiến nút dừng không dừng được vạch quét |
| 17/11/2026 | Bỏ REC và đồng hồ | Tiêu đề màn hình đầu bỏ chấm "● REC" và đồng hồ giờ:phút:giây:khung (trông như đồng hồ báo giờ); giữ bốn góc khung ngắm và vạch quét |
| 17/11/2026 | Tiêu đề thư viện, Blog cân đối | Tiêu đề thư viện "Dịch vụ sản xuất Video AI" một dòng (cỡ chữ co theo màn hình). Blog: tiêu đề "Có ý tưởng. Có hướng bắt đầu." một dòng trên máy tính; hai bài thành hai ô trắng đều nhau trên nền đá, viền trên mực, các hàng nhãn/tiêu đề/mô tả/đường dẫn thẳng nhau, nhấc nhẹ khi rê chuột |
| 17/11/2026 | Nút tư vấn cuối thư viện | Nút đổi chữ thành "Nhờ chúng tôi tư vấn →", đặt bên phải, cách đầu mút đường kẻ phía trên một khoảng nhỏ (trên máy tính), cỡ to hơn một chút (cao 56px) |
| 17/11/2026 | Gọn cuối thư viện | Bỏ dòng "Tất cả 13 mẫu trong thư viện" (vẫn giữ cho trình đọc màn hình để báo kết quả lọc) và ghi chú về video AI, tiếng Nhật; hàng cuối chỉ còn nút tư vấn |
| 17/11/2026 | Menu mới | Menu: Trang chủ · Kiểu video · Về B Productions · Blog · Nhận báo giá (bỏ "Video mẫu", "Góc chia sẻ" đổi thành "Blog"); gạch chân mực trượt ra khi rê chuột, mục ứng với phần đang xem giữ gạch chân; 761–920px ẩn "Trang chủ" (logo đã dẫn về); menu điện thoại cùng thứ tự |
| 17/11/2026 | Bỏ phần cam kết | Bỏ phần "Cảm ơn Quý khách hàng đã tin tưởng" (4 cam kết và dòng gọi trực tiếp); số điện thoại vẫn ở phần tư vấn. Trang chủ còn: màn hình đầu → thư viện → về B Productions → tư vấn → Góc chia sẻ |
| 17/11/2026 | Tiếng chỉ bật khi bấm video, cân phần tư vấn | Bỏ việc tự bật tiếng khi khách chạm bất kỳ đâu (kể cả ô điền thông tin); tiếng chỉ bật khi bấm vào video trên điện thoại hoặc nút "Bật tiếng". Phần tư vấn: điện thoại minh họa nhỏ lại, khối chữ căn giữa theo nó, cột trái cao bằng khung điền thông tin |
| 17/11/2026 | Gọn khung tư vấn | Bỏ các dòng chữ phụ trong khung tư vấn nhanh: chú thích dưới khung video minh họa, "Quý khách hàng chỉ cần cho biết sản phẩm và số điện thoại.", "Chỉ dùng để tư vấn về yêu cầu này.", "Thông tin chỉ được gửi khi Quý khách hàng bấm nút…" |
| 17/11/2026 | Góc chia sẻ | Đường dẫn "Góc chia sẻ của B Productions" chuyển từ góc tiêu đề xuống thành ô thứ nhất (dẫn tới bprovn.com/blog, thay bài 5 tiêu chí); ô thứ hai giữ bài video marketing |
| 17/11/2026 | Đổi bài đọc thêm | Góc chia sẻ thay bài "Video TikTok" bằng bài "Cách chọn công ty làm phim quảng cáo uy tín: 5 tiêu chí" trên bprovn.com |
| 17/11/2026 | Bỏ phần so sánh, căn giữa thẻ | Bỏ hẳn phần "Tự làm, hay để chúng tôi làm?" (cả khung trong Góc chia sẻ và trang blog); thẻ B Productions căn giữa logo, câu giới thiệu và nút |
| 17/11/2026 | Quý khách hàng, Thực phẩm, blog | Gọi khách là "Quý khách hàng" ở mọi phần khách đọc (trang, phiếu 20 câu, thông báo máy chủ, chính sách); ngành "Đồ ăn, thức uống" thành "Thực phẩm"; thư viện và cụm điện thoại xếp theo nhóm (ST025, ST033 rồi Làm đẹp, Ứng dụng, Trường học, Tuyển dụng, Nhân vật AI); phần so sánh chuyển thành bài blog `/blog/tu-lam-hay-de-chung-toi-lam` với khung dẫn trong Góc chia sẻ; bỏ phần hỏi đáp, menu "Hỏi đáp" thành "Góc chia sẻ"; số gọn ghi kiểu 10,1K |
| 17/11/2026 | Tiêu đề thư viện "lấy nét" | Tiêu đề "Anh chị muốn sản phẩm xuất hiện như thế nào?" to hơn, chữ ánh kim trắng bạc có vệt sáng lướt qua mỗi 6 giây; khi cuộn tới, từng chữ hiện từ mờ nhòe sang sắc nét như ống kính xoay nét; dòng "Ví dụ" tự gõ lần lượt các kiểu video có trong thư viện, gõ xong có gạch chân trắng vẽ dần; thẻ "Bấm vào ảnh để xem video có tiếng" có sóng âm nhấp nhô |
| 17/11/2026 | Thư viện cân đối | Thẻ mẫu chia hàng chung với cả lưới (CSS subgrid) nên tên, kiểu video, đường kẻ và nút "Tư vấn kiểu này" thẳng hàng; rê chuột hiện bốn góc khung ngắm trên ảnh, ảnh phóng nhẹ, gạch chân trắng chạy dưới nút; nhãn ngành luôn một dòng; hàng cuối: số mẫu bên trái, nút trắng "Chưa biết chọn? Nhờ chúng tôi tư vấn" bên phải, ghi chú trải ngang |
| 17/11/2026 | Gọn chữ điện thoại, mã vạch vector | Chữ trên điện thoại mẫu gọn lại (ngành, tên 2 dòng, kiểu 1 dòng, nút "Bật tiếng" / "Tắt tiếng" một dòng, lớp tối nhạt hơn) để sản phẩm lộ ra; mã vạch vẽ bằng tệp vector `web/ma-vach.svg` làm mặt nạ nên giữ đúng độ dày từng vạch ở cỡ nhỏ; tiêu đề phần cam kết đổi thành "Cảm ơn Anh Chị đã tin tưởng." |
| 17/11/2026 | Mã vạch đúng logo | Họa tiết mã vạch ở dưới tiêu đề lớn và trên tiêu đề các phần được dựng lại theo đúng mã vạch trong logo (11 vạch cách đều, dày dần 10 → 31 trên khung 365 × 205), thay cho mẫu sọc tự vẽ sai nhịp và sai tỉ lệ |
| 17/11/2026 | Thẻ công ty mẹ | Khối B Productions ở mục "Về B Productions" thành thẻ nền giấy trắng với logo thật chữ đen (thay chữ gõ và mã vạch vẽ bằng CSS), bốn góc khung ngắm như màn hình đầu, nút "Khám phá B Productions" nền mực; logo luôn giữ chữ đen gốc, ở chân trang nền tối đặt trên ô trắng |
| 17/11/2026 | Tiêu đề khung ngắm | Tiêu đề màn hình đầu đặt trong khung ngắm máy quay: bốn góc bật ra sau khi chữ lên, chấm REC nhấp nháy và đồng hồ quay giờ:phút:giây:khung; cứ 7 giây một vạch quét chạy qua mã vạch logo rồi lướt qua tiêu đề kèm dải sáng; dừng theo nút dừng và chế độ giảm chuyển động; cú vuốt trong lúc máy đang xoay được thực hiện ngay sau đó |
| 17/11/2026 | Cụm máy xoay | Bỏ hàng nút ‹ ⏸ ⤢ ›; cụm điện thoại tự xoay tròn sang mẫu kế, vuốt hoặc kéo ngang để xoay, bấm máy bên cạnh hoặc phím mũi tên cũng được; thanh dưới gồm nút dừng tự xoay và chấm vị trí; cột tim, bình luận, chia sẻ, xem lớn xếp kiểu TikTok kèm ảnh kênh; máy vẫn tự xoay khi video không tải được |
| 17/11/2026 | Một khung hình | Màn hình đầu vừa đúng chiều cao cửa sổ: thanh đầu trang gọn lại, tiêu đề và điện thoại mẫu co theo chiều cao (svh); từ laptop 1280×720 tới màn 1920×1080 và điện thoại 360×780 trở lên thấy đủ tiêu đề, nút, điện thoại và nút điều khiển không cần lướt; chữ trong điện thoại mẫu co theo cỡ máy |
| 17/11/2026 | Cân đối màu và hiệu ứng | Một hệ màu theo màn hình đầu (giấy, đá ấm, mực than), logo làm màu phụ; họa tiết mã vạch làm điểm nhấn; bật lại hiệu ứng xuất hiện thống nhất; chân trang đen có logo; ST025 lên đầu; viết lại README |
| 17/11/2026 | Nhận diện công ty mẹ | Logo gốc, nền trắng/xám, tường poster sau điện thoại, phần "Về B Productions", bài đọc thêm từ blog, bố cục máy tính cho khung xem, phiếu, chính sách, nhân viên |
| 16/11/2026 | Màn hình đầu | Ba điện thoại xòe quạt, tiếng bật ở lần chạm đầu, số liệu bài đăng thật, gọn chữ, bỏ phần Gợi ý và Cách làm |
| 14–15/11/2026 | Bản 3–8 | Tường mẫu, thư viện lưới, tư vấn nhanh trong khung xem, trả lời bổ sung, gộp yêu cầu, Back/Forward, triển khai Vercel + Neon |

Lịch sử chi tiết xem bằng `git log`.
