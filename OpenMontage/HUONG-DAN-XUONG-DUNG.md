# Xưởng Dựng Phim

Ứng dụng chạy trên máy chủ (`python -m workshop serve`) và lưu nội dung vào thư mục **projects**. Lập storyboard, phụ đề và Agent đều gọi qua API: Gemini (Vertex AI, dùng Service Account JSON), Claude (API key Anthropic) hoặc ChatGPT (API key OpenAI). Chọn nhà cung cấp trong **Kết nối và cài đặt**.

## Chạy trên máy chủ

| Biến môi trường | Ý nghĩa |
|---|---|
| `GOOGLE_APPLICATION_CREDENTIALS` | Đường dẫn Service Account JSON trên máy chủ |
| `GOOGLE_CLOUD_PROJECT` | Project ID Google Cloud |
| `XDP_PASSWORD` | Mật khẩu trang đăng nhập. Không đặt thì không có đăng nhập (chỉ dùng trên máy riêng) |
| `XDP_HOST`, `XDP_PORT` | Địa chỉ lắng nghe, mặc định `127.0.0.1:8767` |
| `XDP_COOKIE_SECURE` | Đặt `1` khi chạy qua HTTPS |
| `XDP_ALLOWED_HOSTS` | Tên miền công khai (cách nhau dấu phẩy) khi chạy sau reverse proxy HTTPS, ví dụ Caddy |
| `XDP_INTAKE_TOKEN` | Khoá nhận hồ sơ từ web B Productions (nút "Gửi sang Xưởng"). Để trống thì `/workshop/intake` không mở. Phải trùng `XUONG_TOKEN` bên web |

Trên máy ảo Google Cloud, giữ `XDP_HOST=127.0.0.1` và mở bằng đường hầm SSH: `ssh -L 8767:localhost:8767 <user>@<ip>`, rồi vào `http://localhost:8767/workshop`.

Phần dưới đây mô tả cách dùng giao diện. Chỗ nào nhắc tới Codex thì nay là model AI đã chọn trong cài đặt.

## Xem và chỉnh phim Ariyana

**Ngọn Đèn Bên Sông Hoài** có sẵn 35 góc quay, 5 cảnh, kho ảnh tham chiếu, phụ đề và hai bản phim 3:44 / 4:11. Bấm một góc trong **Dòng thời gian** để xem clip, ảnh neo và tiêu chí kiểm. Chọn **Các take** để đổi clip đang dùng. Dấu ba chấm cạnh **Sửa góc** mở thao tác cắt đoạn, tách một take thành hai góc, đổi thứ tự và bỏ góc khỏi bản dựng.

**Chuyển vào góc** cho phép chọn cắt thẳng, hòa tan, qua màn đen, lóe trắng, trượt bốn hướng, quét trái phải, zoom vào, mở tròn, khép tròn, quét kim đồng hồ, nhòe ngang hoặc vỡ điểm ảnh. Mọi kiểu ngoài cắt thẳng đều chồng hình, rút ngắn tổng thời lượng đúng số khung hình chồng và chuyển tiếng gốc cùng lúc. Kiểm tra tại **Bản xuất** sau khi dựng thử.

Trong **Âm thanh**, nghe hoặc tải các tệp đã nhập. Chọn **Đặt vào phim** để thêm lớp nhạc, thoại hoặc tiếng động với mốc vào, mức tiếng, fade và lặp. **Thiết lập phối** có tùy chọn hạ nhạc khi lớp thoại phát và chuẩn hóa về −16 LUFS. Trong menu từng góc, **Mức tiếng gốc** chỉnh riêng take và **Tách tiếng take** đưa WAV vào thư viện. Dự án Ariyana kèm nguồn tiếng gõ và lời thoại để nghe thử hoặc đặt vào phim khi cần.

**Xuất phim** tạo MP4 H.264 720p 24 fps có âm thanh stereo. Có thể xuất hết dòng thời gian hoặc dừng ở một góc để tạo nhiều bản. Danh sách **Bản xuất** giữ từng phiên bản và cung cấp nút tải phim. Phụ đề và các lớp âm thanh rời theo mốc toàn phim. Hãy kiểm tra lại các mốc khi cắt, đổi thứ tự hoặc thêm chuyển cảnh.

## Phụ đề tự động

Mở dự án, bấm **Phụ đề tự động**, chọn **Tiếng Việt**, **Tiếng Anh** hoặc **Tiếng Nhật**, rồi bấm **Tạo phụ đề và xuất MP4**. Có thể dùng một bản đã xuất hoặc dòng thời gian có đủ take. Nếu đang xem một bản nguồn, hộp tạo phụ đề chọn sẵn bản đó khi mở.

Faster Whisper Small đọc âm thanh trên máy và tự nhận diện ngôn ngữ. Codex dùng phần chữ đã chép và thoại tham chiếu của dự án để rà lỗi nghe rõ ràng, dịch theo từng mốc khi cần và chọn các cụm đáng nhấn. FFmpeg đưa phụ đề lên hình, chuyển màu các cụm đã chọn và giữ tiếng nguồn. Ở **Bản xuất**, có thể xem MP4 hoặc tải SRT UTF-8 để chỉnh lại. Lượt mới dùng cùng nguồn sẽ tạo một phiên bản riêng.

