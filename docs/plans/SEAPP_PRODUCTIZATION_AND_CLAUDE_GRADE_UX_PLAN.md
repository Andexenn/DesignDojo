# Kế Hoạch Nâng Cấp DesignDojo Cho Cuộc Thi SEApp
## Định Vị "Tính Chất Mềm" (Software Engineering), Thương Mại Hóa & Trải Nghiệm Chat Chuẩn Industry Standard

> **Mục tiêu:** Đưa DesignDojo từ một hệ thống AI sparring kỹ thuật mạnh thành một **ứng dụng phần mềm thương mại hoàn chỉnh (Production SaaS)** đạt chuẩn đánh giá của cuộc thi **SEApp** — hội tụ đầy đủ chiều sâu Kỹ thuật Phần mềm (Software Engineering), mô hình vận hành/kiếm tiền thực tế, bảo mật đa người dùng, và trải nghiệm hội thoại mượt mà như **Claude.ai / ChatGPT**.
>
> **Nền tảng hiện có đã vận hành:** Next.js + FastAPI + LangGraph 4 chặng + OCI MySQL HeatWave (versioned migrations) + OCI Vault (RAM-only secret injection) + Split-Tunnel OpenVPN (UIT GPU) + Podman (`vm-caddy` + `vm-cloudflared`) + `381` unit tests & `4` bộ Eval suites.

---

## 1. Xác Định "Tính Chất Mềm" (Software Engineering Core) Của Dự Án Trong SEApp

Điểm trừ lớn nhất của các dự án AI tại cuộc thi SEApp là bị giám khảo xếp vào nhóm **"AI Prompt Wrapper"** (gọi API LLM + 1 ô chat mỏng). "Tính chất mềm" của DesignDojo **không nằm ở việc model LLM thông minh tới đâu**, mà nằm ở **hệ thống phần mềm bao quanh để biến LLM bất định thành một sản phẩm tin cậy, kiểm chứng được, đo lường được, an toàn và có thể thương mại hóa**.

### 1.1. So sánh: AI Wrapper vs. DesignDojo (Sản phẩm Kỹ thuật Phần mềm)

| Tiêu chí giám khảo SEApp | AI Wrapper thông thường | DesignDojo (Chuẩn SE) |
| :--- | :--- | :--- |
| **Kiến trúc nghiệp vụ** | 1 prompt dài nhồi lịch sử chat | **State Machine đa tác nhân** (Moderator -> Analyst / Architect / Skeptic / Hiring Grader), quản lý 4 chặng (`Clarify -> High-Level -> Deep Dive -> Wrap-Up`) + cấp đai (`Belt`) |
| **Độ tin cậy dữ liệu** | Mất state khi reload, gửi trùng khi lag | **Checkpointer có Optimistic Concurrency Control**, bảng `interview_idempotency` chống gửi trùng theo `client_turn_id`, versioned MySQL migrations có kiểm checksum |
| **Kiểm thử & Đảm bảo chất lượng** | Test bằng tay, "cảm thấy ổn" | **381 unit/integration tests**, CI tự động, **4 bộ Eval suites** (`frozen`, `dev`, `held_out`, `mq`) tách biệt dữ liệu mù để đo hồi quy hành vi AI |
| **Bảo mật & Multi-tenant** | Lưu key chung hoặc lộ trên server | **Stateless Zero-Persistence BYOK**, Anti-SSRF DNS guard, OCI Vault nạp secret chỉ trên RAM `/dev/shm`, Zero-Trust Cloudflare Tunnel |
| **Quan sát & Vận hành (Observability)** | Không biết chậm ở đâu hay tốn bao nhiêu token | **Full-turn Trace Store** ghi latency, token, model, stage, speaker cho từng lượt -> mở rộng thành Cost & Quality Analytics |
| **Sản phẩm & Thương mại (Cần bổ sung)** | Chưa có user, chưa có quota, chat chờ lâu | **Auth + Multi-device Sync + Persistent Quota/Rate Limit + Credit Ledger / VietQR Billing + Claude-grade Streaming & Artifacts UX** |

