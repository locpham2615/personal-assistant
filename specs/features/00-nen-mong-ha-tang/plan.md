# Phase 0: Nền móng hạ tầng — Kế hoạch

Kế hoạch thực hiện cho [requirements.md](requirements.md). Cách kiểm tra từng phần nằm trong [validation.md](validation.md).

## Hiện trạng máy (kiểm ngày 16/12/2026)

| Mục | Hiện trạng | Hệ quả |
|---|---|---|
| GPU | RTX 3050 Laptop 4096 MiB, driver 580.95, lúc rảnh dùng khoảng 12 MiB | Đủ cho mục tiêu. Màn hình đang chạy trên iGPU. |
| Docker | Context đang dùng là `desktop-linux` (Docker Desktop), runtime chỉ có `runc` | **Phải chuyển sang Docker Engine gốc** (D1) |
| NVIDIA Container Toolkit | Chưa cài (không có `nvidia-ctk`, không có CDI) | Việc đầu tiên của ngày 1 |
| Python | `uv` có sẵn. `.python-version` ở gốc là 3.14 | Xóa. Các project dùng 3.12. |
| pnpm, gh | Chưa có | Phase 0 không cần (web chỉ là container giữ chỗ) |
| RAM, CPU, đĩa | 15 GB RAM, 12 luồng, đĩa còn 47 GB | Đủ. Image CUDA, torch CPU và model tổng cộng khoảng 10 GB. |
| OS | Fedora 42, SELinux | Bind mount cần nhãn `:z` |

## Cấu trúc file sẽ tạo

```
compose.yaml
Makefile
.env.example
.gitignore                         (cập nhật)
.github/workflows/ci.yml
.claude/rules/infra.md
infra/
  postgres/init/01-pgvector.sql
  llama/README.md                  giải thích từng cờ của llama-server
  scripts/download-models.sh
  scripts/smoke.py                 PEP 723, chạy bằng uv run
  scripts/bench.py                 PEP 723, chạy bằng uv run
  scripts/vram_probe.py            module dùng chung: đọc nvidia-smi ở luồng nền
embedder/
  pyproject.toml, uv.lock, .python-version (3.12)
  Dockerfile
  app/main.py                      FastAPI: /health, /embed
  app/encoder.py                   lớp Encoder (thật / giả)
  tests/test_api.py
backend/
  app/{api,core,db,llm,agents,services,retrieval,workers}/.gitkeep
  tests/.gitkeep
  evals/{datasets,labels}/.gitkeep
  evals/reports/                   báo cáo baseline nằm ở đây
web/.gitkeep
specs/decisions/.gitkeep
models/                            (gitignore) chứa file GGUF
```

## Thiết kế chính

### Compose

- **postgres:** image `pgvector/pgvector:<pg17-tag>`. Mount `infra/postgres/init` vào `/docker-entrypoint-initdb.d:ro,z`. Volume `pgdata`. Healthcheck dùng `pg_isready`.
- **redis:** image `redis:<7.x-alpine>`. Healthcheck dùng `redis-cli ping`. Chưa bật lưu trữ bền (Phase 2 sẽ quyết).
- **llm-local:** image `ghcr.io/ggml-org/llama.cpp:server-cuda-<bNNNN>@sha256:...`. Mount `./models:/models:ro,z`. Command:
  `-m /models/<file>.gguf --host 0.0.0.0 --port 8000 --ctx-size 8192 --parallel 1 --n-gpu-layers 999 --flash-attn on --jinja`.
  Healthcheck gọi `curl -f localhost:8000/health`, `start_period` 120 giây.
- **embedder:** build từ `embedder/`. Mount volume `hf-cache:/root/.cache/huggingface`. Biến môi trường gồm `EMBED_MODEL`, `EMBED_MODEL_REVISION`, `EMBED_THREADS` và `EMBED_MAX_BATCH`. Healthcheck gọi `/health`, `start_period` 300 giây vì lần đầu phải tải model.
- **api, worker, beat, web:** image `busybox:<tag>`, command `sleep infinity`, label `placeholder=true`. Không có cổng.
- **Cổng:** `127.0.0.1:5432`, `127.0.0.1:6379`, `127.0.0.1:8000`, `127.0.0.1:8001`. Chưa publish 8080 và 3000 vì đó là service giữ chỗ.

### Embedder

- `Encoder` là một protocol có `encode(texts, kind) -> list[list[float]]` và thuộc tính `dim`. `SentenceTransformerEncoder` là bản thật. `FakeEncoder` dùng trong test, trả vector cố định 1024 chiều sinh từ hash.
- App nạp encoder trong `lifespan`. `/health` trả 503 cho tới khi nạp xong.
- Câu truy vấn được định dạng theo đúng model card của Qwen3-Embedding (`Instruct: <task>\nQuery:<text>`). Instruction mặc định đặt trong cấu hình. Sẽ kiểm lại định dạng với model card trước khi code.
- Dockerfile cài torch từ index `https://download.pytorch.org/whl/cpu` qua cấu hình `uv` (`[tool.uv.sources]`), không cài bản CUDA.

### Smoke và bench

