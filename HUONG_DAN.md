# 🏮 Chiang Mai Lantern Tracker

Phần mềm này theo dõi **giá vé máy bay Hà Nội / Đà Nẵng ⇄ Chiang Mai** (so sánh giá theo từng hãng) và **tin tức về lễ hội thả đèn Yi Peng**. Khi có thay đổi, nó gửi thông báo cho bạn qua **Telegram**.

Có 2 cách chạy:

| | Chạy trên mạng (GitHub + Cloudflare) | Chạy trên laptop |
|---|---|---|
| Khi tắt laptop | ✅ Vẫn kiểm tra và vẫn báo Telegram | ❌ Ngừng kiểm tra |
| Xem dashboard | Từ điện thoại hoặc bất kỳ đâu (`…pages.dev`) | Chỉ trên laptop: http://127.0.0.1:8787 |
| Sửa ngày bay, giá mục tiêu | Sửa file `config.json` trên GitHub | Trong mục ⚙️ Cài đặt trên dashboard |

---

## A. Cài đặt chạy trên mạng (làm một lần, khoảng 15 phút)

### Bước 1 — Tạo bot Telegram
1. Trong Telegram, tìm **@BotFather** và gửi `/newbot`. Đặt tên bot tuỳ ý, BotFather sẽ gửi cho bạn một **token** (dạng `123456789:AA…`).
2. Mở bot vừa tạo và bấm **Start**.
3. Lấy **chat id** của bạn: mở link dưới đây trên trình duyệt, thay `<TOKEN>` bằng token của bạn.
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   Trong kết quả hiện ra, tìm `"chat":{"id":` — dãy số ngay sau đó là chat id.
   *(Cách khác: chạy `start.bat` rồi bấm **Kết nối** trên dashboard. Token và chat id sẽ được lưu vào file `secrets.json`.)*

### Bước 2 — Lấy thông tin Cloudflare
1. Đăng nhập https://dash.cloudflare.com (tài khoản miễn phí là đủ).
2. **Account ID**: vào **Workers & Pages**. Account ID hiện ở cột bên phải (hoặc trong menu ⋯ → Copy account ID).
3. **API token**: bấm vào ảnh đại diện → **My Profile** → **API Tokens** → **Create Token** → **Create Custom Token**.
   - Permissions: `Account` · `Cloudflare Pages` · `Edit`
   - Bấm **Continue to summary** → **Create Token**, rồi copy token lại.

### Bước 3 — Nhập 4 "secret" vào GitHub
Vào repo trên GitHub → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Tạo lần lượt:

| Tên secret | Giá trị |
|---|---|
| `TELEGRAM_BOT_TOKEN` | token bot ở bước 1 |
| `TELEGRAM_CHAT_ID` | chat id ở bước 1 |
| `CLOUDFLARE_API_TOKEN` | API token ở bước 2 |
| `CLOUDFLARE_ACCOUNT_ID` | Account ID ở bước 2 |

### Bước 4 — Chạy lần đầu
Vào tab **Actions** → chọn **Chiang Mai tracker** → bấm **Run workflow**. Khoảng 3 phút sau:
- Telegram báo “Bắt đầu theo dõi tin lễ hội…”.
- Dashboard có tại **https://chiangmai-tracker.pages.dev**. Nếu tên này đã có người dùng, Cloudflare sẽ thêm đuôi; bạn xem địa chỉ chính xác trong Cloudflare → Workers & Pages.

### Bước 5 (nên làm) — Khoá dashboard, chỉ mình bạn xem được
Mặc định ai có link cũng xem được dashboard. Để chỉ email của bạn đăng nhập được:
1. Cloudflare → **Zero Trust**. Lần đầu bạn sẽ được yêu cầu chọn tên team và gói **Free**.
2. **Access** → **Applications** → **Add an application** → **Self-hosted**.
3. Domain: `chiangmai-tracker.pages.dev`. Policy: **Allow**, Include → **Emails** → nhập email của bạn.
4. Từ giờ, khi mở dashboard, Cloudflare gửi mã đăng nhập vào email của bạn.

### Bước 6 (nên làm) — Sửa cài đặt ngay trên dashboard
Làm bước này thì bạn đổi được ngày bay, giá mục tiêu… và bấm **▶ Kiểm tra ngay** ngay trên dashboard, kể cả trên điện thoại, không cần mở GitHub.

1. **Tạo token GitHub chỉ dùng cho repo này:** vào https://github.com/settings/personal-access-tokens/new
   - Token name: `chiangmai-dashboard`. Expiration: chọn thời hạn dài, ví dụ 1 năm. Hết hạn thì bạn tạo token mới.
   - Repository access: **Only select repositories**, chọn **chiangmai-tracker**.
   - Permissions → Repository permissions: **Contents** chọn *Read and write*, **Actions** chọn *Read and write*.
   - Bấm **Generate token**, rồi copy token.