### 1.2. Bốn khoảng trống "tính sản phẩm" cần lấp ngay từ codebase hiện tại

Kiểm tra trực tiếp mã nguồn hiện tại cho thấy 4 điểm yếu nếu đem đi chấm SEApp ngay hôm nay:
1. **Chưa có định danh người dùng & đồng bộ đa thiết bị:** Bảng `interview_checkpoints` / `interview_active_sessions` chưa có `owner_user_id`; ở `DEPLOYMENT_MODE=cloud`, `GET /interview/sessions` đang trả về `[]` và lệ thuộc `localStorage` (`frontend/src/lib/session-storage.ts`). Đổi máy hoặc xoá cache là mất phiên.
2. **Rate limiter mới ở mức RAM nội bộ theo IP:** `FreeTierRateLimiter` (`backend/src/designdojo/core/rate_limiter.py`) dùng `dict` trong RAM -> restart container là reset quota, chưa giới hạn theo **user / token budget / gói dịch vụ**, và chưa trả header chuẩn `X-RateLimit-*`.
3. **Chưa có bài toán kinh tế (Monetization & Cost Governance):** Chưa tách biệt quyền lợi giữa khách vãng lai, người dùng miễn phí, người dùng BYOK, và người dùng trả phí (Pro / Credit); chưa có sổ cái đối soát chi phí token & thanh toán.
4. **Trải nghiệm Chat chưa đạt độ mượt chuẩn Claude.ai:** `POST /interview/turn` hiện vẫn là blocking request-response (người dùng nhìn `WaitingAnswerCard` chờ nhiều giây mới thấy toàn bộ câu trả lời); thiếu **SSE token streaming**, **Stop generating**, **Edit/Time-travel checkpoint**, **Claude Artifacts split-pane**, **Search/Rename/Pin**, và **Shareable Scorecard / PDF Report**.

---

## 2. Kiến Trúc Tổng Thể Sau Khi Nâng Cấp

```mermaid
flowchart LR
    User["Trình duyệt / Mobile"] --> CF["Cloudflare Edge\n(HTTPS + WAF + Edge Rate Limit)"]
    CF --> Tunnel["vm-cloudflared\n(Zero-Trust Tunnel)"]
    Tunnel --> Caddy["vm-caddy\n(trusted_proxies + SSE flush)"]
    Caddy --> API["DesignDojo FastAPI\n(Auth · Quota · Billing · SSE Stream)"]

    subgraph CoreSE["Software Engineering Core"]
        API --> Auth["Auth & RBAC\n(OAuth2 / JWT / Guest Upgrade)"]
        API --> Quota["Persistent Quota & Rate Limiter\n(RPM + Daily Turns + Token Budget)"]
        API --> Billing["Monetization & Credit Ledger\n(VietQR/PayOS Webhook + Tiers)"]
        API --> Graph["LangGraph Multi-Agent Engine\n(Streaming + Checkpoints + Idempotency)"]
    end

    Auth --> MySQL[("OCI MySQL HeatWave\n(Users, Sessions, Ledger, Traces)")]
    Quota --> Redis[("Redis 64MB (Optional)\nhoặc MySQL Quota Table")]
    Billing --> MySQL
    Graph --> MySQL
    Graph --> VPN["Split-Tunnel OpenVPN\n(UIT GPU / OpenJev)"]
    Graph --> CloudLLM["Cloud Frontier LLMs\n(OpenRouter / OpenAI / Gemini / BYOK)"]
```

---

## 3. Trụ Cột 1 — Authentication, Multi-Tenant & Bảo Mật Phiên

