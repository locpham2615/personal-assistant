# Tech stack

Stack đã chốt và giữ nguyên. Phiên bản chính xác được ghim trong `uv.lock`, `pnpm-lock.yaml` và các image tag trong `compose.yaml` từ Phase 0. Đổi một thành phần phải có ADR trong `specs/decisions/`.

## Phần cứng mục tiêu

| Tài nguyên | Giới hạn | Hệ quả |
|---|---|---|
| GPU | NVIDIA, 4 GB VRAM | Chỉ chạy được model 4B lượng tử Q4 |
| Context LLM | 8K token | Phải chia nhỏ nguồn, làm map-reduce khi viết bài |
| Song song | 1 request LLM mỗi lúc | Cần cổng điều phối LLM (xem bên dưới) |
| Embedding | Chạy trên CPU | Embed theo lô ở nền, không chặn giao diện |

## Tổng quan

| Lớp | Công nghệ | Ghi chú |
|---|---|---|
| Giao diện | Next.js (App Router), TypeScript, Tailwind, Node 24 LTS, pnpm | Render Markdown và Mermaid; nhận tiến độ qua SSE |
| API | FastAPI, Pydantic v2, Python 3.12 | REST, SSE, Gia sư |
| Chạy nền | Celery + Redis, Celery beat | Lịch 05:00 theo `Asia/Ho_Chi_Minh` |
| Điều phối agent | LangGraph | Graph cố định, checkpoint vào Postgres |
| LLM | llama.cpp server, Qwen3.5 4B GGUF Q4_K_M | API tương thích OpenAI tại `llm-local:8000/v1` |
| Embedding | Qwen3-Embedding-0.6B trên CPU | Service riêng `embedder`, cổng 8001 |
| CSDL | PostgreSQL + pgvector | SQLAlchemy 2 (async), Alembic |
| Hàng đợi, dữ liệu tạm | Redis | Broker Celery, khóa LLM, cache |
| Nguồn ngoài | Tavily, GitHub REST, arXiv API, RSS | Chỉ gửi từ khóa ra ngoài |
| Ảnh minh họa (tùy chọn) | Cloudflare Workers AI | Tắt nếu không có key |
| Đóng gói | Docker Compose, NVIDIA Container Toolkit, `make` | |
| Quản lý gói | `uv` cho Python, `pnpm` cho web | |

**Vì sao chọn Python 3.12 chứ không 3.14:** Celery, LangGraph, asyncpg và các thư viện C-extension ổn định nhất trên 3.12. Thời gian gỡ lỗi tương thích không đem lại điểm nào.

## LLM

- **Server:** llama.cpp `llama-server` chạy với `--ctx-size 8192`, `--parallel 1`, toàn bộ layer trên GPU và bật flash attention nếu card hỗ trợ.
- **Ngân sách VRAM:** trọng số Q4_K_M cộng KV cache 8K phải nằm dưới khoảng 3,8 GB. `make smoke` đo VRAM đỉnh và báo lỗi nếu vượt.
- **Output có cấu trúc:** mỗi lời gọi gửi JSON schema sinh từ model Pydantic (`response_format` hoặc grammar của llama.cpp). Output được kiểm tra lại bằng Pydantic, retry tối đa 2 lần, rồi đánh dấu lỗi.
- **Ngân sách token:** mỗi agent khai báo mức token tối đa cho input và output. Một lớp `llm/` dùng chung để đếm token, cắt ngắn và ghi log.
- **Nhật ký lời gọi:** mỗi lời gọi được ghi vào bảng `llm_calls` gồm agent, số token vào/ra, độ trễ, schema có hợp lệ không và số lần retry. Đây là nguồn số liệu vận hành cho eval và báo cáo.

### Cổng điều phối LLM

API (gia sư) và worker (các agent) dùng chung một GPU, trong khi llama.cpp chỉ xử lý một request mỗi lúc. Một khóa trên Redis quyết định ai được gọi LLM:

- Mỗi lần gọi LLM phải lấy khóa và trả lại ngay sau khi xong. Không giữ khóa suốt cả một job.
- Gia sư được **ưu tiên**: khi có câu hỏi đang chờ, worker nhường khóa ở lần gọi kế tiếp.
- Job nền phải chịu được việc bị chậm lại. Trạng thái job đọc từ checkpoint của LangGraph nên có thể chạy tiếp từ bước bị dừng.

## Embedding và truy xuất