2. Vào repo → Settings → Secrets and variables → Actions, thêm 2 secret:

   | Tên secret | Giá trị |
   |---|---|
   | `DASHBOARD_GH_TOKEN` | token vừa tạo |
   | `DASHBOARD_PASSWORD` | mật khẩu tự đặt để mở khoá chức năng sửa (nên từ 12 ký tự trở lên) |

3. Vào Actions → **Run workflow** một lần. Từ đó, trên dashboard sẽ có ô **Mật khẩu dashboard**. Nhập một lần và tick “Ghi nhớ trên thiết bị này”.

Người khác có link dashboard vẫn chỉ xem được, không sửa được nếu không biết mật khẩu.

### Dùng hằng ngày
- **Kiểm tra ngay**: trên dashboard bấm **▶ Kiểm tra ngay**.
- **Đổi ngày bay / giá mục tiêu**: mở **⚙️ Cài đặt theo dõi** trên dashboard, sửa rồi bấm **Lưu cài đặt**. Khoảng 2–3 phút sau, trang tự cập nhật với kết quả mới.
- Nếu chưa làm bước 6, nút **✏️ Sửa ngày bay** sẽ mở trang sửa file `config.json` trên GitHub. Ở đó ngày viết dạng `"2027-11-12"`, sửa xong bấm **Commit changes**.
- Tin tức được kiểm tra mỗi 3 giờ, giá vé mỗi 6 giờ. Lịch chạy của GitHub có thể trễ 10–30 phút, đó là bình thường.

---

## B. Chạy trên laptop (không bắt buộc)

1. Nhấp đúp **`start.bat`**. Lần đầu, phần mềm tự cài thư viện (khoảng 1 phút) rồi mở trình duyệt.
2. Kết nối Telegram ngay trên dashboard.
3. Muốn phần mềm tự chạy ngầm khi bật máy, nhấp đúp **`autostart-on.bat`**. Để tắt, nhấp đúp **`autostart-off.bat`**.

⚠️ Đã chạy trên mạng rồi thì **không cần** chạy trên laptop nữa. Nếu chạy cả hai, bạn sẽ nhận mỗi thông báo hai lần.

---

## Khi nào bạn nhận thông báo Telegram?

| Thông báo | Khi nào |
|---|---|
| 🎉 **Vé đã mở bán** | Lần đầu tìm thấy chuyến bay cho một ngày bạn theo dõi |
| 📉 **Giá giảm** | Giá rẻ nhất thấp hơn mức thấp nhất từng thấy ít nhất 3% |
| 🎯 **Đạt giá mục tiêu** | Giá một chiều xuống dưới mức bạn đặt (mặc định 5.000.000₫) |
| 🏮 **Tin lễ hội mới** | Có bài báo mới về Yi Peng / thả đèn Chiang Mai (tiếng Việt, Anh, Thái). Tin nhắc đến lịch, vé, năm 2027, huỷ hoặc cấm thả đèn được đánh dấu ❗ |

Mỗi tin nhắn về giá vé đều kèm giá của các hãng khác để bạn so sánh.

## Lưu ý

- **Yi Peng 2027 dự kiến khoảng giữa tháng 11/2027**, chưa có lịch chính thức. Phần mềm đang theo dõi chiều đi 11–13/11/2027 và chiều về 15–17/11/2027. Khi có tin chốt ngày, nhớ sửa lại.
- **Vé tháng 11/2027 chưa mở bán**, nên bảng giá đang hiện “Chưa mở bán”. Các hãng thường mở bán khoảng 11 tháng trước ngày bay (khoảng tháng 12/2026).
- Giá lấy từ **Google Flights**: vé một chiều, hạng phổ thông, 1 người lớn. Đây là cách đọc không chính thức, nên đôi khi Google chặn máy chủ của GitHub và một lượt kiểm tra báo “Lỗi”. Lượt sau thường sẽ chạy lại bình thường.
- Giá của hãng giá rẻ (Thai AirAsia, VietJet…) thường **chưa gồm hành lý ký gửi**.

## Các file

- `config.json`: ngày bay, sân bay, giá mục tiêu. Không chứa thông tin bí mật.
- `secrets.json`: token Telegram khi chạy trên laptop. File này **không** được đưa lên GitHub.
- `.github/workflows/tracker.yml`: lịch chạy trên GitHub Actions.
- Dữ liệu lịch sử giá được lưu ở nhánh `data` của repo (chỉ giữ bản mới nhất).