### 3.1. Trải nghiệm đăng nhập không gây ma sát (Guest-First -> Account Upgrade)
Đặc thù thi SEApp là **ban giám khảo chỉ có 3–5 phút thử app** — nếu bắt đăng ký ngay màn hình đầu tiên sẽ mất điểm trải nghiệm:
- **Chế độ Khách (Guest Trial):** Cho phép vào phỏng vấn thử ngay lập tức (ví dụ tối đa `1` phiên / `5` lượt chat) bằng `guest_token` lưu ở `HttpOnly` cookie.
- **Nâng cấp liền mạch (Seamless Session Claim):** Khi khách bấm **"Đăng nhập để lưu tiến độ & xem Scorecard đầy đủ"**, hệ thống tự động gán toàn bộ `session_id` của khách vào `user_id` vừa đăng nhập (`UPDATE interview_active_sessions SET owner_user_id = ?`).

### 3.2. Lựa chọn kiến trúc Auth
| Phương án | Cơ chế | Ưu điểm cho SEApp |
| :--- | :--- | :--- |
| **A. Native Auth + OAuth2 (Khuyên dùng cho tốc độ)** | Google / GitHub OAuth2 + Email/Password (`Argon2id`) + JWT Access (`15p`) + Rotating `HttpOnly` Refresh Token (`30 ngày`) trong MySQL | Triển khai nhanh, UX gọn trong 1 trang, không phụ thuộc hệ thống ngoài |
| **B. Enterprise SSO qua Keycloak sẵn có trên `ryan-a1`** | Dùng `nextturn-keycloak:8180` (tạo Realm `designdojo`) chuẩn OIDC PKCE | Ghi điểm cực mạnh về **Enterprise IAM / Shared Identity** trên cùng hạ tầng VM |

### 3.3. Chống lỗ hổng IDOR & Đồng bộ đa thiết bị
- Gắn `owner_user_id` (và `guest_id` cho khách chưa đăng nhập) vào `interview_active_sessions`, `interview_checkpoints`, và `traces`.
- Mọi endpoint `GET /interview/{session_id}`, `POST /interview/turn`, `DELETE /interview/{session_id}`, `GET /traces` đều đi qua middleware kiểm tra quyền sở hữu (`403 Forbidden` nếu không phải chủ phiên và không có `share_token` hợp lệ).
- Mở lại `GET /interview/sessions` trong `cloud` mode nhưng **lọc chặt theo `WHERE owner_user_id = current_user.id`** -> đăng nhập trên laptop hay điện thoại đều thấy nguyên lịch sử phỏng vấn.
- **RBAC cơ bản:** `guest`, `free`, `pro`, `admin` (chỉ `admin` xem được trang thống kê hệ thống, chi phí token toàn sàn, và lỗi model).

---

## 4. Trụ Cột 2 — Rate Limiting, Quota & Bảo Vệ Chi Phí Chuẩn Production

Nâng cấp toàn diện `backend/src/designdojo/core/rate_limiter.py` thành hệ thống **3 lớp phòng thủ**:

### 4.1. Kiến trúc Rate Limit 3 lớp
1. **Lớp 1 — Cloudflare Edge (miễn phí trên Dashboard):**
   - Bật **Rate Limiting Rule** chặn IP gửi quá `60 req/phút` vào `/interview/*` và bật **Bot Fight Mode** trước khi gói tin chạm `ryan-a1`.
2. **Lớp 2 — Application Persistent Quota (Redis sidecar `64MB` trên VM hoặc bảng `rate_limit_buckets` / `usage_counters` trên MySQL):**
   - Không bị mất trạng thái khi container restart hay CD redeploy.
   - Kiểm soát đồng thời **3 giới hạn**:
     - **Burst RPM (Requests/phút):** chống spam/script (ví dụ `10 turns/min` cho Free, `30 turns/min` cho Pro).
     - **Quota lượt/buổi theo chu kỳ:** tính theo `user_id` (hoặc `guest_id + IP`), reset tự động theo ngày/tháng.
     - **Token Budget Ceiling:** cộng dồn trực tiếp `prompt_tokens + completion_tokens` từ `Trace` vào hạn mức tháng của user để không bị 1 câu hỏi dài đốt hết ngân sách server.
   - Trả về đúng chuẩn HTTP industry:
     - Status `429 Too Many Requests`
     - Headers: `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`
     - Body JSON có cấu trúc: `{"code": "QUOTA_EXCEEDED", "reason": "daily_turns", "reset_at": "...", "upgrade_options": ["pro", "byok"]}`.
