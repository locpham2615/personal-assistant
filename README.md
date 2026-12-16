# Trợ lý học tập cá nhân

Web app chạy trên máy cá nhân, dành cho một người dùng. Bạn gõ tên một chủ đề bất kỳ, ví dụ "Kubernetes" hay "AI agent". Hệ thống tự tìm nguồn, dựng lộ trình học, viết bài có trích dẫn, ra quiz và cập nhật tin mới mỗi ngày.


## Tính năng

| Tính năng | Mô tả | Giai đoạn |
|---|---|---|
| Quản lý chủ đề | Sinh phạm vi và từ khóa từ tên chủ đề, sửa tay được | 1 |
| Tìm và chấm nguồn | Tài liệu chính thức, blog, GitHub, arXiv; mỗi nguồn có điểm và lý do | 2 |
| Kiến thức nền | Lộ trình Cơ bản → Trung cấp → Nâng cao, bạn duyệt trước khi hệ thống viết bài | 3 |
| Song ngữ Việt/Anh | Mọi nội dung có hai bản, giữ thuật ngữ theo glossary | 4 |
| Quiz và ôn tập | Quiz cho từng bài và từng tin, ôn ngắt quãng bằng FSRS | 4–5 |
| Tin tức | Tối đa 5 tin mỗi chủ đề lúc 5:00 hằng ngày; chỉ lưu tóm tắt và link | 5 |
| Gia sư | Chatbot trả lời từ kho kiến thức, luôn trích nguồn, giải thích bằng sơ đồ | 6 |
| Thống kê điểm yếu | Dựa trên kết quả quiz | 7 |

## Kiến trúc

```mermaid
flowchart LR
  U[Trình duyệt] --> W[web<br/>Next.js]
  W --> A[api<br/>FastAPI + Gia sư]
  A --> P[(postgres<br/>pgvector)]
  A --> R[(redis)]
  B[beat] --> R
  R --> K[worker<br/>Celery + LangGraph]
  K --> P
  A --> L[llm-local<br/>llama.cpp, GPU]
  K --> L
  A --> E[embedder<br/>CPU]
  K --> E
  K --> N[Tavily, GitHub,<br/>arXiv, RSS]
```

- Bộ điều phối là graph LangGraph cố định, không dùng LLM để chọn luồng. Có 8 agent, mỗi agent làm một việc.
- LLM là Qwen3.5 4B (GGUF Q4_K_M) chạy bằng llama.cpp trên GPU 4 GB. Context 8K, mỗi lúc một request, nên việc nặng chạy nền và có thể mất nhiều phút.
- LLM và embedding chạy trên máy bạn. Từ khóa tìm kiếm vẫn được gửi tới Tavily, GitHub và arXiv.

Sứ mệnh, stack và lộ trình: [`specs/`](specs/) ([mission](specs/mission.md), [tech-stack](specs/tech-stack.md), [roadmap](specs/roadmap.md)).

## Yêu cầu

