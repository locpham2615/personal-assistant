# Phase 0: Nền móng hạ tầng — Kiểm chứng

File này mô tả cách chứng minh [requirements.md](requirements.md) đã đạt. Mỗi mục có lệnh kiểm tra và kết quả mong đợi. Phase chỉ đóng khi mọi mục **P** đạt.

## 1. Test tự động (`make test`, chạy cả trên CI)

Không cần GPU, không gọi mạng (pytest chạy với `--disable-socket`). Embedder dùng `FakeEncoder`.

| ID | Test | Mong đợi | Yêu cầu |
|---|---|---|---|
| V-T1 | `GET /health` trước khi encoder nạp xong | 503 | R5.2 |
| V-T2 | `GET /health` sau khi nạp xong | 200 | R5.2 |
| V-T3 | `POST /embed` với `kind=document`, 3 câu | 200; `dim=1024`; 3 vector, mỗi vector 1024 số; chuẩn L2 ≈ 1 (sai số 1e-3) | R5.3 |
| V-T4 | `POST /embed` với `kind=query` | Encoder nhận được câu **đã thêm** instruction đúng định dạng | R5.4 |
| V-T5 | `POST /embed` với `kind=document` | Encoder nhận được câu **chưa thêm** instruction | R5.4 |
| V-T6 | `texts=[]` / 65 câu / `kind="foo"` | Cả ba trả 422 | R5.5 |
| V-T7 | `ruff check` và `ruff format --check` | Không có lỗi | R11.2 |
| V-T8 | `cp .env.example .env && docker compose config -q` | Exit 0 | R2.9 |
| V-T9 | Test tĩnh cho compose: đọc `docker compose config --format json` rồi kiểm tra | Mọi cổng có `host_ip == "127.0.0.1"`; không image nào dùng tag `latest` hay thiếu tag; đủ 8 service; 4 service thật có healthcheck | R2.1–R2.3, R2.6 |

## 2. Kiểm tra trên máy có GPU (chạy tay, ghi kết quả vào checklist ở mục 5)

| ID | Lệnh | Mong đợi | Yêu cầu |
|---|---|---|---|
| V-G1 | `docker context show` | `default` | D1 |
| V-G2 | `docker run --rm --gpus all ubuntu nvidia-smi` | In ra RTX 3050 | D1 |
| V-G3 | `make up` | Exit 0; `docker compose ps`: 4 service healthy, 4 service running | R2, R6 |
| V-G4 | `make smoke` | Mọi dòng ✓, exit 0, chạy dưới 60 giây | R7 |
| V-G5 | `curl -s 127.0.0.1:8000/v1/chat/completions -d '{"messages":[{"role":"user","content":"Xin chào"}],"max_tokens":32}'` | JSON có `choices[0].message.content` khác rỗng | Demo |
| V-G6 | `curl -s 127.0.0.1:8001/embed -H 'content-type: application/json' -d '{"texts":["Pod là gì?"],"kind":"query"}'` | JSON có `dim: 1024`. Thiếu header `content-type` thì FastAPI trả 422 (đúng hành vi). | Demo |
| V-G7 | `ss -tlnp \| grep -E ':(5432\|6379\|8000\|8001)\b'` | Mọi dòng đều là `127.0.0.1:` | R2.2 |
| V-G8 | Chạy `download-models.sh` lần thứ hai | In "đã có, bỏ qua", không tải lại | R3.3 |
| V-G9 | Sửa 1 byte trong file GGUF (trên bản sao), rồi chạy script | Báo sai hash, exit khác 0 | R3.2 |
| V-G10 | `make migrate`, `make seed`, `make eval` | In "chưa có…", exit 0 | R6 |

### Kiểm tra âm (smoke phải bắt được lỗi)

| ID | Cách gây lỗi | Mong đợi |
|---|---|---|
| V-N1 | `VRAM_LIMIT_MIB=100 make smoke` | Dòng VRAM ✗, exit khác 0 |
| V-N2 | `docker compose stop embedder && make smoke` | Các dòng của embedder ✗, exit khác 0 |
| V-N3 | `docker compose stop llm-local && make smoke` | Các dòng của LLM ✗, exit khác 0, smoke không bị treo quá 60 giây |
| V-N4 | Chạy `make up` khi context là `desktop-linux` | Dừng và báo lỗi về context |

## 3. Eval baseline (`make bench`)

**Thủ tục:** đóng các ứng dụng khác dùng GPU. Chạy `make up` và chờ healthy, rồi chạy `make bench`. Commit báo cáo.

**Báo cáo phải có** (R8.5): ngày, commit và cờ có thay đổi chưa commit, model và SHA256, tag và digest của image llama.cpp, cờ của server, GPU và driver, VRAM lúc rảnh, VRAM đỉnh, và bảng dưới đây.

| Prompt (token) | Đọc prompt tok/s (median [min–max]) | Sinh token tok/s (median [min–max]) | Số lần |
|---|---|---|---|
| ~512 | | | 5 |
| ~2048 | | | 5 |
| ~7000 | | | 5 |