3. **Lớp 3 — Active-Turn Concurrency Lock:**
   - Mỗi `session_id` chỉ được phép chạy tối đa **1 turn in-flight** tại một thời điểm (kết hợp `client_turn_id` trong bảng `interview_idempotency`) -> chống double-click hoặc mở 2 tab spam cùng lúc.

### 4.2. Trải nghiệm người dùng khi sắp hết quota (chuẩn Claude.ai)
- Hiển thị **Usage Meter** nhỏ gọn ở góc dưới Sidebar (ví dụ: *"Còn 12/20 lượt hôm nay · Reset sau 5h 14p"*).
- Khi chạm hạn mức, thay vì báo lỗi đỏ khó hiểu, hiển thị thẻ gọn gàng với **2 lựa chọn tích cực**:
  1. **Nạp Credit / Nâng cấp Pro** để tiếp tục ngay.
  2. **Chuyển sang BYOK (OpenRouter / API Key riêng)** — miễn phí hạ tầng, không bị giới hạn lượt từ DesignDojo.

---

## 5. Trụ Cột 3 — Monetization & Mô Hình Kinh Doanh (Chuẩn SaaS Cho SEApp)

### 5.1. Thiết kế 4 tầng sản phẩm (Tiers) rõ ràng & thuyết phục giám khảo

| Tính năng | Guest | Free (Đăng ký) | BYOK (Developer) | Dojo Pro / Credits |
| :--- | :---: | :---: | :---: | :---: |
| **Giá** | 0đ | 0đ | 0đ *(tự trả tiền API)* | **79.000đ/tháng** hoặc **Gói Credit 29k/59k** |
| **Số buổi / tháng** | 1 buổi thử | 5 buổi / tháng | Không giới hạn | Không giới hạn *(theo credit/fair-use)* |
| **Model AI** | Model cơ bản (UIT/Free) | Model cơ bản | Bất kỳ model nào | **Smart Task-Model Routing** (Architect + Grader model mạnh) |
| **Đồng bộ đa thiết bị** | Không *(nâng cấp khi login)* | Có | Có | Có |
| **Scorecard & Rubric** | Điểm tổng quan | Tóm tắt điểm | Đầy đủ | **Full Rubric + Study Plan + Export PDF + Link chia sẻ** |
| **Whiteboard Vision OCR** | — | 2 lần/buổi | Không giới hạn | Không giới hạn |
| **Góc nhìn B2B (Future)** | — | — | — | **Dojo Campus / Team:** Giao bài tập System Design cho sinh viên/CLB + bảng chấm điểm chung |

### 5.2. Kiến trúc thanh toán & Sổ cái (Credit Ledger) đúng chuẩn Kỹ thuật Phần mềm
Đây là điểm ăn tiền cực lớn về **Data Integrity & Financial SE**:
- **Cổng thanh toán thực tế ở Việt Nam:** Tích hợp **PayOS hoặc SePay (VietQR)** — sinh mã QR động có nội dung chuyển khoản chứa `order_code`, người dùng quét app ngân hàng VN là **webhook tự động cộng Credit/mở Pro trong 2–5 giây** (có thể demo giao dịch thật 2.000đ ngay trước mặt hội đồng chấm SEApp!).
- **Cổng quốc tế (tuỳ chọn mở rộng):** Stripe Checkout (test mode) để chứng minh khả năng scale toàn cầu.
- **Sổ cái bất biến (Append-Only Credit Ledger — không bao giờ chỉ `UPDATE users SET credits = credits - 1`):**
  - Mọi biến động số dư (tặng thưởng khi đăng ký, nạp VietQR, trừ credit sau mỗi buổi Pro, hoàn tiền khi lỗi LLM) đều ghi 1 dòng bất biến vào `credit_ledger` (`delta`, `balance_after`, `reason`, `ref_type`, `ref_id`).
  - **Idempotent Webhook:** Cột `provider_event_id UNIQUE` trong bảng `payment_orders` đảm bảo nếu PayOS/Stripe gửi webhook trùng 2 lần thì hệ thống **không bao giờ cộng tiền 2 lần**.
  - **Row-level Lock (`SELECT ... FOR UPDATE`)** trong transaction MySQL khi trừ credit/cộng ví để chống race condition.