- GPU NVIDIA có ít nhất 4 GB VRAM, kèm driver.
- Linux: **Docker Engine** (không dùng Docker Desktop: Docker Desktop trên Linux chạy trong VM nên container không thấy GPU) cùng plugin Compose và **NVIDIA Container Toolkit**. Cách cài trên Fedora: [`.claude/rules/infra.md`](.claude/rules/infra.md#docker-engine-và-gpu-trên-fedora).
- `make`, [`uv`](https://docs.astral.sh/uv/) (chạy test, smoke, bench).
- API key của Tavily và token GitHub (cần từ Phase 4).
- Tùy chọn: tài khoản Cloudflare để tạo ảnh minh họa.
- Khoảng 10 GB đĩa trống cho image và model.

Kiểm tra Docker thấy GPU:

```bash
docker context show                              # phải là default, không phải desktop-linux
docker run --rm --gpus all ubuntu nvidia-smi     # in ra tên GPU
```

## Cài đặt

```bash
cp .env.example .env      # rồi điền các key bên dưới
make up                   # tải model GGUF (~2,7 GB, kiểm SHA256) rồi bật service, chờ healthy
make migrate
make seed
make smoke                # mọi dòng ✓
make bench                # tùy chọn: đo VRAM và token/giây, ghi báo cáo vào backend/evals/reports/
```

Lần chạy đầu tải model LLM khoảng 2,7 GB và model embedding khoảng 1,2 GB nên khởi động lâu. Khi `make smoke` đạt, mở <http://localhost:3000>.

| Biến | Bắt buộc | Dùng để |
|---|---|---|
| `TAVILY_API_KEY` | Có | Tìm web |
| `GITHUB_TOKEN` | Có | Tìm repo; không cần cấp quyền ghi |
| `LLM_BASE_URL` | Có sẵn mặc định | Địa chỉ llama.cpp, `http://llm-local:8000/v1` |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Không | Tạo ảnh minh họa |

Các biến còn lại (Postgres, model và revision, số luồng embedder, ngưỡng VRAM) có chú thích trong [`.env.example`](.env.example).

## Lệnh thường dùng

| Lệnh | Việc |
|---|---|
| `make up` / `make down` | Bật / tắt toàn bộ service |
| `make migrate` | Cập nhật cấu trúc database |
| `make seed` | Nạp settings và glossary mặc định |
| `make test` | Chạy test, không cần GPU và không gọi mạng |
| `make eval` | Đo chất lượng bằng LLM thật, chạy lâu |
| `make smoke` | Kiểm tra nhanh service, GPU, JSON schema, embedder và VRAM đỉnh |
| `make bench` | Đo baseline VRAM và token/giây ở prompt 512/2048/7000 token, ghi báo cáo `.md` và `.json` |
| `make help` | Liệt kê mọi target |

## Service

| Service | Cổng | Vai trò |
|---|---|---|
| web | 3000 | Giao diện |
| api | 8080 | REST, SSE, Gia sư |
| llm-local | 8000 | llama.cpp (GPU) |
| embedder | 8001 | Qwen3-Embedding-0.6B (CPU) |
| postgres | 5432 | Dữ liệu và vector |
| redis | 6379 | Hàng đợi, dữ liệu tạm |
| worker, beat | – | Chạy nền và lịch hằng ngày |

**Bảo mật:** app không có đăng nhập. Mọi cổng chỉ mở trên `127.0.0.1`; đừng đưa ra mạng LAN hay internet.

## Cấu trúc thư mục

```
backend/                   Python 3.12, uv; dùng chung cho api, worker, beat
  app/
    api/                   route REST, SSE, Gia sư
    core/                  cấu hình, log, khóa điều phối LLM
    db/                    model SQLAlchemy, migration Alembic
    llm/                   client llama.cpp, output có cấu trúc, đếm token
    agents/                8 agent và graph LangGraph
    services/              nghiệp vụ: chủ đề, nguồn, bài, quiz, FSRS, tin tức
    retrieval/             chunk, embed, truy xuất pgvector
    workers/               task Celery, lịch beat
  tests/                   test chạy không cần GPU và không gọi mạng
  evals/
    datasets/              dữ liệu eval dạng JSONL
    labels/                nhãn chấm tay
    reports/               báo cáo eval đã chạy (được commit)
embedder/                  service embedding (FastAPI, CPU)
web/                       giao diện Next.js (TypeScript, pnpm)
infra/                     cấu hình llama.cpp, script tải model, init Postgres
specs/                     sứ mệnh, stack, roadmap
  features/                spec của từng phase
  decisions/               ghi chép quyết định kiến trúc (ADR)
.claude/rules/             quy tắc cho Claude Code về hạ tầng
compose.yaml, Makefile, .env.example
```

## Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| `llm-local` báo hết VRAM | Tắt app khác đang dùng GPU, rồi theo các bước trong [`.claude/rules/infra.md`](.claude/rules/infra.md) |
| `llm-local` mãi chưa healthy | Xem `docker compose logs -f llm-local`; lần đầu có thể đang tải model |
| Chủ đề dừng ở "đang chấm điểm" | Xem `docker compose logs -f worker`, rồi bấm thử lại trên trang chủ đề |
| Không tìm được nguồn web | Kiểm tra `TAVILY_API_KEY` và hạn mức còn lại trong tài khoản Tavily |