Bản cài trên máy này đã có faster-whisper và mô hình Small. Lượt dịch và chọn cụm nhấn dùng phiên đăng nhập Codex Desktop. Khi nhập SRT có sẵn, chọn ngôn ngữ trong hộp nhập để MP4 và trình xem hiển thị đúng nhãn track.

## Tạo phim mới

- **Dùng Codex và Vertex**. Chọn **Tạo dự án**, nhập brief và bấm **Tạo và lập storyboard**. Nếu có DOCX, TXT hoặc ảnh mẫu, tạo dự án trước, nhập tệp rồi bấm **Lập storyboard với Codex**. Codex đọc tối đa 8 ảnh đầu cùng hai tài liệu kịch bản gần nhất để chia cảnh, viết prompt và xác định các lỗi cần kiểm.
- **Giữ nhất quán**. Trong **Sửa góc**, chọn ảnh đầu, ảnh cuối hoặc tối đa ba ảnh tham chiếu. Có thể tạo ảnh đầu bằng Nano Banana 2.1. Ảnh nhận về sẽ hiện ở thư viện và được gán cho góc đó.
- **Tạo chuyển động**. Duyệt storyboard. Chọn tạo một clip, các góc còn thiếu hoặc **Tạo bản nháp tự động**. Bản nháp giữ take đã chọn, tạo ảnh đầu cho các góc thiếu có ảnh tham chiếu, tạo các clip còn thiếu, rồi xuất MP4. Bạn vẫn có thể duyệt và thay từng take để làm bản cuối.
- **Dùng video có sẵn**. Chọn nguồn **Dựng từ video có sẵn**. Nhập clip, đổi thứ tự và xuất. Nếu cần, nhập thêm nhạc nền hoặc phụ đề SRT UTF-8.

## Kết nối Vertex AI

Mở **Kết nối và cài đặt**, nhập Google Cloud Project ID và đường dẫn Service Account JSON. Khi dùng Google Application Default Credentials, để trống đường dẫn. Ứng dụng lưu đường dẫn trên máy, còn tệp khoá nằm nguyên chỗ cũ. **Lưu và kiểm tra** gọi `countTokens` để kiểm tra kết nối.

Luồng tạo gồm Gemini Omni 1.2 Flash, Veo 3.1 Fast, Veo 3.1 và Nano Banana 2.1. Hộp xác nhận hiển thị dự toán đầu ra. Google Cloud tính chi phí và áp dụng tín dụng theo Cloud Billing của dự án. Nếu đã có mã tác vụ, **Lấy kết quả** tiếp tục từ lượt cũ.

## Dùng bộ skill OpenMontage

Mở **Pipeline & Skills** để chọn từ 13 pipeline, tra 299 mục hướng dẫn trong mã nguồn và xem các công cụ đã đăng ký. Danh mục gồm công cụ gốc OpenMontage và hai công cụ Vertex bổ sung của Xưởng Dựng. Các nút **Mở skill**, **Xem pipeline** và **Chi tiết** lần lượt mở tài liệu gốc, các bước duyệt và tham số của công cụ. Có thể tìm theo tên, đường dẫn tài liệu hoặc nhóm công việc.

- **Agent sản xuất**. Mở một dự án có sẵn hoặc chọn pipeline và tạo dự án mới. Nhập tư liệu, chọn **ChatGPT · Codex**, **Claude** hoặc **Gemini · Vertex AI**, rồi gửi prompt. Lịch sử hiển thị Agent đã xử lý từng lượt. Agent được báo khung hình của dự án (9:16 hoặc 16:9); công cụ nào không được chỉ định khung thì dùng khung dự án, và `video_compose` dựng dự án dọc ở 1080×1920 thay cho mặc định ngang. Lượt tốn tiền chỉ chạy khi bạn bấm **Xác nhận & chạy** trong **Lượt công cụ → Biên nhận**; gõ "xác nhận" trong chat không chạy được lượt nào, và Agent được dặn phải nói rõ điều đó. Trong dự án pipeline, Agent đọc hướng dẫn, lưu checkpoint và hiện nút **Duyệt** khi đến bước cần quyết định của bạn.
- **Chạy một công cụ**. Mở dự án, chọn **Pipeline & Skills → Công cụ**, rồi mở **Chi tiết**. Điền JSON theo các tham số được liệt kê. Chép đường dẫn từ **Đường dẫn trong dự án**. Ví dụ `video_trimmer` nhận `operation` là `cut`, một `input_path` trỏ tới take, `start_seconds`, `end_seconds` và `output_path` như `renders/doan-thu.mp4`. Bấm **Chuẩn bị chạy**, xem dự toán nếu có rồi chạy từ biên nhận.
- **Xem và đưa kết quả vào phim**. Vào **Lượt công cụ → Biên nhận** để xem trạng thái, mở hoặc tải tệp. Chọn **Dùng trong dự án** cho tệp tương thích và chọn vai trò video, ảnh, thoại, nhạc, tiếng động hoặc phụ đề. Pipeline cũng liệt kê bản render trong **Codex sản xuất**. Phim mà một lượt công cụ lưu vào `renders/` tự hiện trong **Bản xuất** với nhãn "Agent" và xem được ở **Cả phim**; nhãn ghi "lệch khung" kèm kích thước khi phim không đúng khung hình dự án.
- **Thiết lập nhà cung cấp**. Tab **Công cụ** kiểm tra điều kiện chạy của từng mục. Tab **Nhà cung cấp** lưu cấu hình API trên máy, còn Vertex dùng trang **Kết nối và cài đặt**. Lượt gửi tới dịch vụ ngoài cần được xác nhận trên biên nhận. Một số công cụ cần tài khoản riêng, GPU hoặc phần mềm bổ sung. Xem **Điều kiện và cách thiết lập** của công cụ cần dùng.