---

## 6. Trụ Cột 4 — Trải Nghiệm Chat Chuẩn Industry Standard (Claude.ai / ChatGPT Grade)

Biến giao diện chat hiện tại thành một **không gian làm việc (Interactive Engineering Workspace)** thực thụ:

### 6.1. Streaming & Độ phản hồi thời gian thực (Quan trọng số 1)
- **True SSE Token-by-Token Streaming (`POST /interview/turn/stream`):**
  - Stream từng token mượt mà (`text/event-stream`) qua `vm-caddy` (đã có `flush_interval -1`) và Cloudflare Tunnel.
  - Định nghĩa giao thức sự kiện SSE có cấu trúc rõ ràng:
    - `event: agent_status` -> hiển thị trạng thái sống động kiểu Claude Thinking: *"Moderator đánh giá độ bao phủ... -> Systems Architect đang kiểm tra bottleneck..."* (có thể bấm thu gọn/mở rộng thời gian suy nghĩ).
    - `event: token` -> đẩy từng đoạn text về ngay khi LLM sinh ra (TTFT < 1 giây thay vì chờ 8–15 giây).
    - `event: artifact_update` -> cập nhật tự động bảng thông số / sơ đồ kiến trúc bên phải.
    - `event: done` -> trả `turn_count`, `stage`, `token_usage`, `quota_remaining`.
- **Nút `Stop Generating`:** Dùng `AbortController` phía frontend + cancel task phía FastAPI; lưu trạng thái dừng an toàn để không làm hỏng checkpoint.

### 6.2. Điều khiển hội thoại thông minh (Tận dụng sẵn Checkpointer!)
- **Edit & Rewind (Du hành thời gian theo Checkpoint):** Vì bảng `interview_checkpoints(session_id, turn_count)` đã lưu snapshot theo từng lượt, người dùng có thể bấm **Edit** tin nhắn ở lượt trước (hoặc bấm **Rewind to this turn**) để thử một hướng thiết kế kiến trúc khác (ví dụ so sánh phương án *Push Fan-out* vs *Pull Fan-out* cho News Feed)!
- **Message Actions Hover Bar:** Khi rê chuột vào mỗi tin nhắn hiện bộ nút tinh gọn như Claude: **Copy Markdown**, **Regenerate** (cho lượt cuối), **View Trace** (xem nhanh latency/tokens/model của đúng lượt đó).
- **Optimistic UI & Auto-Save Draft:** Gửi tin nhắn hiện ngay lập tức; tự lưu nội dung đang gõ dở theo từng `session_id` phòng khi lỡ F5; tự động thử lại an toàn bằng `client_turn_id` khi rớt mạng chớp nhoáng.

### 6.3. Claude Artifacts-Style Split Workspace
Nâng cấp `WorkspaceDrawer.tsx` + `ArchitectureCanvas.tsx` từ ngăn kéo phụ thành **khung Artifact song song bên phải** (kéo giãn được độ rộng trên desktop, vuốt tab trên mobile):
1. **Tab `Live Design Doc` (Artifact tự động cập nhật):** AI tự trích xuất và cập nhật cấu trúc bản thiết kế theo thời gian thực gồm: *Functional Requirements*, *Non-Functional & Capacity Math (QPS / Storage / Bandwidth)*, *Core APIs*, *Data Model*, *Trade-offs đã chốt*.
2. **Tab `Architecture Canvas`:** Kết hợp bảng vẽ tay (`ArchitectureCanvas`) + **render trực tiếp sơ đồ Mermaid** mà AI hoặc ứng viên tạo ra (có nút **Zoom / Pan / Copy Mermaid / Export SVG & PNG**).
3. **Tab `Dojo Progress & Rubric`:** Thanh tiến độ trực quan 4 chặng (`Clarify -> High-Level -> Deep Dive -> Wrap-Up`) kèm checklist những góc khuất chưa trả lời (ví dụ: *Cache invalidation*, *Sharding key*, *Backpressure*).

