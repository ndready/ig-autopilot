# Kênh TikTok "Mổ xẻ 90s": video phân tích tự động

Mỗi ngày lúc 16:17 (giờ Việt Nam), workflow **tiktok - make and send today's video** làm một video dọc 60-90 giây:

| Bước | Việc gì | Code |
|---|---|---|
| 1. Chủ đề | Claude tìm tin kinh tế/doanh nghiệp/chính sách Việt Nam 7 ngày qua, chọn một câu hỏi "vì sao", đọc nguồn gốc | `autopilot/tiktok/brain.py` `topic()` |
| 2. Kịch bản | 7-10 beats: lời đọc + một cảnh trên màn hình (câu hỏi, số lớn, biểu đồ cột, so sánh, cơ cấu, mảnh ghép, chuỗi nhân quả, mốc thời gian, trích tài liệu, kết luận) | `script()` |
| 3. Kiểm chứng | Một lượt gọi riêng, có web search, kiểm lại từng con số; sai thì sửa, không kiểm được thì bỏ hoặc ghi "Số minh họa" | `check()` |
| 4. Giọng đọc | Giọng AI tiếng Việt, phụ đề sáng từng chữ theo giọng | `autopilot/tiktok/voice.py` |
| 5. Dựng hình | HTML động → 1080x1920, 30 fps, chừa vùng giao diện TikTok | `design/tiktok/player.html`, `render.mjs` |
| 6. Gửi TikTok | Vào hộp nháp TikTok (bạn bấm Đăng) hoặc tự đăng khi đã qua audit | `autopilot/tiktok/api.py` |
| 7. Báo cáo | Issue GitHub "TikTok <ngày>: <chủ đề>": link tải video, caption để dán, kết quả kiểm chứng, nguồn | `tiktok issue` |

Video không lưu trong git (nặng). Mỗi video nằm ở GitHub Release `tiktok-<ngày>`; kịch bản, caption, ảnh bìa nằm ở `queue_tiktok/<ngày>/`.

## Bắt đầu ngay (chưa cần TikTok API)

1. Sửa `config/tiktok.yaml`: `handle` = username TikTok của kênh (hiện ở góc video). Có thể đổi `series`, `pillars`, `post_time`.
2. Actions → **tiktok - make and send today's video** → Run workflow.
3. Khoảng 10 phút sau có Issue mới: tải video, dán caption, đăng tay trong app TikTok (~30 giây).

Không cần secret mới: dùng `ANTHROPIC_API_KEY` đã có. Giọng mặc định là giọng Edge `vi-VN-NamMinhNeural`, miễn phí, không cần key.

### Giọng đọc

`voice.provider` trong `config/tiktok.yaml`. Nếu giọng chọn bị lỗi, hệ thống thử lần lượt `fallback`.

| provider | Chất lượng | Cần gì |
|---|---|---|
| `edge` (mặc định) | Tốt, tự nhiên | Không cần key. Đây là dịch vụ đọc của trình duyệt Edge, Microsoft không cam kết cho dùng tự động, có thể ngừng bất cứ lúc nào |
| `fpt` | Rất tự nhiên, giọng Việt bản địa | Secret `FPT_TTS_API_KEY` (console.fpt.ai), `fpt_voice`: leminh, banmai, thuminh, giahuy... |
| `elevenlabs` | Tốt nhất, chọn được giọng riêng | Secret `ELEVENLABS_API_KEY` + `ELEVENLABS_VOICE_ID` (chọn giọng tiếng Việt trong Voice Library) |
| `piper` | Kém: đọc sai một số từ ("ưu đãi") | Không cần gì, chạy offline. Chỉ là phương án cuối; issue sẽ cảnh báo khi phải dùng giọng này |

## Kết nối TikTok để tự gửi video (làm một lần)

TikTok chỉ cho app gọi API sau khi app được duyệt. Các trang cần cho việc duyệt đã có sẵn trên GitHub Pages của repo:

- Trang chủ app: `https://ndready.github.io/ig-autopilot/tiktok/`
- Privacy Policy: `https://ndready.github.io/ig-autopilot/tiktok/privacy.html`
- Terms of Service: `https://ndready.github.io/ig-autopilot/tiktok/terms.html`
- Redirect URI: `https://ndready.github.io/ig-autopilot/tiktok/callback.html`

(Các trang lên mạng sau lần deploy Pages kế tiếp, tức lần publish Instagram kế tiếp, hoặc chạy tay workflow **pages**.)

1. Vào **developers.tiktok.com**, đăng nhập, **Manage apps → Connect an app**.
2. Điền thông tin app: tên (ví dụ "Mổ xẻ 90s Publisher"), icon, category, mô tả; Terms và Privacy URL như trên; platform **Web**, website URL là trang chủ app ở trên.
   Nên thêm email liên hệ thật vào `site/tiktok/privacy.html` và `terms.html` trước khi nộp.
3. **Add products**: **Login Kit** (Redirect URI như trên) và **Content Posting API**. Scopes: `user.info.basic`, `video.upload`, `video.publish`.
4. **Sandbox** (để quay video demo): tạo sandbox, thêm tài khoản TikTok của kênh vào *Target users*.
   Thêm secret `TIKTOK_CLIENT_KEY` và `TIKTOK_CLIENT_SECRET` (lấy từ sandbox) rồi làm bước 6.
   Quay màn hình toàn bộ luồng: mở link đăng nhập → Cho phép → trang callback → chạy workflow → video xuất hiện trong TikTok.
5. **Submit for review** kèm video demo đó. TikTok ghi là duyệt mất từ vài ngày đến 2 tuần. Có thể bị từ chối vì là công cụ dùng riêng cho một tài khoản;
   khi đó vẫn đăng tay từ link tải mỗi ngày như phần "Bắt đầu ngay".
6. Khi app được duyệt: đổi 2 secret sang client key/secret production, rồi:
   - Actions → **tiktok-auth - connect TikTok** → Run workflow, để trống ô code. Mở phần Summary của lần chạy, bấm link đăng nhập TikTok, đăng nhập đúng tài khoản kênh, bấm Cho phép.
   - TikTok mở trang callback có mã. Sao chép mã, chạy lại **tiktok-auth** và dán mã vào ô code (mã hết hạn sau vài phút).
   - Token được lưu mã hóa ở `data/tiktok_token.enc` và tự gia hạn; một năm sau mới cần làm lại bước này.

Từ đó, mỗi ngày video tự vào **hộp thư TikTok** (thông báo "video đã sẵn sàng"): mở, dán caption từ Issue, chọn ảnh bìa, đăng lúc ~19:30.

## Tự đăng 100%

Trong dashboard app, xin **audit Content Posting API (Direct Post)**. Trước khi qua audit, mọi bài đăng thẳng bị TikTok ép thành riêng tư.
Khi audit được duyệt: đặt `publish.mode: direct` trong `config/tiktok.yaml`. Video sẽ tự đăng công khai và tự gắn nhãn nội dung AI (`disclose_ai`).

## Sửa tay một video

Sửa `queue_tiktok/<ngày>/script.json` (lời đọc ở `say`, hình ở `scene`) rồi chạy workflow với **force** để dựng lại (giữ nguyên phần đã sửa).
Muốn bỏ hẳn video hôm nay và làm chủ đề khác: chạy với **new_topic**.
Chạy trên máy: `python -m autopilot tiktok render --script queue_tiktok/<ngày>/script.json`.
Mẫu kịch bản đầy đủ: `design/tiktok/examples/vay-mua-nha.json`.
