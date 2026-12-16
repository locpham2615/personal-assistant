# Baseline LLM — 2026-12-16

Sinh bởi `make bench` (infra/scripts/bench.py) lúc 2026-12-16T19:31:00+07:00. File này render từ file `.json` cùng tên.

## Kết luận

- **VRAM đỉnh: 3114 MiB / ngưỡng 3891 MiB → ĐẠT** (lúc rảnh 3104 MiB, 2902 mẫu, mỗi ~100 ms).
- Số token prompt trong ±5% mục tiêu: có.
- Output không chứa thinking: đúng.
- Tốc độ sinh ổn định (lệch ≤ 15% median): có.

## Tốc độ llm-local

Mỗi mức: 1 lần khởi động + 5 lần đo, sinh 256 token, `temperature 0`, `cache_prompt false`, tắt thinking. Số đo lấy từ `timings` của llama-server.

| Prompt mục tiêu | Prompt thật | Đọc prompt tok/s, median [min–max] | Sinh token tok/s, median [min–max] | Lệch sinh | Số lần |
|---|---|---|---|---|---|
| ~512 | 513 (+0.2%) | 1501.51 [1486.98–1523.38] | 45.37 [45.0–45.45] | 1.0% | 5 |
| ~2048 | 2049 (+0.05%) | 1606.11 [1604.3–1619.86] | 44.03 [43.97–44.11] | 0.3% | 5 |
| ~7000 | 7001 (+0.01%) | 1585.65 [1581.08–1586.69] | 42.23 [42.05–42.39] | 0.8% | 5 |

## Embedder (CPU)

Lô 32 đoạn, mỗi đoạn ~450 token, `EMBED_THREADS=4`, 3 lần: **0.45 đoạn/giây** [0.44–0.45].

## Môi trường

| Mục | Giá trị |
|---|---|
| Commit | `7acc0af0ed1771ca1f4e78632ac51c9f7d501126` |
| Model | `Qwen3.5-4B-Q4_K_M.gguf` (unsloth/Qwen3.5-4B-GGUF@e87f176479d0) |
| SHA256 model | `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` |
| Image llama.cpp | `ghcr.io/ggml-org/llama.cpp:server-cuda-b13360@sha256:758a96907834290d4768c2c283c425d6b36d0c919bce526929bb458e3bfe2293` |
| RepoDigests | `ghcr.io/ggml-org/llama.cpp@sha256:758a96907834290d4768c2c283c425d6b36d0c919bce526929bb458e3bfe2293` |
| Build llama-server | b13360-ef7927ca1 |
| Cờ server | `-m /models/Qwen3.5-4B-Q4_K_M.gguf --host 0.0.0.0 --port 8000 --ctx-size 8192 --parallel 1 --n-gpu-layers 999 --flash-attn on --jinja --chat-template-kwargs {"enable_thinking":false}` |
| GPU | NVIDIA GeForce RTX 3050 Laptop GPU, 4096 MiB, driver 580.95.05 |