- `vram_probe.py` chạy luồng nền gọi `nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits` khoảng 100 ms một lần, giữ giá trị lớn nhất. Script chạy trên host vì Makefile chạy trên host.
- `smoke.py` dùng `httpx` và `pydantic`. Trạng thái container đọc bằng `docker compose ps --format json`. Postgres và Redis được kiểm qua `docker compose exec` (`psql` và `redis-cli`), nên host không cần cài driver.
- `bench.py`:
  1. Đọc VRAM lúc rảnh.
  2. Dựng prompt với số token mục tiêu bằng cách lặp một đoạn văn cố định, rồi cắt cho đúng qua `/tokenize`.
  3. Với mỗi mức 512, 2048 và 7000 token: chạy 1 lần khởi động và 5 lần đo, gửi `/v1/chat/completions` với `max_tokens 256`, `temperature 0`, `cache_prompt false` và tắt thinking (`chat_template_kwargs.enable_thinking=false`), rồi lấy `timings.prompt_per_second` và `timings.predicted_per_second`.
  4. (N) Đo thông lượng embedder.
  5. Ghi báo cáo `.json` theo cấu trúc cố định, rồi render `.md` từ file `.json`.
- Cờ của server được lấy từ `docker compose config --format json`. Digest của image được lấy từ `docker inspect`.

### CI

- Job `lint`: `uv` cùng `ruff check` và `ruff format --check` trên `embedder/` và `infra/scripts/`.
- Job `compose`: `cp .env.example .env && docker compose config -q`.
- Job `test`: `make test`. Embedder cài torch CPU và dùng `FakeEncoder`. Pytest chạy với `pytest-socket` (`--disable-socket --allow-unix-socket`) để bảo đảm không có request mạng nào.

## Thứ tự công việc

Mỗi bước kết thúc bằng một commit nhỏ trên nhánh `feature/infra`.

### Ngày 1 (16/12): môi trường và dọn dẹp
1. Cài Docker Engine (repo của Docker cho Fedora) và `nvidia-container-toolkit`. Chạy `nvidia-ctk runtime configure --runtime=docker`, rồi `docker context use default`.
2. Kiểm tra bằng `docker run --rm --gpus all ubuntu nvidia-smi`. **Đây là cổng chặn: chưa đạt thì chưa làm tiếp.**
3. Xóa khung `uv init` và dựng cây thư mục (R1).
4. Chốt repo, revision và SHA256 của GGUF. Chốt tag và digest của các image.
5. Viết `download-models.sh` (R3).

### Ngày 2 (17/12): compose và LLM
6. Viết `compose.yaml` cho postgres, redis, llm-local và bốn service giữ chỗ (R2, R4).
7. Viết `.env.example` (R9), cùng `Makefile` với `up`, `down`, `help` và các target in "chưa có" (R6).
8. Chạy `make up`, rồi `curl` tới `/health` và `/v1/chat/completions`. Xem VRAM bằng `nvidia-smi` lần đầu. Nếu vượt 3,8 GiB thì làm theo các bước trong infra.md ngay lúc này.

### Ngày 3 (18/12): embedder
9. Tạo project `embedder/` (uv, Python 3.12, torch CPU), kèm `Encoder` và các route (R5).
10. Viết test với `FakeEncoder`: health, embed query và document, các lỗi 422 (V-T*).
11. Viết Dockerfile, thêm embedder vào compose và nối `make test`.

### Ngày 4 (19/12): smoke, bench, rules
12. Viết `vram_probe.py` và `smoke.py` (R7), nối vào `make smoke`.
13. Viết `bench.py` (R8). Chạy và commit báo cáo baseline đầu tiên.
14. Viết `.claude/rules/infra.md` (R10).

### Ngày 5 (20/12): CI, README, đóng phase
15. Viết `.github/workflows/ci.yml` (R11). Push và xem CI xanh.
16. Cập nhật README (R12).
17. Chạy kiểm tra máy sạch (V-C1 trong validation.md) và toàn bộ checklist.
18. Mở PR `feature/infra` vào `main`. Nếu trễ quá 2 ngày thì cập nhật roadmap.

## Rủi ro và cách xử lý

| Rủi ro | Khả năng | Cách xử lý |
|---|---|---|
| Docker Engine và Docker Desktop dùng chung lệnh `docker`, dễ chạy nhầm context | Trung bình | `make up` kiểm `docker context show` và dừng nếu context là `desktop-linux` |
| VRAM đỉnh vượt 3,8 GiB khi ctx 8K | Thấp đến trung bình | KV cache `q8_0`, giảm `--ubatch-size`, rồi mới đổi lượng tử (có ADR) |
| Bản llama.cpp ghim chưa hỗ trợ kiến trúc Qwen3.5 | Thấp | Chọn build mới hơn ngày phát hành model. Smoke R7.5 sẽ bắt lỗi này. |
| Template chat bật thinking theo mặc định, làm sai số đo sinh token | Trung bình | Tắt ở mức request. Bench kiểm output không có `<think>`. |
| SELinux chặn bind mount | Cao nếu quên | Dùng `:z` cho mọi bind mount (R2.8) |
| Image torch CPU nặng, CI chậm | Trung bình | Cache của `uv` trong CI. Chấp nhận CI chạy khoảng 3–5 phút. |
| Tải model từ Hugging Face chậm hoặc lỗi giữa chừng | Trung bình | Script tải tiếp được (`curl -C -`) và kiểm SHA256 |

## Việc chuyển sang Phase 1

- Tạo project `uv` trong `backend/` và Dockerfile thật cho api và worker.
- Dùng số đo token/giây của baseline để đặt timeout và ngân sách token cho `app/llm/`.
