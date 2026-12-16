# Phase 0: Nền móng hạ tầng — Yêu cầu

- **Thời gian:** 16/12 – 20/12/2026 (5 ngày)
- **Mục tiêu:** trên máy sạch, chỉ cần `make up` để bật toàn bộ service. `make smoke` báo xanh. Có số đo baseline về VRAM và token/giây.
- **Liên quan:** [roadmap](../../roadmap.md#phase-0-nền-móng-hạ-tầng), [tech-stack](../../tech-stack.md), [plan](plan.md), [validation](validation.md)

## Quyết định đã chốt khi phỏng vấn (16/12/2026)

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Dùng Docker Engine gốc (context `default`) kèm `nvidia-container-toolkit`, không dùng Docker Desktop | Docker Desktop trên Linux chạy trong VM nên container không dùng được GPU NVIDIA. Cách này khớp với README. |
| D2 | api, worker, beat và web chỉ là **container giữ chỗ** (`sleep infinity`) | Phase 0 tập trung vào hạ tầng. Phase 1–2 mới dựng Dockerfile thật. |
| D3 | embedder dùng FastAPI + sentence-transformers (torch CPU) | Khớp tech-stack nên không cần ADR. Phần instruction cho câu truy vấn được viết tay. |
| D4 | Đo baseline bằng script lặp lại được, chạy qua `make bench`, ghi báo cáo `.md` và `.json` | Mission đòi mọi số đo có bằng chứng. Phase 15 chạy lại script này để so các biến thể. |
| D5 | `make smoke` chỉ chạy một phần nhỏ của bench (request ngắn, request có JSON schema, kiểm VRAM) | Smoke cần nhanh. Bench đầy đủ mất vài phút. |

## Yêu cầu chức năng

Mức ưu tiên: **P** là bắt buộc để đóng phase. **N** là nên có; nếu trễ thì dời sang Phase 1.

### R1. Dọn khung và cấu trúc thư mục — P

- R1.1 Xóa `src/`, `pyproject.toml` và `.python-version` (3.14) ở thư mục gốc. Ở thư mục gốc không còn project Python nào.
- R1.2 Tạo cây thư mục như phần "Cấu trúc thư mục" trong README. Thư mục còn trống thì giữ bằng `.gitkeep`.
- R1.3 Mọi project Python dùng Python 3.12 (`requires-python = ">=3.12,<3.13"`).
- R1.4 `.gitignore` bỏ qua `.env`, `models/`, `.venv/`, cache của Python, Node và Next.js. Không bỏ qua `backend/evals/reports/`.

### R2. `compose.yaml` — P

- R2.1 Có đủ 8 service: `postgres`, `redis`, `llm-local`, `embedder`, `api`, `worker`, `beat`, `web`.
- R2.2 **Mọi cổng publish đều bind `127.0.0.1`.** Không có cổng nào bind `0.0.0.0` hay thiếu host IP.
- R2.3 Mọi image đều ghim tag cụ thể, không dùng `latest`. Image của llama.cpp ghim thêm digest.
- R2.4 `postgres` dùng image có sẵn pgvector. Một script init chạy `CREATE EXTENSION IF NOT EXISTS vector`. Dữ liệu nằm trong named volume.
- R2.5 `llm-local` xin GPU bằng `deploy.resources.reservations.devices` (driver `nvidia`, count 1). Model GGUF được mount chỉ đọc từ `./models`.
- R2.6 Bốn service thật (`postgres`, `redis`, `llm-local`, `embedder`) đều có `healthcheck`. `llm-local` và `embedder` có `start_period` đủ dài cho lần khởi động đầu.
- R2.7 Bốn service giữ chỗ dùng một image nhỏ đã ghim, chạy `sleep infinity`, có label `placeholder=true` và không publish cổng.
- R2.8 Bind mount có nhãn SELinux (`:z`) để chạy được trên Fedora khi SELinux ở chế độ enforcing.
- R2.9 Cấu hình đọc từ `.env`. `docker compose config` chạy được khi `.env` chỉ là bản sao của `.env.example`.

### R3. Tải model — P

- R3.1 `infra/scripts/download-models.sh` tải Qwen3.5 4B GGUF Q4_K_M, chỉ phần text, không tải `mmproj`. Nguồn là Hugging Face với repo và revision được ghim.
- R3.2 Mỗi file được kiểm SHA256 với giá trị ghi trong script. Sai hash thì xóa file và báo lỗi.
- R3.3 Script idempotent: nếu file đã có và đúng hash thì bỏ qua, không tải lại.
- R3.4 Model embedding Qwen3-Embedding-0.6B được tải ở lần đầu `embedder` khởi động, vào named volume `hf-cache`, theo revision ghim qua biến môi trường.

### R4. Cấu hình llama.cpp — P

- R4.1 `llama-server` chạy với `--ctx-size 8192 --parallel 1`, đưa toàn bộ layer lên GPU, bật flash attention và `--jinja`.
- R4.2 Server lắng nghe cổng 8000 trong container, có API tương thích OpenAI tại `/v1`, và `/health`.
- R4.3 Cờ khởi động nằm ở một chỗ duy nhất (`compose.yaml` hoặc `infra/llama/`), có chú thích. Bench đọc lại các cờ này để ghi vào báo cáo.

### R5. Service `embedder` — P

- R5.1 `embedder/` là một project `uv` riêng: FastAPI và sentence-transformers, torch lấy từ index CPU. Có Dockerfile riêng.
- R5.2 `GET /health` chỉ trả 200 khi model đã nạp xong.
- R5.3 `POST /embed` nhận `{"texts": [...], "kind": "query" | "document"}` và trả `{"model", "dim", "vectors"}`. Vector 1024 chiều, đã chuẩn hóa L2.
- R5.4 Với `kind = "query"`, mỗi câu được thêm instruction theo đúng định dạng mà model card của Qwen3-Embedding hướng dẫn. Với `"document"` thì không thêm.
- R5.5 Input sai trả 422: danh sách rỗng, quá `EMBED_MAX_BATCH` câu (mặc định 64), hoặc `kind` lạ.
- R5.6 Số luồng CPU cấu hình qua biến môi trường.

### R6. `Makefile` — P

| Target | Hành vi |
|---|---|
| `up` | Gọi script tải model, sau đó `docker compose up -d --wait` |
| `down` | `docker compose down`, giữ volume |
| `migrate`, `seed` | In "chưa có, xem Phase 1–3", exit 0 |
| `test` | Chạy lint (ruff) và pytest. Không cần GPU, không gọi mạng ngoài |
| `eval` | In "chưa có, xem Phase 1", exit 0 |
| `smoke` | Chạy R7 |
| `bench` | Chạy R8 |
| `help` | Liệt kê các target (là target mặc định) |

### R7. `make smoke` — P

Mỗi mục in một dòng ✓ hoặc ✗. Chỉ cần một mục ✗ là exit khác 0.

- R7.1 Bốn service thật ở trạng thái healthy, bốn service giữ chỗ ở trạng thái running.
- R7.2 Postgres có extension `vector`.
- R7.3 Redis trả lời `PING`.
- R7.4 Container `llm-local` thấy GPU (`nvidia-smi` chạy được bên trong container).
- R7.5 llm-local trả lời một request chat ngắn.
- R7.6 llm-local trả output hợp lệ với một JSON schema nhỏ (gửi qua `response_format`), và output này qua được kiểm tra bằng Pydantic.
- R7.7 embedder trả vector 1024 chiều cho cả `query` và `document`.
- R7.8 VRAM đỉnh đo trong lúc smoke chạy phải ≤ `VRAM_LIMIT_MIB` (mặc định **3891 MiB = 3,8 GiB**).
- R7.9 Khi các service đã sẵn sàng, smoke chạy xong trong vòng 60 giây.

### R8. `make bench` (eval baseline) — P

- R8.1 Đo ở 3 độ dài prompt: khoảng 512, 2048 và 7000 token. Đếm bằng `/tokenize` của server, sai lệch so với mục tiêu tối đa ±5%. Mỗi lần sinh 256 token.
- R8.2 Mỗi mức chạy 1 lần khởi động rồi 5 lần đo. Lấy median, min và max của tốc độ đọc prompt và tốc độ sinh token (token/giây), đọc từ trường `timings` của `llama-server`.
- R8.3 Tắt prompt cache (`cache_prompt: false`) để đo đúng tốc độ đọc prompt. Đặt `temperature 0`. Tắt chế độ thinking ở mức request.
- R8.4 VRAM đỉnh lấy bằng cách đọc `nvidia-smi` khoảng 100 ms một lần trong suốt lúc bench chạy, dùng `memory.used` của cả GPU. Ghi thêm VRAM lúc rảnh trước khi bench.
- R8.5 Ghi `backend/evals/reports/<YYYY-MM-DD>-baseline-llm.md` và `.json`. Báo cáo có: ngày, commit hash, cờ cho biết có thay đổi chưa commit không, tên file model và SHA256, tag và digest của image llama.cpp, cờ của server, tên GPU và driver, cùng mọi số đo ở trên.
- R8.6 Báo cáo nói rõ đạt hay không đạt so với mục tiêu VRAM đỉnh ≤ 3,8 GiB.
- R8.7 (N) Đo thêm thông lượng của embedder trên CPU: lô 32 đoạn, mỗi đoạn khoảng 450 token, tính bằng đoạn/giây. Phase 6 sẽ cần số này.

### R9. `.env.example` — P

- R9.1 Có mọi biến mà compose và các script dùng: `POSTGRES_*`, `TAVILY_API_KEY`, `GITHUB_TOKEN`, `LLM_BASE_URL`, `EMBEDDER_URL`, `CLOUDFLARE_*`, `VRAM_LIMIT_MIB`, các biến về model và revision, số luồng của embedder.
- R9.2 Không chứa secret thật. Mỗi biến có một dòng chú thích.

### R10. `.claude/rules/infra.md` — P

- R10.1 Hướng dẫn xử lý khi hết VRAM, theo thứ tự: kiểm tra tiến trình khác đang dùng GPU, lượng tử KV cache (`q8_0`), giảm `--ubatch-size`, rồi mới đổi sang mức lượng tử thấp hơn. Bước cuối phải có ADR.
- R10.2 Ghi các ràng buộc không được tự đổi: ctx 8192, parallel 1, cổng chỉ bind 127.0.0.1, image phải ghim.
- R10.3 Ghi cách cài và kiểm tra Docker Engine cùng `nvidia-container-toolkit` trên Fedora, và lưu ý không dùng context `desktop-linux`.

### R11. CI — P

- R11.1 `.github/workflows/ci.yml` chạy ở mỗi lần push và pull request.
- R11.2 Các bước: `ruff check`, `ruff format --check`, `docker compose config -q` (dùng `.env.example`), `make test`.
- R11.3 CI không cần GPU và không tải model. Có cache cho `uv`.

### R12. README — P

- R12.1 Cập nhật phần "Yêu cầu" và "Cài đặt": Docker Engine thay cho Docker Desktop trên Linux, cách kiểm tra GPU trong container, thêm `make bench`.

## Yêu cầu phi chức năng

| # | Yêu cầu |
|---|---|
| NF1 | `make test` không cần GPU, không gọi mạng ngoài và không tải model. Test của embedder thay model thật bằng encoder giả. |
| NF2 | Có thể tái lập: image, model và thư viện đều được ghim (`uv.lock`, tag và digest, SHA256). |
| NF3 | Không có secret nào trong git. |
| NF4 | Khi đã có model và image trong máy, `make up` lần thứ hai healthy trong ≤ 3 phút. |
| NF5 | Script đo và smoke viết bằng Python 3.12, chạy bằng `uv run`, khai báo dependency theo PEP 723. Không phụ thuộc vào project `backend/`. |

## Ngoài phạm vi

- Dockerfile và code thật cho api, worker, beat và web.
- Schema DB, Alembic, `make migrate` và `make seed` thật.
- Lớp `app/llm/`, cổng điều phối LLM, `FakeLLM`, runner eval (đều thuộc Phase 1).
- Mọi eval về chất lượng AI.
- Tối ưu VRAM ngoài các bước cần để đạt ≤ 3,8 GiB.
- Hỗ trợ Windows/WSL2 và podman.

## Câu hỏi còn mở

- Repo Hugging Face cụ thể của Qwen3.5 4B GGUF Q4_K_M, kèm revision và SHA256, sẽ chốt ở ngày 1. Nếu bản Q4_K_M cùng KV cache 8K vượt 3,8 GiB thì làm theo R10.1. Đổi mức lượng tử phải có ADR.
