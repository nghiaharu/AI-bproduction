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

Giao diện Xưởng dùng chung nhận diện với web B PRODUCTIONS: logo, phông chữ Inter, màu giấy trắng, đá ấm và mực than. Logo, phông chữ và biểu tượng trang nằm trong `workshop/ui/brand/`. Trang đăng nhập nhúng sẵn logo và phông chữ trong chính trang đó, nên khi đặt `XDP_PASSWORD` vẫn không có tệp nào đọc được trước khi đăng nhập.

## Phim của khách: thương hiệu, chất lượng sản phẩm, logo và nhạc

Hồ sơ gửi từ web B Productions mang theo câu trả lời của khách về thương hiệu: sản phẩm, từng điểm mạnh, điều chứng minh chất lượng, vị trí logo, tên thương hiệu, slogan, màu và nhạc. Khi mở dự án, hộp **Thương hiệu, chất lượng sản phẩm và nhạc** dưới dòng thời gian liệt kê các ý này và cho biết dự án đã có logo, đã có nhạc hay chưa.

- **Storyboard**. Model AI nhận các ý trên cùng quy tắc cho phim quảng cáo: sản phẩm xuất hiện sớm và rõ, mỗi điểm mạnh một góc quay cho thấy được bằng hình, kết bằng lời kêu gọi hành động, và không tự thêm chứng nhận, số liệu hay đánh giá mà khách không nêu. Ảnh sản phẩm của khách là ảnh tham chiếu để sản phẩm trong phim giống thật.
- **Logo**. AI không vẽ logo và chữ. Tệp logo của khách giữ nguyên nền trong suốt và được ghép vào phim ở bước **Xuất phim**: ở góc màn hình suốt phim, ở màn hình kết kèm slogan, hoặc cả hai. Web đã đánh dấu sẵn tệp logo khách gửi; với dự án khác, chọn **Nhập tệp → Logo thương hiệu**. Hộp **Xuất phim** chọn sẵn theo ý khách và cho đổi vị trí, góc đặt logo. Màn hình kết dài 2 giây với phim tới 20 giây, 2,5 giây với phim tới 60 giây và 3 giây với phim dài hơn; storyboard chừa sẵn khoảng này để tổng thời lượng đúng yêu cầu của khách. Dự án chưa có tệp logo hiện cảnh báo ở đầu trang, và bản xuất khi đó ghi **Thiếu logo**.
- **Nhạc**. Storyboard viết một **định hướng nhạc nền** (không khí, nhịp, nhạc cụ, chỗ lên xuống) theo lựa chọn của khách, xem ở mục **Âm thanh**. Các clip AI được yêu cầu không tự chèn nhạc, để một bản nhạc chạy liền suốt phim thay vì đứt ở từng chỗ cắt. Nhập bản nhạc với vai trò **Nhạc nền**: lớp nhạc tự lặp, hạ khi lớp thoại phát, chạy tiếp dưới màn hình kết và nhỏ dần trong 1,5 giây cuối. Nếu khách chọn không dùng nhạc, phim chỉ có tiếng hiện trường và lời thoại.
- **Phụ đề tự động** dựng từ dòng thời gian cũng ghép logo như bản xuất thường.

Hồ sơ lập trước khi web có các câu hỏi này vẫn mở được: Xưởng lấy tên dự án làm sản phẩm, và khi có tệp logo thì mặc định thêm màn hình kết (phim cho feed mạng xã hội thêm cả logo ở góc màn hình).

## Phim của khách: đề bài sản xuất, đối chiếu yêu cầu và nơi đăng

Khi hồ sơ từ web vào Xưởng, dự án mở sẵn một **đề bài sản xuất** thay cho bản brief ngắn. Xưởng dựng đề bài từ câu trả lời đã xác nhận của khách, gồm tám phần và một phụ lục:

