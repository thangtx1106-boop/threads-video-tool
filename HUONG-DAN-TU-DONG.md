# Tự động lấy bài hot và đăng video (chạy trên máy tính)

Tool tự làm 3 việc theo giờ bạn đặt:
1. **Tìm bài Threads đang hot**: xem bảng tin Threads và các từ khóa đang hot ở Việt Nam (Google Trends), chọn bài tiếng Việt nhiều tim, nhiều bình luận nhất. Bài đã làm rồi thì không làm lại.
2. **Tạo video** như bình thường (bài chính + bình luận nhiều tim nhất). Video lưu trong thư mục `out`.
3. **Đăng lên TikTok và YouTube Shorts** (một hoặc nhiều kênh), có thể **duyệt 1 chạm qua Telegram** trước khi đăng.

Thêm nữa, mỗi lần chạy tool còn:
- **Đọc lượt xem** video đã đăng hơn 24 giờ (qua API chính thức của YouTube/TikTok). Video vượt ngưỡng viral thì tự làm **Phần 2, Phần 3** (lấy bình luận mới của bài gốc; hết bình luận thì AI Claude viết tiếp lời dẫn của kênh, nếu bạn bật). Chủ đề nào làm vài video mà ít view thì **tự loại**, chủ đề nhiều view được ưu tiên.
- **Bỏ qua bài nhạy cảm**: bài có từ trong `auto\tu-nhay-cam.txt` không được làm video, không đăng.
- **Đăng chéo** video viral của bạn giữa TikTok và YouTube Shorts.
- **Báo cáo cuối ngày** (view, lỗi, chủ đề tốt/xấu) gửi về Telegram trên điện thoại.

Mọi khóa đăng nhập chỉ lưu trên máy bạn, trong file `auto\khoa.env`. Đừng gửi file này cho ai, đừng dán khóa vào chat.

---

## Bước 1. Chạy thử (chưa cần kết nối gì)
Bấm đúp **tu-dong.bat**. Tool sẽ tìm bài hot, tạo video vào thư mục `out`.
Vì chưa kết nối TikTok/YouTube nên nó chỉ báo "chưa cài khóa, không đăng". Xem kết quả trong cửa sổ đen, hoặc trong thư mục `auto\log`.

Lần chạy đầu tool tạo file **auto\cau-hinh.txt**: mở bằng Notepad để chỉnh (bài tối thiểu bao nhiêu tim, đăng lên đâu, chú thích, giọng đọc...). Mỗi dòng đều có giải thích.

## Bước 2. Kết nối YouTube (khoảng 10 phút, làm một lần)
1. Vào https://console.cloud.google.com/ , đăng nhập đúng tài khoản Google có kênh YouTube. Bấm **Chọn dự án → Dự án mới**, đặt tên gì cũng được, bấm **Tạo**.
2. Ô tìm kiếm trên cùng gõ **YouTube Data API v3**, mở nó, bấm **Bật (Enable)**.
3. Menu trái: **API và dịch vụ → Màn hình xin phép OAuth (OAuth consent screen)** → **Bắt đầu**. Điền tên ứng dụng, email của bạn, chọn **Bên ngoài (External)**, bấm tạo.
4. Trong mục **Đối tượng (Audience)**: bấm **Xuất bản ứng dụng (Publish app)** để chuyển sang **Đang hoạt động (In production)**. Nếu để "Thử nghiệm", khóa sẽ hết hạn sau 7 ngày.
5. Mục **Ứng dụng khách (Clients)** → **Tạo ứng dụng khách** → loại **Ứng dụng dành cho máy tính (Desktop app)** → Tạo. Cửa sổ hiện **Client ID** và **Client secret**, để nguyên đó.
6. Bấm đúp **ket-noi.bat**, chọn **1** (YouTube), dán Client ID, rồi Client secret (gõ không hiện chữ là bình thường).
7. Trình duyệt mở trang Google: chọn tài khoản. Nếu Google báo "ứng dụng chưa được xác minh", bấm **Nâng cao → Đi tới ... (không an toàn)**, vì đây là ứng dụng của chính bạn. Bấm **Tiếp tục / Cho phép**.
8. Cửa sổ đen báo **✅ Đã kết nối YouTube** là xong.

> ⚠️ YouTube khóa video ở chế độ **riêng tư** với các dự án chưa qua kiểm duyệt của YouTube. Nếu video lên ở chế độ riêng tư, bạn mở YouTube Studio để chuyển sang Công khai, hoặc gửi đơn kiểm duyệt miễn phí tại https://support.google.com/youtube/contact/yt_api_form .

