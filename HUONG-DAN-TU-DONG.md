# Tự động lấy bài hot và đăng video (chạy trên máy tính)

Tool tự làm 3 việc theo giờ bạn đặt:
1. **Tìm bài Threads đang hot**: xem bảng tin Threads và các từ khóa đang hot ở Việt Nam (Google Trends), chọn bài tiếng Việt nhiều tim, nhiều bình luận nhất. Bài đã làm rồi thì không làm lại.
2. **Tạo video** như bình thường (bài chính + bình luận nhiều tim nhất). Video lưu trong thư mục `out`.
3. **Đăng lên TikTok và YouTube Shorts.**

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
Muốn tắt: chạy lại **cai-lich.bat** và gõ `tat`, hoặc sửa `bat: no` trong `auto\cau-hinh.txt`.

## Tìm theo chủ đề (tùy chọn)
Threads thường bắt đăng nhập mới cho tìm kiếm. Nếu muốn tìm theo chủ đề riêng (dòng `chu_de:`) hoặc muốn tìm theo từ khóa hot kỹ hơn: bấm đúp **ket-noi.bat**, chọn **3**, đăng nhập Threads trong cửa sổ hiện ra rồi đóng cửa sổ. Nên dùng một tài khoản Threads phụ.

## Hỏi nhanh
- **Muốn làm lại một bài đã làm?** Mở `auto\da-lam.txt`, xóa dòng của bài đó.
- **Muốn làm đúng một bài?** Mở cửa sổ lệnh trong thư mục tool, gõ: `tu-dong.bat --url <link bài Threads>`
- **Chỉ tạo video, không đăng?** `tu-dong.bat --dry-run`
- **Không tìm được bài nào?** Hạ `tim_toi_thieu` (vd 200) hoặc tăng `bai_moi_trong_gio`, hoặc thêm vài tài khoản vào `tai_khoan:`.
- Chỉ dùng nội dung bạn được phép đăng lại; nên ghi nguồn (tên tác giả có sẵn trong video và chú thích `{tac_gia}`).