**Ngưỡng:**

| Số đo | Ngưỡng | Loại |
|---|---|---|
| VRAM đỉnh (cả GPU, trong lúc bench) | ≤ 3891 MiB (3,8 GiB) | **Bắt buộc** |
| Tốc độ đọc prompt, tốc độ sinh token | Chưa đặt ngưỡng. Đây là baseline. | Ghi lại |
| Lệch giữa min và max của tốc độ sinh token ở mỗi mức | ≤ 15% so với median | Kiểm tra độ ổn định. Nếu vượt thì chạy lại và ghi chú. |
| Output của bench | Không chứa `<think>` | Kiểm tra cấu hình |

Sau khi có baseline, ghi số thực tế vào mục "Kết quả" bên dưới. Nếu đặt ngưỡng cho Phase 1 (ví dụ timeout) thì ghi luôn ở đó.

## 4. Kiểm tra máy sạch (V-C1) — điều kiện "Xong khi"

Mô phỏng máy sạch ngay trên máy hiện tại:

```bash
docker compose down -v                       # xóa container và volume (pgdata, hf-cache)
docker image rm $(docker compose config --images) 2>/dev/null
git clone <repo> /tmp/pa-clean && cd /tmp/pa-clean   # bản clone mới: không có .env, không có models/
cp .env.example .env
make up && make smoke
```

**Mong đợi:** không phải làm gì thêm ngoài các lệnh trên. `make smoke` đạt toàn bộ. Ghi lại tổng thời gian từ `make up` tới khi smoke xanh (gồm tải model).

Kiểm thêm: chạy `make down && make up` lần hai, phải healthy trong ≤ 3 phút (NF4).

## 5. Checklist đóng phase

- [x] CI xanh trên commit cuối của `feature/infra` (V-T1–V-T9): `095bc60`, cả lượt chạy push lẫn pull_request; PR #1 đã merge vào `main` (`8e5ad7c`), CI trên `main` cũng xanh.
- [x] V-G1–V-G10 đạt
- [x] V-N1–V-N4 đạt
- [x] `backend/evals/reports/<ngày>-baseline-llm.{md,json}` đã commit, VRAM đỉnh ≤ 3,8 GiB
- [x] V-C1 (máy sạch) đạt, đã ghi thời gian
- [x] `.claude/rules/infra.md` và README đã cập nhật
- [x] `git ls-files` không chứa `.env` hay `*.gguf`
- [x] Mọi image được ghim (V-T9)
- [x] Đã điền mục "Kết quả" bên dưới. Nếu lịch lệch quá 2 ngày thì đã cập nhật roadmap.

## Demo (2 phút)

1. `docker compose ps`: 8 service, 4 service healthy.
2. `make smoke`: tất cả ✓.
3. `curl` tới llm-local (V-G5) và embedder (V-G6).
4. Mở báo cáo baseline: VRAM đỉnh so với ngưỡng 3,8 GiB, bảng token/giây.

## Kết quả

Đo ngày 16/12/2026 trên RTX 3050 Laptop 4 GB, driver 580.95.05. Chi tiết: [`backend/evals/reports/2026-12-16-baseline-llm.md`](../../../backend/evals/reports/2026-12-16-baseline-llm.md).

| Mục | Giá trị |
|---|---|
| Commit | Bench chạy ở `7acc0af`; báo cáo commit ở `33c29f9` |
| VRAM đỉnh | **3114 MiB / 3891 MiB, đạt**; server nạp model, chưa có request: 3104 MiB. Còn dư ~780 MiB nên chưa cần bước nào trong infra.md. |
| Đọc prompt / sinh token ở ~7000 token (median) | 1586 / 42,2 tok/s (ở ~512 token: 1502 / 45,4 tok/s). Lệch min–max ≤ 1%. |
| Embedder CPU (R8.7) | 0,45 đoạn/giây (lô 32 đoạn ~450 token, 4 luồng): **chậm**, Phase 6 cần tính tới |
| Thời gian máy sạch → smoke xanh | 1381 s (~23 phút, gồm kéo image CUDA, build embedder, tải GGUF 2,7 GB và model embedding 1,2 GB). Không giữ build cache của BuildKit. |
| Thời gian `make up` lần hai | 14–22 s |
| Ghi chú, lệch so với spec | (1) Thinking tắt mặc định ở server bằng `--chat-template-kwargs` (người dùng chốt 16/12), vì Qwen3.5 mặc định bật thinking làm V-G5 trả `content` rỗng. (2) V-G6: lệnh mẫu thêm header `content-type: application/json`. (3) Laptop suspend làm hỏng CUDA context của llm-local trong khi `/health` vẫn báo healthy; `make bench` giờ chặn suspend bằng `systemd-inhibit`, cách xử lý ghi trong infra.md. (4) Mọi image kéo về đều ghim digest, không riêng llama.cpp. (5) `Encoder.encode(texts)` không nhận `kind`: route tự thêm instruction. (6) PR #1 merge vào `main` ngày 16/12/2026, xong trước lịch 5 ngày nên không cần cập nhật roadmap. |