- `embedder` là service FastAPI nhỏ chạy Qwen3-Embedding-0.6B trên CPU (vector 1024 chiều). Câu truy vấn được thêm instruction theo đúng hướng dẫn của model.
- Nguồn được tải về và trích nội dung (trafilatura cho HTML, API trả về cho GitHub và arXiv). Sau đó cắt thành đoạn khoảng 400–500 token có chồng lấn rồi embed.
- Vector lưu bằng pgvector với index HNSW theo khoảng cách cosine. Mỗi đoạn giữ `source_id` và vị trí của nó, để trích dẫn trỏ được về đúng chỗ.

## Agent

Có 8 agent chạy trong worker, nối với nhau bằng graph LangGraph cố định. Gia sư chạy trong API và dùng cùng lớp truy xuất.

| # | Agent | Việc | Phase |
|---|---|---|---|
| 1 | Scoper | Từ tên chủ đề sinh phạm vi, từ khóa, chủ đề con | 3 |
| 2 | Searcher | Sinh truy vấn, gọi Tavily, GitHub, arXiv và gộp kết quả trùng | 4 |
| 3 | Grader | Chấm điểm nguồn 0–10 kèm lý do theo rubric | 5 |
| 4 | Planner | Dựng lộ trình Cơ bản → Trung cấp → Nâng cao | 7 |
| 5 | Writer | Viết bài từ các đoạn truy xuất được, có trích dẫn | 8 |
| 6 | Translator | Dịch Việt ↔ Anh, giữ thuật ngữ theo glossary | 9 |
| 7 | Quizzer | Sinh quiz cho bài và tin, mỗi đáp án trỏ về một đoạn nguồn | 10 |
| 8 | Curator | Lọc và tóm tắt tối đa 5 tin mỗi chủ đề mỗi ngày | 12 |

Danh sách này là đề xuất và được chốt trong spec của từng phase.

## Ôn tập

- FSRS dùng thư viện `fsrs` (py-fsrs) để lên lịch ôn cho từng câu quiz.

## Kiểm thử và eval

| Loại | Công cụ | Chạy bằng | Yêu cầu |
|---|---|---|---|
| Unit và integration | pytest, pytest-asyncio, respx | `make test` | Không GPU, không mạng ngoài; LLM được thay bằng `FakeLLM` trả kết quả cố định |
| Eval | Runner riêng trong `backend/evals/` | `make eval` | LLM thật; dữ liệu dạng JSONL; nhãn chấm tay đặt trong `backend/evals/labels/` |
| Smoke | Script kiểm tra service | `make smoke` | Health, VRAM, JSON schema, token/giây |
| Web | `tsc`, ESLint | `make test` | |

- Mỗi lần chạy eval ghi một báo cáo Markdown và một file JSON vào `backend/evals/reports/<ngày>-<agent>.*`, kèm commit hash, prompt version và model. Báo cáo được commit vào repo để làm bằng chứng.
- Nhãn chấm tay là nguồn sự thật chính. Không dùng chính model 4B làm giám khảo cho output của nó.

## Chất lượng code

- Python: `ruff` (lint và format) và `mypy` cho `app/llm`, `app/agents` cùng các schema.
- Web: ESLint và `tsc --noEmit`.
- CI: GitHub Actions chạy lint và `make test` ở mỗi lần push. Eval không chạy trên CI vì cần GPU.
- Log: `structlog` định dạng JSON, gắn `job_id` và `topic_id`.

## Bảo mật và mạng

- Mọi cổng trong `compose.yaml` chỉ bind vào `127.0.0.1`.
- Secret đặt trong `.env` (không commit) và có `.env.example` làm mẫu.
- GitHub token chỉ cần quyền đọc.
- Nội dung tải từ web được coi là dữ liệu không tin cậy. Khi đưa vào prompt, nội dung này được đặt trong vùng phân tách rõ ràng và không bao giờ được thực thi.

## Cổng dịch vụ

| Service | Cổng | Vai trò |
|---|---|---|
| web | 3000 | Giao diện |
| api | 8080 | REST, SSE, Gia sư |
| llm-local | 8000 | llama.cpp (GPU) |
| embedder | 8001 | Embedding (CPU) |
| postgres | 5432 | Dữ liệu và vector |
| redis | 6379 | Hàng đợi, khóa LLM, dữ liệu tạm |
| worker, beat | – | Chạy nền và lịch hằng ngày |
