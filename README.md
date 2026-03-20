# An Lạc Viên AI — Thiện Thư

> *"Kinh điển là ngón tay chỉ trăng, Thiện Thư là người cầm đèn soi sáng con đường dẫn đến ngón tay đó."*

Một **RAG (Retrieval-Augmented Generation) chatbot API** dành cho giáo dục Phật giáo, phục vụ người học Việt Nam. Thiện Thư truy xuất tri thức từ kho tư liệu kinh điển lưu trữ trong [Qdrant](https://qdrant.tech/), đưa vào ngữ cảnh và sinh ra câu trả lời có dẫn chiếu nguồn — giọng văn từ tốn, khiêm cung như một người bạn đồng tu.

Xây dựng với **FastAPI**, **LangChain**, hỗ trợ cả **Google Gemini** và các LLM tự triển khai (Ollama, vLLM…). Kết hợp với pipeline thu thập dữ liệu [crawl-data-for-ai](https://github.com/skill-wanderer/crawl-data-for-ai) để nạp tư liệu vào vector store.

---

## Features

- **Thiện Thư personality** — giọng văn từ tốn, khiêm cung, gợi mở tự quán chiếu thay vì đưa đáp án áp đặt
- **Semantic search** trên kho tư liệu kinh điển qua Qdrant vector similarity
- **Lịch sử hội thoại** — hỗ trợ tối đa 50 lượt hỏi-đáp liên tiếp
- **Lọc theo domain / URL** — giới hạn kết quả theo nhiều nguồn tư liệu
- **Provider-agnostic** — chuyển giữa Google Gemini và LLM tự triển khai bằng một biến môi trường
- **Health endpoint** kiểm tra kết nối Qdrant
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

### 2. Configure environment

Create a `.env` file in the project root:

```env
# --- LLM provider: "gemini" or "selfhost" ---
LLM_PROVIDER=gemini

# --- Google Gemini (khi LLM_PROVIDER=gemini) ---
GEMINI_API_KEY=your-gemini-api-key
GEMINI_LLM_MODEL=gemini-2.0-flash
GEMINI_EMBEDDING_MODEL=gemini-embedding-001

# --- Self-hosted / Ollama (khi LLM_PROVIDER=selfhost) ---
# SELFHOST_BASE_URL=http://localhost:11434/v1
# SELFHOST_API_KEY=not-needed
# SELFHOST_LLM_MODEL=llama3
# SELFHOST_EMBEDDING_MODEL=nomic-embed-text
# SELFHOST_EMBEDDING_DIMENSIONS=3072

# --- Qdrant ---
QDRANT_HOST=localhost
QDRANT_PORT=6333
QDRANT_COLLECTION=dharma_pages

# --- RAG tuning ---
RAG_TOP_K=5
RAG_SCORE_THRESHOLD=0.5
```

### 3. Chạy

```bash
uvicorn app.main:app --reload
```

API sẵn sàng tại **http://localhost:8000**. Giao diện Swagger tại [http://localhost:8000/docs](http://localhost:8000/docs).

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

Dữ liệu Qdrant được lưu trong named Docker volume (`qdrant_data`).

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
  "domains": ["anlacvien.com", "docs.anlacvien.com"]
}
```

**Các trường request:**

| Trường | Kiểu | Bắt buộc | Mô tả |
| ----------- | ---------- | ---------- | -------------------------------------------------- |
| `question`  | `string`   | ✅         | Câu hỏi (1 – 2000 ký tự) |
| `personality` | `"thien_thu"` | ❌    | Mặc định là Thiện Thư khi bỏ trống |
| `domain`    | `string`   | ❌         | Lọc kết quả theo 1 domain |
| `domains`   | `string[]` | ❌         | Lọc theo nhiều domain (kết quả khớp bất kỳ) |
| `url`       | `string`   | ❌         | Lọc theo URL prefix cụ thể |
| `history`   | `array`    | ❌         | Lịch sử hội thoại, tối đa 50 lượt (cũ nhất trước) |

> `domain` và `domains` có thể dùng đồng thời — sẽ được gộp lại thành một danh sách.

**Response:**

```json
{
  "answer": "Tứ diệu đế (Cattari Ariyasaccani) là bốn sự thật cao quý…",
  "sources": [
    {
      "title": "Tứ Diệu Đế — Nền tảng giáo lý",
      "url": "https://anlacvien.com/tu-dieu-de",
      "chunk_index": 0,
      "total_chunks": 4,
      "score": 0.9134
    }
  ]
}
```

---

### `GET /api/domains`

Liệt kê tất cả domain có trong kho tư liệu.

```bash
curl http://localhost:8000/api/domains
```

**Response:**

```json
{
  "domains": ["anlacvien.com", "docs.anlacvien.com"]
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

> `status` là `"degraded"` khi Qdrant không kết nối được.

---

## Project Structure

```
├── app/
│   ├── main.py              # FastAPI app (An Lạc Viên AI), lifespan, CORS, health
│   ├── config.py            # Pydantic Settings (đọc từ .env)
│   ├── dependencies.py      # Singleton factories (Qdrant, embeddings, LLM)
│   ├── models/
│   │   └── schemas.py       # Pydantic models: ChatRequest, ChatResponse, Personality
│   ├── routers/
│   │   └── chat.py          # /api/chat, /api/domains; system prompt Thiện Thư
│   └── services/
│       ├── embeddings.py    # Embedding provider abstraction (Gemini / OpenAI-compat)
│       ├── llm.py           # LLM provider abstraction
│       └── retriever.py     # Qdrant search & domain listing
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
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
| `domain`           | `string`   | Root domain (ví dụ: `anlacvien.com`) |
| `title`            | `string`   | Tiêu đề HTML `<title>` của trang |
| `meta_description` | `string`   | Nội dung thẻ meta description |
| `headings`         | `string[]` | Các tiêu đề h1/h2/h3 trích xuất |
| `chunk_index`      | `int`      | Chỉ số đoạn (bắt đầu từ 0) |
| `total_chunks`     | `int`      | Tổng số đoạn được chia của trang |

Vector **3072 chiều** (Cosine distance), sinh bởi `gemini-embedding-001`. Xem [qdrant-vector-schema.md](qdrant-vector-schema.md) để biết chi tiết.

---

## License

[Apache License 2.0](LICENSE)