### 6.4. Markdown Rendering & Composer chuyên nghiệp
- **Message Renderer (`MessageText.tsx`):**
  - Hỗ trợ đầy đủ **GFM Tables** (cực quan trọng cho bảng tính Capacity Estimation), **Syntax Highlighting** cho code blocks (`sql`, `protobuf`, `yaml`, `json`, `bash`) kèm nút **Copy** + nhãn ngôn ngữ, công thức toán học (KaTeX) cho tính QPS/Storage, và **inline Mermaid preview**.
- **Pro Composer (`ChatComposer.tsx`):**
  - **Slash Commands & Quick Chips:** gõ `/` hiện gợi ý nhanh (`/estimate` mở khung tính capacity, `/diagram` chèn sơ đồ, `/hint` xin gợi ý kiểu Socratic, `/wrap-up` chốt bài chấm điểm).
  - **Clipboard Image Paste (`Ctrl + V`) & Drag-Drop:** dán thẳng ảnh chụp sơ đồ vẽ tay / Excalidraw vào khung chat để AI phân tích (kết nối thẳng với `MULTIMODAL_OCR_AND_TASK_MODEL_ROUTING_PLAN.md`).
  - **Keyboard-First UX:** `Ctrl/Cmd + K` mở Command Palette (tìm nhanh hội thoại, chuyển bài tập, bật/tắt Workspace), `Enter` gửi / `Shift + Enter` xuống dòng, hiện bộ đếm context window trực quan (`1.6k / 32k tok`).

### 6.5. Quản lý hội thoại & Báo cáo đầu ra (Output Value)
- **Conversation Sidebar (`ConversationSidebar.tsx`):**
  - Tự động đặt tiêu đề thông minh (Auto-title), **Search**, **Rename**, **Pin**, lọc theo bài tập / trạng thái (`Đang làm` vs `Đã chấm điểm`), và nút **Delete** có hộp thoại xác nhận.
- **Shareable Scorecard & Export Report:**
  - Nút **Share Result** sinh link công khai chỉ đọc `/share/{share_token}` (có thẻ Open Graph đẹp nhờ `SITE_URL` đã cấu hình!) để ứng viên đính vào CV hoặc nộp giảng viên.
  - Nút **Export PDF / Markdown** xuất trọn bộ: Đề bài + Sơ đồ kiến trúc + Bảng điểm Rubric + Điểm mạnh/yếu + Lộ trình ôn tập cá nhân hóa.

---

## 7. Thiết Kế Mở Rộng Database (MySQL HeatWave Migrations)

Tận dụng bộ migration runner đã có (`backend/src/designdojo/core/migrations.py`), các bảng mới sẽ được thêm tuần tự qua các migration timestamp (mọi bảng đều có `PRIMARY KEY` tường minh đúng chuẩn OCI MySQL HeatWave):

1. **`V20261203090000__users_auth_and_ownership.sql`**
   - `users` (`id`, `email UNIQUE`, `password_hash`, `display_name`, `avatar_url`, `role`, `plan_tier`, `created_at`, `updated_at`)
   - `oauth_accounts` (`id`, `user_id`, `provider`, `provider_account_id`, `created_at`)
   - `refresh_tokens` (`token_hash PRIMARY KEY`, `user_id`, `expires_at`, `revoked_at`, `user_agent`)
   - `ALTER TABLE interview_active_sessions ADD COLUMN owner_user_id VARCHAR(64) NULL, ADD COLUMN guest_id VARCHAR(64) NULL, ADD COLUMN title VARCHAR(255) NULL, ADD COLUMN is_pinned TINYINT(1) NOT NULL DEFAULT 0, ADD COLUMN share_token VARCHAR(64) NULL` (kèm index theo `owner_user_id, updated_at`).