FFmpeg, Remotion và HyperFrames dùng bộ chạy đã chuẩn bị trên máy này. Remotion và HyperFrames cần Node.js. HyperFrames dùng trình duyệt Chromium đã tải cho lượt render trên máy. Lệnh **Kiểm tra lại** trong tab **Công cụ** đọc tình trạng của bản cài sau khi cập nhật runtime hoặc kết nối.

## Kết nối Agent và nhà cung cấp media

Mỗi lượt chat chỉ dùng Agent đang chọn và kiểm tra kết nối của Agent đó. **ChatGPT · Codex** dùng phiên Codex trên máy. Với **Claude**, bấm **Nhập API key Anthropic** để kiểm tra và lưu key trên máy. Lượt chat dùng model Claude mà key truy cập được và tính phí theo Anthropic Console. Bạn cũng có thể dùng phiên đã đăng nhập Claude Code.

Với **Gemini · Vertex AI**, dùng Project ID và Service Account JSON trong **Cấu hình Vertex**. Chọn model trong **Model Gemini** rồi gửi prompt. Có Gemini 3.5 Flash, 3.5 Flash-Lite, 3.8 Flash, 4 Hydrogen và 4 Neon. **Kiểm tra kết nối** kiểm tra chính model đang chọn. Dự án ghi nhớ model sau khi bạn gửi. Lượt chat Gemini dùng hạn mức token của dự án Cloud.

Ba Agent dùng cùng công cụ dự án. **Công cụ** có `workshop_vertex_video` cho Gemini Omni 1.2 Flash và Veo 3.1, `workshop_vertex_image` cho Nano Banana 2.1, cùng `gemini_tts` cho Gemini 3.8 Flash TTS. Các nhà cung cấp khác giữ cấu hình riêng trong **Nhà cung cấp**. Khi Agent chuẩn bị tạo media trên dịch vụ ngoài, mở **Lượt công cụ → Biên nhận** để xem tham số và xác nhận. Khi có kết quả, Agent có thể đưa tệp vào dự án từ biên nhận hoàn tất. Nếu lượt video đã có mã Vertex và xử lý gián đoạn, nút **Lấy kết quả Vertex** dùng lại mã đó.

## Mã nguồn

Ứng dụng dựa trên [OpenMontage](https://github.com/calesthio/OpenMontage). Backlot đọc `scene_plan.json`, `asset_manifest.json` và `edit_decisions.json`. Bộ dựng dùng `VideoStitch` và `AudioMixer` của OpenMontage cùng FFmpeg. Codex dùng hướng dẫn Cinematic Edit Director và Sound Design khi lập storyboard. Mã nguồn của phần giao diện, kết nối và trình khởi động nằm trong `workshop/`. Xem [giấy phép AGPL-3.0](LICENSE) cùng giấy phép Python và FFmpeg dưới `.runtime/`.

Chạy từ mã nguồn với Python 3.11 trở lên, FFmpeg và FFprobe trong `PATH`. Cài `pip install -r workshop/requirements.txt`, sau đó chạy `python -m workshop serve --port 8767` và mở `http://127.0.0.1:8767/workshop`. Với Node.js và npm, cài Remotion từ lockfile bằng `npm ci --prefix remotion-composer` và cài HyperFrames bằng `npm install --no-save hyperframes@0.10.4` trong thư mục gốc. Các gói FFmpeg đi kèm là [FFmpeg 9.1 Essentials cho Windows](https://www.gyan.dev/ffmpeg/builds/), với [mã nguồn FFmpeg](https://github.com/FFmpeg/FFmpeg).

Xưởng cần **FFmpeg 7 trở lên** (viết và kiểm với 9.1): bước ghép chuyển cảnh dùng tuỳ chọn `-/filter_complex`, FFmpeg 6 của Ubuntu 24.04 báo `Unrecognized option '/filter_complex'`. Trên máy chủ Linux, đặt `ffmpeg` và `ffprobe` bản 9.1 (bản tĩnh `linux64-gpl` của [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases)) vào `.runtime/ffmpeg-9.1-essentials_build/bin/`; Xưởng ưu tiên thư mục này trước FFmpeg của hệ thống.
