# Thiện Thư API — Tài liệu tích hợp Frontend

> Base URL mặc định (local): `http://localhost:8000`; production: `https://an-lac-vien-ai.chanhdao.vn`  
> Tất cả request/response đều dùng `Content-Type: application/json`.  
> Trình duyệt chỉ gọi được từ các trang trong `ALLOWED_ORIGINS` của server (production: `https://chanhdao.vn`).  
> Giao diện Swagger chỉ có khi server bật `ENABLE_API_DOCS=true`: `{BASE_URL}/docs`

---

## Mục lục

1. [POST /api/chat](#1-post-apichat)
2. [GET /api/domains](#2-get-apidomains)
3. [GET /health](#3-get-health)
4. [Xử lý lỗi](#4-xử-lý-lỗi)
5. [Ví dụ tích hợp JavaScript / TypeScript](#5-ví-dụ-tích-hợp-javascript--typescript)

---

## 1. `POST /api/chat`

Gửi câu hỏi cho Thiện Thư. Trả về câu trả lời từ kho tư liệu Phật giáo cùng danh sách nguồn dẫn chiếu.

### Request

```
POST /api/chat
Content-Type: application/json
```

#### Body schema

```jsonc
{
  "question": "string",          // BẮT BUỘC — câu hỏi, 1–2000 ký tự
  "personality": "thien_thu",    // tùy chọn — hiện chỉ có "thien_thu" (mặc định)
  "domain": "string",            // tùy chọn — lọc theo 1 domain
  "domains": ["string"],         // tùy chọn — lọc theo nhiều domain (hợp nhất với domain)
  "url": "string",               // tùy chọn — chỉ tìm trong đúng một trang
  "history": [                   // tùy chọn — lịch sử hội thoại, tối đa 50 lượt
    { "role": "user",      "content": "string" },
    { "role": "assistant", "content": "string" }
  ]
}
```

#### Mô tả các trường

| Trường        | Kiểu              | Bắt buộc | Giới hạn               | Mô tả |
|---------------|-------------------|----------|------------------------|-------|
| `question`    | `string`          | ✅        | 1 – 2000 ký tự         | Câu hỏi của người dùng |
| `personality` | `"thien_thu"`     | ❌        | —                      | Mặc định là `"thien_thu"` khi bỏ trống |
| `domain`      | `string`          | ❌        | —                      | Lọc kết quả theo 1 domain (vd: `"chanhdao.vn"`) |
| `domains`     | `string[]`        | ❌        | Tối đa 20              | Lọc theo nhiều domain — kết quả khớp bất kỳ domain nào |
| `url`         | `string`          | ❌        | —                      | Chỉ tìm trong một trang: đúng địa chỉ đã lưu (không phải prefix) |
| `history`     | `ChatMessage[]`   | ❌        | Tối đa 50 phần tử      | Lịch sử hội thoại, sắp xếp từ cũ đến mới |

> **Lưu ý:**
> - `domain` và `domains` có thể dùng đồng thời — server sẽ gộp thành một danh sách duy nhất. Domain không được server cho phép trả về `400`. Bỏ trống thì server tìm trong mọi domain được phép.
> - Mô hình chỉ đọc 10 lượt gần nhất (tổng 12.000 ký tự). Gửi nhiều hơn không lỗi nhưng vô ích; nên gửi tối đa 10 lượt.
> - Câu hỏi nối tiếp như "giải thích thêm ý thứ hai" được server viết lại dựa vào `history` trước khi tra cứu, nên cần gửi kèm lịch sử.

#### `ChatMessage` schema

```jsonc
{
  "role": "user" | "assistant",  // bắt buộc
  "content": "string"            // bắt buộc, tối đa 50.000 ký tự; server chỉ dùng 4.000 ký tự đầu
}
```

---

### Response `200 OK`

```jsonc
{
  "answer": "string",    // câu trả lời do LLM sinh ra
  "sources": [
    {
      "title": "string",        // tiêu đề trang nguồn
      "url": "string",          // URL đầy đủ của trang nguồn
      "chunk_index": 0,         // chỉ số đoạn trong trang (bắt đầu từ 0)
      "total_chunks": 4,        // tổng số đoạn của trang đó
      "score": 0.9134           // độ tương đồng vector (0–1, càng cao càng liên quan)
    }
  ]
}
```

> - Khi không tìm thấy thông tin phù hợp, `sources` là `[]` và `answer` chứa thông báo tiếng Việt từ Thiện Thư.
> - Mỗi trang chỉ xuất hiện một lần trong `sources`.
> - `answer` là Markdown đơn giản (đoạn văn, danh sách, chữ đậm, trích dẫn, liên kết): không có HTML hay hình ảnh, và chỉ liên kết tới các trang trong `sources` hoặc đã có trong hội thoại. Vẫn phải render qua bộ lọc HTML (ví dụ DOMPurify) và chỉ cho phép liên kết `http(s)`; câu hỏi của người dùng phải hiển thị dạng văn bản, không bao giờ qua `v-html`.
> - Với người đang khủng hoảng, `answer` là văn bản cố định có số điện thoại hỗ trợ và `sources` là `[]`. Hiển thị nguyên văn.

---

### Ví dụ request / response

#### Câu hỏi đơn giản

**Request:**
```json
{
  "question": "Tứ diệu đế là gì?"
}
```

**Response:**
```json
{
  "answer": "Tứ diệu đế (Cattari Ariyasaccani) là bốn sự thật cao quý trong giáo lý Phật giáo: Khổ đế, Tập đế, Diệt đế và Đạo đế...",
  "sources": [
    {
      "title": "Tứ Diệu Đế — Nền tảng giáo lý",
      "url": "https://chanhdao.vn/phap-quyen/phat-hoc-pho-thong-quyen-1/bai-hoc/bai-thu-1-khai-niem-tong-quat-ve-tu-dieu-de",
      "chunk_index": 0,
      "total_chunks": 4,
      "score": 0.9134
    }
  ]
}
```

#### Hội thoại nhiều lượt

**Request:**
```json
{
  "question": "Vậy Bát chánh đạo liên quan thế nào?",
  "personality": "thien_thu",
  "history": [
    { "role": "user",      "content": "Tứ diệu đế là gì?" },
    { "role": "assistant", "content": "Tứ diệu đế gồm Khổ, Tập, Diệt, Đạo..." }
  ]
}
```

#### Lọc theo domain

**Request:**
```json
{
  "question": "Thiền định chỉ và quán khác nhau thế nào?",
  "domains": ["chanhdao.vn"]
}
```

---

## 2. `GET /api/domains`

Lấy danh sách các domain được phép có trong kho tư liệu. Kết quả được server giữ một giờ.

### Response `200 OK`

```json
{
  "domains": ["chanhdao.vn"]
}
```

---

## 3. `GET /health`

Kiểm tra trạng thái hoạt động của server và kết nối Qdrant. Dùng cho việc hiển thị trạng thái kết nối trên UI.

### Response `200 OK`

```jsonc
{
  "status": "ok",            // "ok" hoặc "degraded" (khi Qdrant mất kết nối)
  "provider": "gemini",      // LLM provider đang dùng: "gemini" hoặc "selfhost"
  "qdrant_connected": true   // true/false
}
```

`/health` luôn trả 200. `GET /ready` trả 200 khi các mô hình đã cấu hình dùng được, 503 nếu không; dành cho Kubernetes.

---

## 4. Xử lý lỗi

| HTTP Status | Nguyên nhân | Xử lý đề xuất |
|-------------|-------------|----------------|
| `400 Bad Request` | Domain không được server cho phép | Sửa cấu hình domain của FE |
| `413 Content Too Large` | Body lớn hơn 2 MB (thường do gửi quá nhiều lịch sử) | Chỉ gửi 10 tin nhắn gần nhất |
| `422 Unprocessable Entity` | Request body không hợp lệ (thiếu `question`, vượt giới hạn ký tự…) | Validate phía FE trước khi gửi |
| `429 Too Many Requests` | Hỏi quá nhiều trong thời gian ngắn | Hiển thị `detail`; header `Retry-After` cho biết số giây cần chờ |
| `502 Bad Gateway` | Gemini hoặc Qdrant lỗi hay quá thời gian | Hiển thị `detail`, cho phép thử lại |
| `500 Internal Server Error` | Lỗi server không mong muốn | Hiển thị `detail` |

**Response body khi lỗi:** với `400`, `413`, `429`, `500` và `502`, `detail` là câu tiếng Việt hiển thị được cho người dùng, kết thúc bằng mã yêu cầu. Mã này cũng có trong header `X-Request-ID` và trong nhật ký server, để lần ra nguyên nhân khi người dùng báo lỗi. Với `422`, `detail` là danh sách lỗi của FastAPI.
```json
{
  "detail": "Mình đang gặp trục trặc nên chưa trả lời được. Bạn thử lại sau ít phút nhé. (Mã yêu cầu: 3f9a1c2b7d4e)"
}
```

---

## 5. Ví dụ tích hợp JavaScript / TypeScript

### Kiểu TypeScript

```typescript
type Role = "user" | "assistant";

interface ChatMessage {
  role: Role;
  content: string;
}

interface ChatRequest {
  question: string;
  personality?: "thien_thu";
  domain?: string;
  domains?: string[];
  url?: string;
  history?: ChatMessage[];
}

interface Source {
  title: string;
  url: string;
  chunk_index: number;
  total_chunks: number;
  score: number;
}

interface ChatResponse {
  answer: string;
  sources: Source[];
}
```

### Hàm gọi API

```typescript
const BASE_URL = "http://localhost:8000";

async function askThienThu(
  question: string,
  history: ChatMessage[] = []
): Promise<ChatResponse> {
  const res = await fetch(`${BASE_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    // 400, 413, 429, 500 and 502 carry a message for the visitor; 422 carries a list.
    throw new Error(typeof err.detail === "string" ? err.detail : `HTTP ${res.status}`);
  }

  return res.json() as Promise<ChatResponse>;
}
```

### Ví dụ chat UI với lịch sử hội thoại

```typescript
const history: ChatMessage[] = [];

async function sendMessage(userInput: string) {
  // Thêm câu hỏi mới vào lịch sử trước khi gửi
  history.push({ role: "user", content: userInput });

  // The model reads the latest 10 messages, so there is no need to send more.
  const response = await askThienThu(userInput, history.slice(0, -1).slice(-10));

  // Thêm câu trả lời vào lịch sử để dùng cho lượt sau
  history.push({ role: "assistant", content: response.answer });

  return response;
}
```

### Lấy danh sách domain

```typescript
async function getDomains(): Promise<string[]> {
  const res = await fetch(`${BASE_URL}/api/domains`);
  const data = await res.json();
  return data.domains;
}
```

### Kiểm tra health

```typescript
async function checkHealth() {
  const res = await fetch(`${BASE_URL}/health`);
  return res.json(); // { status, provider, qdrant_connected }
}
```