2. **`V20261204090000__quotas_and_billing_ledger.sql`**
   - `usage_quotas` (`subject_key`, `period_type`, `period_start`, `turns_used`, `sessions_used`, `tokens_used`, `updated_at`)
   - `credit_wallets` (`user_id PRIMARY KEY`, `balance INT NOT NULL DEFAULT 0`, `updated_at`)
   - `credit_ledger` (`id`, `user_id`, `delta`, `balance_after`, `reason`, `ref_type`, `ref_id`, `created_at`)
   - `payment_orders` (`order_code PRIMARY KEY`, `user_id`, `plan_or_pack`, `amount_vnd`, `status`, `provider`, `provider_event_id UNIQUE`, `created_at`, `paid_at`)
3. **`V20261205090000__artifacts_and_feedback.sql`**
   - `session_artifacts` (`session_id`, `artifact_type`, `version`, `content_json`, `updated_at`) — lưu Live Design Doc & sơ đồ phiên bản hoá.
   - `message_feedback` (`id`, `session_id`, `turn_count`, `user_id`, `rating`, `comment`, `created_at`) — thu thập tín hiệu chất lượng (thumbs up/down) phục vụ cải tiến Eval.

---

## 8. Lộ Trình Thực Thi Theo Mức Ưu Tiên SEApp (Tránh Dàn Trải)

### Giai đoạn P0 — Cốt lõi sản phẩm & "Wow" ngay khi dùng thử (Tuần 1–2)
- [ ] **SSE Token-by-Token Streaming + Live Agent Status + Stop Generating** (`POST /interview/turn/stream`, cập nhật `page.tsx` & `MessageText.tsx`).
- [ ] **Rich Chat UI:** GFM Tables, Code Syntax Highlight + Copy button, Mermaid render, Copy/Regenerate hover bar, Composer `Enter`/`Shift+Enter` + Slash commands cơ bản.
- [ ] **Auth (Google OAuth2 + Email/Password JWT) + Guest-to-User Upgrade** + `owner_user_id` đồng bộ đa thiết bị (`GET /interview/sessions`) + chống IDOR.
- [ ] **Persistent Rate Limiting & Quota UI:** Chuyển `rate_limiter.py` sang lưu MySQL/Redis + chuẩn header `429` / `X-RateLimit-*` + thanh hiển thị quota còn lại trong Sidebar.

### Giai đoạn P1 — Thương mại hóa & Trải nghiệm chuẩn Claude Artifacts (Tuần 3)
- [ ] **Monetization Engine:** 4 tier (Guest / Free / BYOK / Pro-Credits) + ví `credit_wallets` + sổ cái bất biến `credit_ledger` + tích hợp thanh toán **VietQR (PayOS / SePay)** có webhook idempotent.
- [ ] **Claude Artifacts Split-Pane:** Khung bên phải hiển thị `Live Design Doc` tự cập nhật song song với `Architecture Canvas` & `Rubric Progress`.
- [ ] **Checkpoint Time-Travel (Edit & Rewind):** Cho phép sửa tin nhắn ở lượt cũ để rẽ nhánh thử giải pháp kiến trúc khác.
- [ ] **Shareable Scorecard (`/share/{token}`) + Export PDF/Markdown** + Search/Rename/Pin trên `ConversationSidebar`.

