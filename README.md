# ig-autopilot

Hệ thống tự chạy một kênh Instagram ngách, dựa trên 13 skill trong plugin `ig-agent`
(thư mục `skills/`). Sau khi setup một lần (~60 phút), mọi thứ chạy trên GitHub Actions:

| Khi nào | Việc gì | Skill dùng |
|---|---|---|
| Chủ nhật 20:00 (giờ VN) | Đọc số liệu kênh → quét tài khoản cùng ngách tìm bài outlier → lên lịch tuần → viết 6 bài (reel + carousel) → render ảnh/video → xếp lịch → mở Issue báo cáo tuần | ig-audit data, ig-viral, ig-plan, ig-reel, ig-carousel, ig-caption, ig-human, ig-comment |
| Mỗi 30 phút | Bài nào tới giờ thì đăng (theo giờ của khán giả), 2h sau đăng story giới thiệu | (publish) |
| Mỗi 2 giờ | Trả lời comment mới trên bài của mình, bỏ qua spam | ig-reply |
| Ngày 1 hằng tháng | Audit: cái gì hiệu quả, luật cho tháng sau (planner tự áp dụng), chấm điểm profile + gợi ý bio | ig-audit, ig-profile |

Việc duy nhất anh làm tay (tuỳ chọn, ~10 phút/tuần): mở Issue tuần, bấm link và dán
comment soạn sẵn vào 10 tài khoản. Instagram cấm bot comment/DM vào tài khoản người khác,
nên phần này cố ý để thủ công.

**TikTok (kênh tiếng Việt "Mổ xẻ 90s"):** mỗi ngày 16:17 tự làm một video phân tích 60-90 giây
(chủ đề → kịch bản → kiểm chứng số liệu → giọng AI → dựng hình) và gửi lên TikTok. Hướng dẫn: [docs/TIKTOK.md](docs/TIKTOK.md).

## Ngách mặc định

"Money habits" tiếng Anh cho người 22-35 lương bình thường: faceless (không cần lộ mặt),
carousel + text reel, kiếm tiền qua link-in-bio (sản phẩm số / affiliate). Đổi ngách,
giọng văn, màu, giờ đăng, đối thủ: chỉ sửa `config/niche.yaml`.

## Setup

### 1. Instagram + Facebook (15 phút)
1. Tạo tài khoản Instagram mới cho kênh → Settings → Account type → **Professional (Creator)**.
2. Tạo một Facebook Page (tên kênh) và liên kết Page với tài khoản Instagram
   (Instagram → Settings → Accounts Center hoặc Page settings → Linked accounts).

### 2. Meta app + token (20 phút)
1. Vào developers.facebook.com → My Apps → Create app → loại **Business**.
2. Add product **Instagram** → chọn "API setup with Facebook login".
3. Mở **Graph API Explorer**, chọn app vừa tạo, Generate User Token với quyền:
   `instagram_basic, instagram_content_publish, instagram_manage_comments,
   instagram_manage_insights, pages_show_list, pages_read_engagement, business_management`.
4. Đổi sang long-lived token (Access Token Debugger → "Extend Access Token").
5. Trong Explorer, dán long-lived token, gọi `me/accounts` → lấy `access_token` của Page
   (token Page lấy từ long-lived user token **không hết hạn**) → đây là `IG_ACCESS_TOKEN`.
6. Gọi `{page-id}?fields=instagram_business_account` → lấy `id` → đây là `IG_USER_ID`.

App để ở chế độ Development là đủ, vì anh là admin của app và chủ tài khoản: không cần App Review.

### 3. Claude API key (3 phút)
console.anthropic.com → API Keys → tạo key → đây là `ANTHROPIC_API_KEY`. Nạp ít credit;
mỗi tuần khoảng 10-12 lần gọi model.

### 4. GitHub (15 phút)
1. Tạo repo **public** tên `ig-autopilot`, upload toàn bộ thư mục này
   (public để dùng GitHub Pages + Actions miễn phí; Pages là nơi Instagram tải ảnh/video về).
2. Settings → Pages → Source: **GitHub Actions**.
3. Settings → Secrets and variables → Actions → thêm 3 secret:
   `ANTHROPIC_API_KEY`, `IG_USER_ID`, `IG_ACCESS_TOKEN`.
4. Sửa `config/niche.yaml`:
   - `account.handle`: username Instagram
   - `automation.media_base_url`: `https://<github-username>.github.io/ig-autopilot`
   - `competitors`: 8-20 tài khoản cùng ngách (phải là Business/Creator)
   - `offer`: link-in-bio của anh (lead magnet hoặc sản phẩm)
5. Settings → Actions → General → Workflow permissions: **Read and write**.

### 5. Chạy lần đầu
1. Actions → **test - dry run** → Run workflow (không cần key, kiểm tra mọi thứ chạy).
2. Actions → **weekly - plan, write, render** → Run workflow với `start = today`.
3. Mở tab Issues để xem lịch tuần. Bài đầu tiên tự đăng đúng giờ slot gần nhất.
4. Dán bio gợi ý từ skill `/ig-profile` vào app (API không sửa được bio).

## Theo dõi
- **Issues**: báo cáo tuần (lịch đăng, swipe file outlier, danh sách comment) và báo cáo tháng.
- **queue/**: mỗi bài một thư mục (`post.json` = caption, hook, điểm, trạng thái).
- Muốn sửa/bỏ một bài trước giờ đăng: sửa `caption` hoặc đổi `status` thành `skip` trong `post.json`.
- Bài lỗi tự thử lại tối đa 3 lần; lỗi ghi ở trường `error`.

## Giới hạn cần biết
- Đối thủ: API chỉ cho xem like + comment (không có view) của tài khoản Business/Creator,
  nên "outlier" tính theo tương tác so với trung vị của chính tài khoản đó.
- Không gắn được nhạc trending, sticker story, hay sửa bio qua API.
- GitHub có thể trễ lịch cron vài phút đến ~15 phút giờ cao điểm.

## Chạy thử trên máy
```
pip install -r requirements.txt
AUTOPILOT_DRY=1 python -m autopilot weekly --start today
```