## Bước 3. Kết nối TikTok (làm một lần, cần TikTok duyệt app)
1. Vào https://developers.tiktok.com/ , đăng nhập, bấm **Manage apps → Connect an app**, tạo app (chọn loại cá nhân).
2. Trong app: thêm sản phẩm **Login Kit** và **Content Posting API**.
3. Ở **Login Kit**, mục **Redirect URI** thêm đúng dòng này:
   `https://threads-video-tool.vercel.app/tiktok-callback.html`
4. Ở **Scopes**, bật `user.info.basic`, `video.upload`, `video.publish`.
5. Điền mô tả app, bấm **Submit for review**. TikTok thường duyệt trong vài ngày. Trước khi được duyệt, bạn có thể dùng mục **Sandbox** của app (thêm tài khoản TikTok của bạn vào Target users) để thử.
6. Lấy **Client key** và **Client secret** ở trang app.
7. Bấm đúp **ket-noi.bat**, chọn **2** (TikTok), dán Client key và Client secret.
8. Trình duyệt mở trang TikTok: bấm **Cho phép**. Trang tiếp theo hiện một mã: bấm **Sao chép mã**, quay lại cửa sổ đen, dán vào, Enter.
9. Thấy **✅ Đã kết nối TikTok** là xong.

Cách đăng TikTok (dòng `tiktok_cach_dang` trong cấu hình):
- `nhap` (mặc định): video vào **hộp thư TikTok** của bạn. Mở app TikTok, bấm thông báo, thêm nhạc/chỉnh nếu muốn rồi bấm Đăng.
- `thang`: đăng thẳng lên trang cá nhân. Khi app chưa qua kiểm duyệt nội dung (audit) của TikTok, video chỉ ở chế độ **riêng tư** và tài khoản phải đang để riêng tư.

## Bước 4. Đặt giờ chạy tự động
Bấm đúp **cai-lich.bat**, gõ các giờ muốn chạy, ví dụ `08:00 12:00 19:30`, Enter.
Từ đó máy tự chạy vào các giờ đó (máy cần bật và đã đăng nhập Windows; nếu bỏ lỡ thì chạy bù khi bật máy).
**Bật/tắt tự động:** bấm đúp **bat-tat-tu-dong.bat** (mỗi lần bấm đổi trạng thái), hoặc bấm nút trong bot Telegram (`/menu`). Khi tắt, lịch vẫn còn nhưng tool không làm gì. Gỡ hẳn lịch: chạy lại **cai-lich.bat** và gõ `tat`.

## Bước 5. Bot Telegram: báo cáo + duyệt 1 chạm (5 phút)
1. Trên điện thoại mở Telegram, tìm **@BotFather**, gửi `/newbot`, đặt tên bot. BotFather trả về một **token**.
2. Trên máy tính bấm đúp **ket-noi.bat**, chọn **4**, dán token (gõ không hiện chữ là bình thường). Token chỉ lưu trong `auto\khoa.env`, đừng gửi cho ai hay dán vào chat.
3. Mở bot vừa tạo trên điện thoại, bấm **Start**. Cửa sổ đen báo **✅ Đã kết nối Telegram**.

Từ đó:
- Mỗi video làm xong được gửi về Telegram kèm kịch bản và 2 nút **✅ Đăng / ❌ Bỏ**. Tool chờ bạn bấm tối đa `cho_duyet_phut` phút; bấm muộn hơn thì lần chạy sau sẽ đăng. Muốn đăng luôn không cần duyệt: sửa `duyet_qua_telegram: no`.
- Muốn bấm lúc nào cũng đăng ngay: để cửa sổ **nghe-telegram.bat** mở.
- Báo cáo cuối ngày: chạy lại **cai-lich.bat**, nhập giờ chạy rồi giờ báo cáo (mặc định 21:30). Gửi tay: bấm đúp **bao-cao.bat**.
- Gửi `/menu` cho bot để hiện **nút Bật / Tắt tự động** và nút Báo cáo. Gõ tay cũng được: `/tat`, `/bat`, `/baocao`. Tool chỉ nghe lệnh từ đúng tài khoản Telegram của bạn, và đọc lệnh khi đang chạy hoặc khi nghe-telegram.bat mở.