1. **Phim cần đạt**: loại video, ngành, thành phẩm (khung hình, thời lượng, bao nhiêu giây cảnh quay và bao nhiêu giây màn hình kết), mục đích, người xem, nơi đăng.
2. **Nội dung phải có trong phim**: mỗi ý của khách là một mục có mã R1, R2…: phần mở đầu, sản phẩm hoặc chủ đề, từng điểm mạnh, nội dung riêng của loại video (nội dung cần nói, vị trí tuyển, chủ đề đào tạo, sự kiện), điều người xem cần nhớ, điều chứng minh chất lượng, lời kêu gọi hành động, thông tin ghi trên hình.
3. **Mạch phim gợi ý**: số góc quay và độ dài mỗi góc theo model đang chọn; các mốc giây cho mở đầu, nội dung chính, chứng minh và kết, mỗi mốc ghi mã yêu cầu đặt ở đó.
4. **Nguyên tắc theo nơi đăng** (xem bên dưới).
5. **Hình ảnh và thương hiệu**: tư liệu khách gửi, tên thương hiệu, màu, logo đã có hay chưa và ghép ở đâu.
6. **Âm thanh**: ngôn ngữ, giọng đọc, nhạc khách chọn.
7. **Khách chưa nêu**: những điều khách để trống, để người làm không tự thêm.
8. **Tiêu chí duyệt** storyboard và phim.

Phụ lục chép nguyên các mục câu trả lời đã xác nhận trong hồ sơ.

Đề bài hiện trong hộp **Lập storyboard với AI** và sửa được trước khi lập. Danh sách yêu cầu, quỹ thời gian và mạch phim trong prompt gửi model được tính lại từ cài đặt hiện tại của dự án mỗi lần lập, nên đổi thời lượng hay model thì storyboard theo số mới.

- **Storyboard phải trả lời từng yêu cầu.** Prompt đi theo thứ tự: quỹ thời gian, mạch phim, danh sách yêu cầu, chuẩn chi tiết của mỗi góc quay (cỡ cảnh, ống kính, góc máy, ánh sáng, hậu cảnh, chuyển động theo từng giây, khung hình kết, tiêu chí duyệt), bảng đối chiếu, chữ ghép và gợi ý khi đăng, rồi tự kiểm. Với phim của khách, góc quay nào viết phần bố cục hoặc chuyển động dưới 30 ký tự thì storyboard bị từ chối và cần lập lại.
- **Hộp Yêu cầu của khách trong phim** dưới dòng thời gian cho biết mỗi mục nằm ở góc quay nào; bấm mã góc để mở góc đó. Mục storyboard chưa thể hiện được đánh dấu đỏ, và dòng **Storyboard chờ duyệt** nhắc các mã còn thiếu. Xưởng không khóa nút duyệt: người duyệt quyết định sửa góc, lập lại hay chấp nhận. Bảng chi tiết của mỗi góc có mục **Yêu cầu của khách ở góc này**, và prompt tạo clip của góc đó ghi rõ góc phải cho thấy điều gì. Góc đầu và góc cuối có thêm yêu cầu riêng: góc đầu vào thẳng chủ thể, góc cuối dừng ở khung hình gọn để nối sang màn hình kết.
- **Nguyên tắc theo nơi đăng.** Xưởng xếp phim vào một trong ba nhóm theo nơi khách đăng, khung hình và thời lượng:
  - *Video ngắn trên feed* (TikTok, Reels, Shorts, Zalo, Facebook, Instagram; phim dọc hoặc dài tới 90 giây): khung hình đầu là hook, thấy sản phẩm hoặc vấn đề của người xem trong 1 đến 3 giây; cứ 2 đến 3 giây có hình mới hoặc thông tin mới; dồn về một điểm rơi gần cuối; có một điều đáng lưu hoặc gửi cho bạn bè; không xin like, follow; hình gốc. Phim không có màn hình kết thì góc cuối có thể khớp góc đầu để lượt xem lại chạy liền.
  - *Video người xem chủ động mở* (YouTube, video ngang dài): thấy kết quả hoặc hình ảnh chính trong 15 giây đầu (phim ngắn thì sớm hơn), không mở bằng đoạn giới thiệu logo, tiêu đề và thumbnail đúng với nội dung, cứ 20 đến 30 giây có một lý do mới để xem tiếp.
  - *Phim xem có chủ đích* (website, sự kiện, gửi khách, nội bộ): ưu tiên rõ ràng, mỗi cảnh một ý.
