# Threads Video Tool 🎬

Biến một bài viết dạng thread (bài chính + bình luận) thành **video dọc 9:16** có giọng đọc AI tiếng Việt, chạy hoàn toàn trên **GitHub Actions**: không cần cài gì lên máy.

Mỗi bài/bình luận hiện thành một thẻ bài viết trên nền màu (hoặc video/ảnh nền của bạn), giọng đọc AI đọc nội dung, có thể thêm nhạc nền. Kết quả là file MP4 1080×1920 để đăng TikTok, Reels, Shorts.

## Trang soạn video
Có một trang web để gõ bài, xem trước thẻ và gửi sang GitHub bằng một nút: `docs/index.html` (mở bằng trình duyệt).

## Cách dùng nhanh

### Cách 1: Viết kịch bản (khuyên dùng)
1. Vào thư mục `scripts/`, bấm **Add file → Create new file**, đặt tên ví dụ `scripts/bai-1.txt`.
2. Dán nội dung theo mẫu bên dưới, bấm **Commit changes**.
3. Đợi 1 đến 3 phút, vào mục **Releases** của repo (https://github.com/thangtx1106-boop/threads-video-tool/releases): video mới nhất nằm trên cùng, bấm file `.mp4` là tải thẳng về máy.

Mỗi lần thêm hoặc sửa file trong `scripts/`, video được tạo tự động.

### Cách 2: Bấm nút
Tab **Actions** → **Tạo video** → **Run workflow**, rồi điền một trong ba ô:
- tên file kịch bản (vd `scripts/vi-du.txt`),
- link bài Threads (chỉ lấy được bài chính, Threads đôi khi chặn),
- hoặc nội dung nhanh: `@an: Câu hỏi của tôi... || @binh: Câu trả lời...`

## Định dạng kịch bản

```text
# Dòng bắt đầu bằng # là ghi chú
title: Tên video
voice: vi-VN-HoaiMyNeural      # hoặc vi-VN-NamMinhNeural, hoặc none (không đọc)
rate: +10%                      # tốc độ đọc
theme: dark                     # dark hoặc light
background:                     # bỏ trống = chọn ngẫu nhiên trong assets/backgrounds, none = nền màu
music:                          # bỏ trống = chọn ngẫu nhiên trong assets/music, none = không nhạc

---
@ten.nguoi.dang ✓
time: 2 giờ
likes: 12,4K
replies: 856
Nội dung bài chính. Có thể nhiều dòng, có emoji 😭

---
@nguoi.binh.luan
likes: 3,2K
Nội dung bình luận thứ nhất.
```

- Mỗi khối ngăn cách bằng dòng `---` là một thẻ trong video.
- Dấu `✓` sau tên là tích xanh.
- `time`, `likes`, `replies`, `avatar` (đường dẫn ảnh trong repo), `speak` (câu đọc khác với chữ hiển thị) đều tùy chọn.

## Nền và nhạc
- Trong kịch bản ghi `background: <link>` để dùng video nền từ link YouTube, TikTok hoặc link `.mp4` trực tiếp (tương tự `music: <link>`). Ghi tên file để dùng file trong repo.
- Bỏ video nền (`.mp4`) hoặc ảnh vào `assets/backgrounds/`, nhạc (`.mp3`) vào `assets/music/`. Tool tự chọn ngẫu nhiên và tự cắt về khung dọc.
- Chỉ dùng video/nhạc bạn có quyền sử dụng.

## Tự động lấy bài hot và đăng TikTok / YouTube
Bấm đúp **tu-dong.bat**: tool tự tìm bài Threads đang hot (tự lọc theo từ khóa đang hot ở Việt Nam), tạo video và đăng. Có thêm: đọc view sau 24 giờ để làm Phần 2/3 và loại chủ đề ít view, bỏ qua bài nhạy cảm, đăng chéo TikTok ↔ YouTube, nhiều kênh, bot Telegram báo cáo cuối ngày và duyệt 1 chạm.
Kết nối tài khoản bằng **ket-noi.bat**, đặt giờ chạy bằng **cai-lich.bat**. Chi tiết từng bước: [HUONG-DAN-TU-DONG.md](HUONG-DAN-TU-DONG.md).

## Chạy trên máy tính (localhost)
Windows: bấm đúp **start.bat**. Lần đầu tool tự cài thư viện và font (cần có Python 3.10 trở lên), rồi mở http://localhost:8765 trong trình duyệt.
Video lưu ở thư mục `out/`. Video nền bỏ vào `assets/backgrounds/`, nhạc vào `assets/music/`.

Máy khác: `pip install -r requirements.txt` rồi `python server.py`.

## Chạy bằng dòng lệnh (tùy chọn)
```bash
pip install -r requirements.txt   # cần ffmpeg
python src/make_video.py scripts/vi-du.txt -o out/vi-du.mp4
```