## Bước 6. Vòng lặp view: Phần 2/3, loại chủ đề ít view
- Cần quyền **đọc lượt xem**: chạy lại **ket-noi.bat** cho YouTube (chọn 1) và TikTok (chọn 2) một lần để cấp thêm quyền. TikTok: trong app trên developers.tiktok.com bật thêm scope `video.list` trước khi kết nối lại.
- Các ngưỡng trong `auto\cau-hinh.txt`: `nguong_viral` (mặc định 10.000 view thì làm phần tiếp), `so_phan_toi_da` (3), `nguong_it_view` + `chu_de_xet_sau` (chủ đề có từ 2 video mà trung bình dưới 500 view thì loại).
- **AI viết tiếp (tùy chọn)**: khi bài gốc hết bình luận mới, Claude viết lời dẫn Phần 2/3 do **chính kênh bạn** nói (không giả làm người dùng khác). Cần khóa Claude API: tạo ở https://platform.claude.com/ (tính phí theo lượng dùng, mỗi phần chỉ vài trăm chữ), rồi **ket-noi.bat** chọn **5**. Lần đầu chạy lại **start.bat** để cài thư viện. Không có khóa thì tool chỉ dùng bình luận thật.

## Bước 7. Nhiều kênh và đăng chéo
- **Thêm kênh**: **ket-noi.bat** chọn **6** (YouTube) hoặc **7** (TikTok), đặt tên ngắn như `kenh2`. Kênh phụ dùng chung Client ID/app với kênh chính, chỉ cần đăng nhập đúng tài khoản khi trình duyệt mở. Rồi thêm `youtube:kenh2` vào dòng `dang_len` (hoặc `dang_cheo_len`).
- **Đăng chéo**: sửa `dang_cheo: yes`, ghi nơi nhận vào `dang_cheo_len`. Video tool làm đạt `nguong_dang_cheo` view ở một nơi sẽ được đăng thêm sang nơi kia.
- **Video cũ từng viral** (không do tool làm): API của TikTok/YouTube không cho tải video đã đăng về, nên hãy thả **file gốc** (.mp4) vào thư mục `dang-cheo` trong thư mục tool, kèm file `.txt` cùng tên làm chú thích nếu muốn. Lần chạy sau tool đăng lên `dang_cheo_len` rồi chuyển file sang `dang-cheo\da-dang`. Báo cáo cuối ngày gợi ý video TikTok cũ nào đang nhiều view.
- Chỉ đăng chéo video **của chính bạn**. Mỗi nền tảng tự đánh giá nội dung trùng lặp; tool không chỉnh sửa video để né việc đó.

## Lọc nội dung nhạy cảm
Tool có sẵn danh sách mặc định (`auto\tu-nhay-cam-mau.txt`: bạo lực, tình dục, cờ bạc, lừa đảo, chính trị...). Muốn thêm từ, mở `auto\tu-nhay-cam.txt` bằng Notepad, mỗi dòng một từ; muốn bỏ một từ mặc định, ghi dấu trừ phía trước (vd `-tham nhũng`). Bài chính có từ trong danh sách bị **bỏ qua hoàn toàn**; bình luận có từ đó thì chỉ bỏ bình luận đó. Tool không đổi chữ hay che chữ để lách kiểm duyệt: bài không phù hợp thì đơn giản là không đăng.

## Tìm theo chủ đề (tùy chọn)
Threads thường bắt đăng nhập mới cho tìm kiếm. Nếu muốn tìm theo chủ đề riêng (dòng `chu_de:`) hoặc muốn tìm theo từ khóa hot kỹ hơn: bấm đúp **ket-noi.bat**, chọn **3**, đăng nhập Threads trong cửa sổ hiện ra rồi đóng cửa sổ. Nên dùng một tài khoản Threads phụ.

## Hỏi nhanh
- **Muốn làm lại một bài đã làm?** Mở `auto\da-lam.txt`, xóa dòng của bài đó.
- **Muốn làm đúng một bài?** Mở cửa sổ lệnh trong thư mục tool, gõ: `tu-dong.bat --url <link bài Threads>`
- **Chỉ tạo video, không đăng?** `tu-dong.bat --dry-run`
- **Không tìm được bài nào?** Hạ `tim_toi_thieu` (vd 200) hoặc tăng `bai_moi_trong_gio`, hoặc thêm vài tài khoản vào `tai_khoan:`.
- Chỉ dùng nội dung bạn được phép đăng lại; nên ghi nguồn (tên tác giả có sẵn trong video và chú thích `{tac_gia}`).