### Giai đoạn P2 — Điểm cộng Chung kết SEApp (Tuần 4 — nếu còn thời gian)
- [ ] **Admin Observability & Unit-Economics Dashboard:** Tận dụng bảng `traces` có sẵn để hiển thị biểu đồ thời gian phản hồi P50/P95, chi phí ước tính / phiên, tỷ lệ đạt từng đai (`Belt`), và phân bổ lỗi theo model.
- [ ] **Multimodal Whiteboard OCR (Paste ảnh sơ đồ):** Kết hợp với [MULTIMODAL_OCR_AND_TASK_MODEL_ROUTING_PLAN.md](./MULTIMODAL_OCR_AND_TASK_MODEL_ROUTING_PLAN.md).
- [ ] **Campus / Classroom Mode (Demo concept B2B):** Tạo mã lớp học, giao đề System Design, xem bảng điểm tổng hợp.

---

## 9. Kịch Bản Demo 5 Phút "Chốt Điểm Tính Chất Mềm" Trước Hội Đồng SEApp

1. **Phút 0:00–1:00 (Zero-Friction & Claude-Grade UX):** Mở `https://designdojo.ryanandexen.qzz.io` bằng trình duyệt ẩn danh (Guest) -> vào thẳng bài *Vietnam Toll Network* -> gửi tin nhắn -> **stream từng token mượt mà + thấy rõ pipeline đa tác nhân (`Moderator -> Analyst`) + Live Design Doc bên phải tự điền thông số QPS**. Mở thêm tab **Rubric** để cho thấy 4 chặng (`Clarify -> High-Level -> Deep Dive -> Wrap-Up`) và checklist coverage đang chuyển từ *Outstanding* sang *Addressed* ngay trước khi wrap-up.
2. **Phút 1:00–2:00 (Auth + Multi-Device + Security):** Bấm **Save progress** -> đăng nhập email/password -> phiên Guest tự động gộp vào tài khoản -> mở điện thoại đăng nhập cùng tài khoản thấy ngay lịch sử vừa chat -> bấm thử **Rewind/Edit** 1 lượt cũ nhờ Checkpointer.
3. **Phút 2:00–3:15 (Cost Governance & Output Value — không có luồng thanh toán):** Cho thấy **Usage Meter** phía trên composer giảm theo từng lượt (mặc định 20 turns/giờ; deployment demo có thể hạ `FREE_TIER_TURNS_PER_HOUR` để chạm giới hạn nhanh) -> khi cạn, server trả `429` với `X-RateLimit-*`, body `QUOTA_EXCEEDED` (`reset_at`, `upgrade_options: ["byok","pro"]`), UI hiện thẻ gọn gàng với 2 lựa chọn: **Use your own key** và **Upgrade** (hiện báo "plans coming soon" — trung thực rằng billing chưa ship) -> bấm **Use your own key** để tiếp tục ngay, tiến độ phiên không mất. Sau đó mở **Share Result** -> tải **Markdown scorecard** (rubric + evidence có số turn) để minh hoạ đầu ra có thể nộp cho giảng viên/reviewer.
4. **Phút 3:15–4:15 (BYOK Zero-Trust & Kiến trúc SE):** Mở tab Settings -> trình bày **Stateless BYOK** (không lưu key lên server, chống SSRF, OCI Vault trên RAM `/dev/shm`) -> mở **Trace Drawer** cho giám khảo thấy latency, token cost, model và quyết định định tuyến của từng agent theo từng lượt.
5. **Phút 4:15–5:00 (Chất lượng Kỹ thuật & DevOps):** Show nhanh GitHub CI/CD xanh (`381 tests` + `4 Eval suites` chống hồi quy AI: `frozen` 17 · `dev` 22 · `held_out` 10 · `mq` 18), MySQL HeatWave migrations, và mô hình chi phí vận hành cực thấp nhờ Hybrid Cloud + UIT GPU Split-Tunnel VPN.

> **Lưu ý khi thuyết trình:** bản demo **không** cam kết thanh toán/credit thật. Phần **Quota + `429` + BYOK fallback** là cost-governance đã ship; ví credit, VietQR và webhook idempotent vẫn là roadmap (#24–#28) và nên được nói là "next" nếu giám khảo hỏi, không phải "đã có".

