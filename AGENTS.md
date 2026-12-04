# Hướng dẫn cho agent: sửa và deploy web B Productions

Tệp này dành cho agent (Claude Code, Codex…) làm việc trong kho mã này. Kho này công khai:
không ghi mã project Google Cloud, địa chỉ máy chủ, mật khẩu hay khóa vào bất kỳ tệp nào.
Hỏi người phụ trách để lấy `<project>` rồi dùng trong lệnh, không commit giá trị đó.

## Bối cảnh

- Nhánh chính: `main`. Kho gồm hai dự án độc lập:
  - `web-b-productions/`: web tiếp nhận yêu cầu (Python, Starlette), chạy trên Google Cloud Run.
  - `OpenMontage/`: Xưởng Dựng Phim, chạy trên máy chủ riêng, **không** deploy theo hướng dẫn này.
    Làm việc trong thư mục đó thì đọc `OpenMontage/AGENT_GUIDE.md`.
- Cloud Run: dịch vụ `b-productions`, vùng `asia-southeast1`.
  Image lưu ở Artifact Registry `asia-southeast1-docker.pkg.dev/<project>/b-productions/web`.
- Đọc `web-b-productions/README.md` (nhất là mục 10, Triển khai) trước khi sửa.

## Sửa code web

1. `git pull` trên `main`, tạo nhánh mới cho mỗi việc.
2. Sửa CSS hoặc JS trong `web/` thì chạy lại `python cong-cu/dong_goi.py` để tạo bản nén `web/da-nen/`.
   Quên chạy thì trang vẫn đúng (máy chủ tự dùng tệp gốc), chỉ tải chậm hơn.
3. Chạy thử trên máy bằng `CHAY-WEB.bat` (dữ liệu SQLite trong `du-lieu/`, cấu hình theo `.env.example`).
4. Chạy `pytest tests/` trong `web-b-productions/`.
5. Commit, push, mở pull request vào `main`. Không commit `.env` hay `du-lieu/`.

## Deploy web lên Cloud Run

Chỉ deploy khi người dùng yêu cầu và code đã nằm trên `main`. Người deploy cần đăng nhập
`gcloud auth login` bằng tài khoản có role Cloud Run Developer, Artifact Registry Writer và
Service Account User, rồi `gcloud config set project <project>`.

Chạy trong `web-b-productions/`, thay `<ngày>` bằng ngày hôm nay (ví dụ `2026-12-10`):

1. Build và đẩy image, bằng một trong hai cách:
   - Docker: `docker build -t asia-southeast1-docker.pkg.dev/<project>/b-productions/web:<ngày> .`
     rồi `docker push` đúng tag đó (chạy `gcloud auth configure-docker asia-southeast1-docker.pkg.dev` một lần).
   - Cloud Build (chỉ khi API này đã được bật trên project):
     `gcloud builds submit --tag asia-southeast1-docker.pkg.dev/<project>/b-productions/web:<ngày> --region asia-southeast1`
2. Deploy bản thử, chưa nhận khách:
   `gcloud run deploy b-productions --region asia-southeast1 --image asia-southeast1-docker.pkg.dev/<project>/b-productions/web:<ngày> --no-traffic --tag thu`
3. Kiểm tra địa chỉ thử mà lệnh trên in ra: `/api/suc-khoe` phải trả `{"on":true}`;
   mở `/`, `/nhan-vien`, `/api/bo-cau-hoi`; xem log của revision mới không có lỗi.
4. Chuyển khách sang bản mới:
   `gcloud run services update-traffic b-productions --region asia-southeast1 --to-latest`
5. Kiểm tra lại trên địa chỉ chạy thật, rồi báo cho người dùng tên revision mới và revision cũ.

## Quay lại bản cũ

```
gcloud run revisions list --service b-productions --region asia-southeast1
gcloud run services update-traffic b-productions --region asia-southeast1 --to-revisions <revision cũ>=100
```

## Không được làm

- Không dùng `--set-env-vars`, `--clear-env-vars`, `--update-secrets` hay đổi kết nối Cloud SQL khi deploy:
  biến môi trường và cơ sở dữ liệu phải giữ nguyên.
- Không in giá trị biến môi trường của dịch vụ ra màn hình hay ghi vào tệp: trong đó có mật khẩu.
- Thay đổi cơ sở dữ liệu chỉ được thêm (bảng mới, cột mới có giá trị mặc định); không xóa hay đổi tên cột,
  để bản cũ vẫn chạy được khi phải quay lại.
- Không gửi phiếu thử, không sửa hay xóa dữ liệu trên trang chạy thật.
- Không chuyển 100% khách sang bản mới khi chưa qua bước thử.
- Không bật API, không đổi quyền IAM, không tạo khóa tài khoản dịch vụ khi người phụ trách chưa đồng ý.
