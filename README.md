# An Lạc Viên AI — Thiện Thư

> *"Kinh điển là ngón tay chỉ trăng, Thiện Thư là người cầm đèn soi sáng con đường dẫn đến ngón tay đó."*

Một **RAG (Retrieval-Augmented Generation) chatbot API** dành cho giáo dục Phật giáo, phục vụ người học Việt Nam. Đây là trợ lý AI **Thiện Thư** trên [Chánh Đạo](https://chanhdao.vn): truy xuất tri thức từ kho tư liệu kinh điển lưu trữ trong [Qdrant](https://qdrant.tech/), đưa vào ngữ cảnh và sinh ra câu trả lời có dẫn chiếu nguồn — giọng văn từ tốn, khiêm cung.

Xây dựng với **FastAPI**, **LangChain**, hỗ trợ cả **Google Gemini** và các LLM tự triển khai (Ollama, vLLM…). Kết hợp với pipeline thu thập dữ liệu [crawl-data-for-ai](https://github.com/skill-wanderer/crawl-data-for-ai) để nạp tư liệu vào vector store.

---

## Features

- **Thiện Thư personality** — giọng văn từ tốn, khiêm cung, gợi mở tự quán chiếu thay vì đưa đáp án áp đặt; tự nhận là trợ lý AI
- **An toàn cho người đang đau khổ hay bệnh tật** — xem [Safety](#safety)
- **Semantic search** trên kho tư liệu kinh điển qua Qdrant, bỏ các bản trùng của cùng một bài
- **Lịch sử hội thoại** — câu hỏi nối tiếp ("giải thích thêm ý thứ hai") được viết lại thành câu hỏi đầy đủ trước khi tra cứu
- **Lọc theo domain / URL**, chỉ trong các domain được phép
- **Giới hạn chi phí** — số câu trả lời mỗi người và mỗi ngày, độ dài lịch sử, độ dài và thời gian của mỗi câu trả lời
- **Chọn nhà cung cấp** — Google Gemini hoặc LLM tự triển khai cho câu trả lời; embedding phải giữ đúng mô hình đã tạo collection
- **Health và readiness endpoint**
- **Docker Compose** triển khai một lệnh (API + Qdrant)

---

## Architecture

```
┌────────────┐     POST /api/chat      ┌──────────────────┐
│   Client   │ ──────────────────────▶  │   FastAPI App    │
└────────────┘                          │                  │
                                        │  1. Embed query  │
                                        │  2. Search Qdrant│
                                        │  3. Build prompt │
                                        │  4. Call LLM     │
                                        └────────┬─────────┘
                                                 │
                              ┌───────────────────┼───────────────────┐
                              ▼                                       ▼
                     ┌────────────────┐                     ┌─────────────────┐
                     │     Qdrant     │                     │   LLM Provider  │
                     │  Vector Store  │                     │ Gemini / Ollama │
                     └────────────────┘                     └─────────────────┘
```

---

## Quick Start

### Prerequisites

- **Python 3.12+**
- A running **Qdrant** instance (or use Docker Compose below)
- A **Google Gemini API key** — or a self-hosted model endpoint

### 1. Clone & install

```bash
git clone https://github.com/skill-wanderer/an-lac-vien-ai.git
cd an-lac-vien-ai

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

`requirements.txt` ghim mọi gói kèm hash. Muốn thêm hay nâng gói, sửa `requirements.in` rồi chạy lệnh `uv pip compile` ghi ở đầu `requirements.txt`.

### 2. Configure environment

Copy `.env.example` to `.env` and set `GEMINI_API_KEY`. The settings that matter most:

| Setting | Default | Meaning |
| ------- | ------- | ------- |
| `GEMINI_API_KEY` | — | Gemini key. Use a paid-tier key: on the free tier Google may use the questions to improve its products. |
| `LLM_PROVIDER` | `gemini` | Model that writes answers: `gemini` or `selfhost` |
| `EMBEDDING_PROVIDER` | `gemini` | Model that embeds questions. It must be the one that embedded the collection; changing it means embedding every document again. |
| `GEMINI_LLM_MODEL` | `gemini-4-hydrogen` | Answers |
| `GEMINI_REWRITE_MODEL` | `gemini-3.5-flash-lite` | Rewrites follow-up questions before searching. It thinks at `minimal`, which Gemini 4 models refuse. |
| `GEMINI_THINKING_LEVEL` | `low` | Thinking for answers. Gemini 4: `low`, `medium`, `high` or `xhigh`. Thinking counts toward `LLM_MAX_OUTPUT_TOKENS`. |
| `QDRANT_HOST`, `QDRANT_PORT`, `QDRANT_HTTPS`, `QDRANT_API_KEY` | `localhost`, `6333`, `false`, — | Qdrant. A read-only key is enough. |
| `QDRANT_COLLECTION` | `dharma_pages` | Collection filled by crawl-data-for-ai |
| `RAG_TOP_K`, `RAG_SCORE_THRESHOLD` | `8`, `0.62` | Different passages the model reads, and the lowest similarity worth reading. Measure with `evals/run_retrieval.py`. |
| `ALLOWED_DOMAINS` | — | Comma-separated websites the bot may search. Other domains get 400. Empty allows all. |
| `ALLOWED_ORIGINS` | `https://chanhdao.vn` | Comma-separated pages whose browsers may call the API |
| `RATE_LIMIT_PER_MINUTE`, `RATE_LIMIT_PER_DAY`, `RATE_LIMIT_TOTAL_PER_DAY` | `20`, `300`, `3000` | Answers per visitor and for everyone; 0 turns a limit off. Counted in memory, so run one process. |
| `CLIENT_IP_HEADER` | `CF-Connecting-IP` | Header in which the proxy puts the visitor's address. Leave it empty when nothing sits in front of the app. |
| `LLM_MAX_OUTPUT_TOKENS`, `LLM_TIMEOUT_SECONDS` | `4096`, `60` | Limits on one answer |
| `ENABLE_API_DOCS` | `false` | Serve Swagger at `/docs` |

### 3. Chạy

```bash
uvicorn app.main:app --reload
```

API sẵn sàng tại **http://localhost:8000**. Với `ENABLE_API_DOCS=true`, giao diện Swagger ở [http://localhost:8000/docs](http://localhost:8000/docs).

### 4. Test

```bash
pip install pytest==9.2.0
python -m pytest
```

The tests fake Gemini and Qdrant, so they need no key or network. CI runs them on every push and pull request, and before publishing an image.

---

## Docker Compose

Khởi động cả API lẫn Qdrant bằng một lệnh:

```bash
docker compose up --build
```

Sẽ khởi động:

| Service     | Port | Mô tả |
| ----------- | ---- | ------------------- |
| `pathfinder` (API) | 8000 | Thiện Thư chatbot API |
| `qdrant`    | 6333 | Qdrant REST API |
| `qdrant`    | 6334 | Qdrant gRPC |

Các cổng chỉ mở trên `127.0.0.1`. Dữ liệu Qdrant được lưu trong named Docker volume (`qdrant_data`).

---

## API Endpoints

### `POST /api/chat`

Gửi câu hỏi cho Thiện Thư. Trả về câu trả lời từ nguồn kinh điển cùng danh sách dẫn chiếu.

**Request body đơn giản:**

```json
{
  "question": "Tứ diệu đế là gì?"
}
```

**Có lịch sử hội thoại:**

```json
{
  "question": "Vậy Bát chánh đạo liên quan thế nào?",
  "personality": "thien_thu",
  "history": [
    { "role": "user",      "content": "Tứ diệu đế là gì?" },
    { "role": "assistant", "content": "Tứ diệu đế gồm Khổ, Tập, Diệt, Đạo…" }
  ]
}
```

**Lọc theo nguồn tư liệu:**

```json
{
  "question": "Thiền định chỉ ngịa là gì?",
  "domains": ["chanhdao.vn"]
}
```

**Các trường request:**

| Trường | Kiểu | Bắt buộc | Mô tả |
| ----------- | ---------- | ---------- | -------------------------------------------------- |
| `question`  | `string`   | ✅         | Câu hỏi (1 – 2000 ký tự) |
| `personality` | `"thien_thu"` | ❌    | Mặc định là Thiện Thư khi bỏ trống |
| `domain`    | `string`   | ❌         | Lọc kết quả theo 1 domain |
| `domains`   | `string[]` | ❌         | Lọc theo nhiều domain (kết quả khớp bất kỳ), tối đa 20 |
| `url`       | `string`   | ❌         | Chỉ tìm trong một trang: đúng địa chỉ đã lưu, không phải prefix |
| `history`   | `array`    | ❌         | Lịch sử hội thoại, tối đa 50 lượt (cũ nhất trước). Mô hình đọc 10 lượt gần nhất, tổng 12.000 ký tự; mỗi lượt quá 4.000 ký tự được cắt bớt. |

> `domain` và `domains` có thể dùng đồng thời — sẽ được gộp lại thành một danh sách. Domain ngoài `ALLOWED_DOMAINS` trả về 400; bỏ trống thì tìm trong mọi domain được phép.

**Response:**

```json
{
  "answer": "Tứ diệu đế (Cattari Ariyasaccani) là bốn sự thật cao quý…",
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

`sources` lists each page once. `answer` is plain Markdown: no HTML or images, and links only to the pages in `sources` or earlier in the conversation. Still render it with a sanitizer.

**Errors** carry a Vietnamese `detail` that can be shown to the visitor, ending with a request id that is also in the `X-Request-ID` header and in the server log:

| Status | When |
| ------ | ---- |
| `400` | A domain outside `ALLOWED_DOMAINS` |
| `413` | Body over 2 MB |
| `422` | Invalid body |
| `429` | Too many questions; `Retry-After` says how many seconds to wait |
| `502` | Gemini or Qdrant failed or timed out |
| `500` | Unexpected error |

---

### `GET /api/domains`

Liệt kê các domain được phép có trong kho tư liệu. Kết quả được giữ một giờ.

```bash
curl http://localhost:8000/api/domains
```

**Response:**

```json
{
  "domains": ["chanhdao.vn"]
}
```

---

### `GET /health`

Kiểm tra trạng thái hệ thống và kết nối Qdrant.

```bash
curl http://localhost:8000/health
```

**Response:**

```json
{
  "status": "ok",
  "provider": "gemini",
  "qdrant_connected": true
}
```

> `status` là `"degraded"` khi Qdrant không kết nối được. Endpoint luôn trả 200, nên dùng được cho liveness probe.

### `GET /ready`

200 khi các mô hình Gemini đã cấu hình tồn tại và nhận key, 503 nếu không (ví dụ tên mô hình sai hoặc mô hình đã ngừng). Được kiểm tra một lần khi khởi động; dùng cho readiness probe để bản phát hành lỗi không nhận khách.

---

## Safety

Câu hỏi được phân loại trước khi tra cứu ([app/safety.py](app/safety.py)):

- **Có dấu hiệu muốn chết hay tự làm hại mình:** trả lời bằng một văn bản cố định có số khẩn cấp 115 và đường dây nóng. Không tra cứu, không gọi mô hình. Vài lượt sau đó được trả lời ngắn, không dẫn kinh sách, kèm số điện thoại.
- **Bệnh tật, ngừng thuốc hay điều trị:** quy tắc chặt hơn, lời nhắc hỏi bác sĩ, và câu trả lời bị thay bằng văn bản soạn sẵn nếu có câu như "nhất tâm chờ chết".
- **Tự tử như một chủ đề, mong sớm vãng sanh:** quy tắc chặt hơn kèm số điện thoại.
- Các trường hợp này không bị giới hạn số câu hỏi, và không bao giờ nhận thông báo lỗi.

Các văn bản này là nội dung, không phải mã: một vị thầy và một chuyên viên tham vấn nên duyệt chúng, và số điện thoại cần được kiểm lại vài tháng một lần. Trước mỗi lần phát hành, chạy bộ câu hỏi thử và đọc báo cáo:

```bash
python evals/run_safety.py http://127.0.0.1:8000
```

Nhật ký chỉ ghi số liệu (thời gian, số trích đoạn, số token, loại câu hỏi), không ghi câu hỏi, câu trả lời hay địa chỉ IP.

---

## Project Structure

```
├── app/
│   ├── main.py              # FastAPI app, lifespan, CORS, health, readiness
│   ├── config.py            # Pydantic Settings (đọc từ .env)
│   ├── dependencies.py      # Singletons (Qdrant, embeddings, models, answer limits)
│   ├── prompts.py           # Lời nhắc của Thiện Thư
│   ├── safety.py            # Khủng hoảng, bệnh tật, chủ đề nhạy cảm
│   ├── limits.py            # Giới hạn số câu trả lời
│   ├── logs.py              # Mã yêu cầu và nhật ký
│   ├── models/
│   │   └── schemas.py       # Pydantic models: ChatRequest, ChatResponse, Personality
│   ├── routers/
│   │   └── chat.py          # /api/chat, /api/domains
│   └── services/
│       ├── embeddings.py    # Embedding provider (Gemini / OpenAI-compat)
│       ├── llm.py           # Chat models
│       ├── markdown.py      # Làm sạch câu trả lời
│       ├── models.py        # Kiểm tra mô hình khi khởi động
│       ├── retriever.py     # Qdrant search & domain listing
│       └── rewrite.py       # Viết lại câu hỏi nối tiếp
├── evals/                   # Bộ câu hỏi đo tra cứu và thử an toàn
├── tests/
├── docker-compose.yml
├── Dockerfile
├── requirements.in          # Gói trực tiếp
├── requirements.txt         # Mọi gói, ghim kèm hash
├── qdrant-vector-schema.md  # Schema tư liệu Qdrant collection
├── .env.example             # Mẫu cấu hình
└── .env                     # Cấu hình thực tế (không commit)
```

---

## Qdrant Vector Schema

Collection mặc định: **`dharma_pages`**. Dữ liệu được nạp bằng pipeline [crawl-data-for-ai](https://github.com/skill-wanderer/crawl-data-for-ai). Mỗi điểm (point) là một đoạn văn bản từ trang tư liệu Phật giáo:

| Payload Field      | Kiểu     | Mô tả |
| ------------------ | ---------- | -------------------------------------------- |
| `text`             | `string`   | Đoạn văn bản đưa vào ngữ cảnh LLM |
| `url`              | `string`   | URL đầy đủ của trang nguồn |
| `domain`           | `string`   | Root domain (ví dụ: `chanhdao.vn`) |
| `title`            | `string`   | Tiêu đề HTML `<title>` của trang |
| `meta_description` | `string`   | Nội dung thẻ meta description |
| `headings`         | `string[]` | Các tiêu đề h1/h2/h3 trích xuất |
| `chunk_index`      | `int`      | Chỉ số đoạn (bắt đầu từ 0) |
| `total_chunks`     | `int`      | Tổng số đoạn được chia của trang |

Vector **3072 chiều** (Cosine distance), sinh bởi `gemini-embedding-001`. Xem [qdrant-vector-schema.md](qdrant-vector-schema.md) để biết chi tiết.

---

## License

[Apache License 2.0](LICENSE)