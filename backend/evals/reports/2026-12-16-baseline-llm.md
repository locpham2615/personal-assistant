# Baseline LLM — 2026-12-16

Sinh bởi `make bench` (infra/scripts/bench.py) lúc 2026-12-16T18:27:53+07:00. File này render từ file `.json` cùng tên.

## Kết luận

- **VRAM đỉnh: 3114 MiB / ngưỡng 3891 MiB → ĐẠT** (lúc rảnh 3104 MiB, 2981 mẫu, mỗi ~100 ms).
- Số token prompt trong ±5% mục tiêu: có.
- Output không chứa thinking: đúng.
- Tốc độ sinh ổn định (lệch ≤ 15% median): có.

## Tốc độ llm-local

Mỗi mức: 1 lần khởi động + 5 lần đo, sinh 256 token, `temperature 0`, `cache_prompt false`, tắt thinking. Số đo lấy từ `timings` của llama-server.

| Prompt mục tiêu | Prompt thật | Đọc prompt tok/s, median [min–max] | Sinh token tok/s, median [min–max] | Lệch sinh | Số lần |
|---|---|---|---|---|---|
| ~512 | 513 (+0.2%) | 1516.33 [1473.39–1529.12] | 45.41 [45.07–45.9] | 1.8% | 5 |
| ~2048 | 2049 (+0.05%) | 1609.18 [1590.8–1621.78] | 43.99 [43.91–44.28] | 0.8% | 5 |
| ~7000 | 7001 (+0.01%) | 1583.15 [1574.04–1588.92] | 41.95 [41.76–42.0] | 0.6% | 5 |

## Embedder (CPU)

Lô 32 đoạn, mỗi đoạn ~450 token, `EMBED_THREADS=4`, 3 lần: **0.42 đoạn/giây** [0.38–0.47].

## Môi trường

| Mục | Giá trị |
|---|---|
| Commit | `230c6f6ee778ea0c938aae9578222c9e10f80e45` |
| Model | `Qwen3.5-4B-Q4_K_M.gguf` (unsloth/Qwen3.5-4B-GGUF@e87f176479d0) |
| SHA256 model | `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` |
| Image llama.cpp | `ghcr.io/ggml-org/llama.cpp:server-cuda-b13360@sha256:758a96907834290d4768c2c283c425d6b36d0c919bce526929bb458e3bfe2293` |
| RepoDigests | `ghcr.io/ggml-org/llama.cpp@sha256:758a96907834290d4768c2c283c425d6b36d0c919bce526929bb458e3bfe2293` |
| Build llama-server | b13360-ef7927ca1 |
| Cờ server | `-m /models/Qwen3.5-4B-Q4_K_M.gguf --host 0.0.0.0 --port 8000 --ctx-size 8192 --parallel 1 --n-gpu-layers 999 --flash-attn on --jinja` |
| GPU | NVIDIA GeForce RTX 3050 Laptop GPU, 4096 MiB, driver 580.95.05 |