- **Hộp Chữ ghép và gợi ý khi đăng** (dưới dòng thời gian và ở mục **Bản xuất**): storyboard viết sẵn từng dòng chữ cần ghép kèm số góc quay (chứng nhận, số liệu, lời kêu gọi, thông tin liên hệ, đúng nguyên văn của khách), caption hoặc tiêu đề, từ khóa, hashtag, ảnh bìa hoặc thumbnail. Nút **Sao chép** chép cả phần này. Xưởng chỉ tự ghép logo và slogan; các dòng chữ khác do người dựng thêm sau khi xuất. Phần **Nhắc khi đăng** ghi các việc cần kiểm: bật nhãn nội dung do AI tạo, không dùng hashtag chung chung, xem biểu đồ giữ chân sau khi đăng.

Các nguyên tắc theo nơi đăng lấy từ tài liệu cơ chế xếp hạng video (TikTok, YouTube, YouTube Shorts) của B Productions ngày 03/12/2026 và nằm trong `workshop/brand.py` (`platform_rules`, `platform_notes`, `posting_reminders`). Khi nền tảng đổi cách xếp hạng thì sửa ở đó.

Dự án của khách lập trước bản này vẫn mở và xuất như cũ; hộp đối chiếu và phần gợi ý khi đăng có nội dung sau khi lập lại storyboard.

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

## Nội dung phim và hậu kỳ cùng Agent

Mở **Nội dung phim** trong dự án, chọn **Soạn phương án** để nhập nội dung hoặc **Soạn cùng Agent**. Với hồ sơ từ Web, Agent thấy các nhánh Phase 2 phù hợp để đề xuất pipeline. Phương án lưu thông điệp, hướng sáng tạo và mỹ thuật, diễn biến và những đoạn hình/âm cần thực hiện. Khi đã thống nhất, chọn **Duyệt phương án** rồi lập storyboard. Lập storyboard mới kiểm tra có đủ phân đoạn đã duyệt theo đúng thứ tự. Sửa phương án tạo bản nháp mới để duyệt lại.

Để làm hậu kỳ, yêu cầu **Agent sản xuất** dùng take có sẵn, lưu edit decisions và xuất thử. Mở **Lượt công cụ** để xem biên nhận, và **Bản xuất** để xem MP4 đã được đưa vào dự án. Dấu vết gọi skill và công cụ được ghi dưới `artifacts/agent-evidence/` trong thư mục dự án.

Trên Windows, Xưởng dùng mặc định một worker cho Remotion khi tìm được trình duyệt hệ thống. Với footage có lỗi lấy frame, dùng bản làm việc CFR bằng FFmpeg và giữ file gốc. Xưởng nhận HyperFrames cài cục bộ tại `.runtime/hyperframes/node_modules`, hoặc đường dẫn CLI được cấu hình qua `XDP_HYPERFRAMES_CLI`. Trong **Pipeline & Skills → Công cụ → Kiểm tra lại**, xác nhận runtime cần dùng đã sẵn sàng.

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

Chạy từ mã nguồn với Python 3.11 trở lên, FFmpeg và FFprobe trong `PATH`. Kiểm thử phần thương hiệu, logo, nhạc, đề bài sản xuất và nguyên tắc theo nơi đăng bằng `python -m pytest tests/workshop -q`. Cài `pip install -r workshop/requirements.txt`, sau đó chạy `python -m workshop serve --port 8767` và mở `http://127.0.0.1:8767/workshop`. Với Node.js và npm, cài Remotion từ lockfile bằng `npm ci --prefix remotion-composer` và cài HyperFrames bằng `npm install --no-save hyperframes@0.10.4` trong thư mục gốc. Các gói FFmpeg đi kèm là [FFmpeg 9.1 Essentials cho Windows](https://www.gyan.dev/ffmpeg/builds/), với [mã nguồn FFmpeg](https://github.com/FFmpeg/FFmpeg).

Xưởng cần **FFmpeg 7 trở lên** (viết và kiểm với 9.1): bước ghép chuyển cảnh dùng tuỳ chọn `-/filter_complex`, FFmpeg 6 của Ubuntu 24.04 báo `Unrecognized option '/filter_complex'`. Trên máy chủ Linux, đặt `ffmpeg` và `ffprobe` bản 9.1 (bản tĩnh `linux64-gpl` của [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases)) vào `.runtime/ffmpeg-9.1-essentials_build/bin/`; Xưởng ưu tiên thư mục này trước FFmpeg của hệ thống.
