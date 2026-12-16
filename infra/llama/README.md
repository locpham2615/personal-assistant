# llm-local: cấu hình llama.cpp

Cờ khởi động nằm ở **một chỗ duy nhất**: `command` của service `llm-local` trong [`compose.yaml`](../../compose.yaml). File này chỉ giải thích. `make bench` đọc lại cờ từ `docker compose config` để ghi vào báo cáo.

## Model và image (ghim ngày 16/12/2026)

| Thành phần | Giá trị | Lý do chọn |
|---|---|---|
| Model | `unsloth/Qwen3.5-4B-GGUF`, file `Qwen3.5-4B-Q4_K_M.gguf` (2,74 GB), revision `e87f1764…` | Bản Q4_K_M nhỏ nhất trong các repo phổ biến (bartowski: 3,01 GB), dư VRAM hơn cho KV cache. Chỉ tải phần text, không tải `mmproj`. |
| SHA256 | `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` | Kiểm trong [`download-models.sh`](../scripts/download-models.sh) |
| Image | `ghcr.io/ggml-org/llama.cpp:server-cuda-b13360@sha256:758a9690…` | Build phát hành ngày 16/12/2026, mới hơn nhiều so với ngày Qwen3.5 ra mắt (02/2026). Đây là bản CUDA 12, chạy với driver 580. |

Đổi model hoặc mức lượng tử phải có ADR trong `specs/decisions/`. Đổi build llama.cpp thì chạy lại `make smoke` và `make bench` rồi so với baseline.

## Giải thích cờ

| Cờ | Giá trị | Ý nghĩa |
|---|---|---|
| `-m` | `/models/${LLM_MODEL_FILE}` | File GGUF, mount chỉ đọc từ `./models` |
| `--host` | `0.0.0.0` | Lắng nghe mọi interface *trong container*. Ra host chỉ qua `127.0.0.1:8000` (phần `ports` của compose). |
| `--port` | `8000` | API tương thích OpenAI tại `/v1`, cùng `/health`, `/tokenize`, `/props` |
| `--ctx-size` | `8192` | **Cố định.** Context 8K là giả định của toàn bộ thiết kế (chia nhỏ nguồn, map-reduce). |
| `--parallel` | `1` | **Cố định.** Một request mỗi lúc. Cả context 8K dành cho request đó. Việc điều phối nằm ở khóa Redis (Phase 1). |
| `--n-gpu-layers` | `999` | Đưa mọi layer lên GPU. Số lớn hơn số layer thật nghĩa là "tất cả". |
| `--flash-attn` | `on` | Bật flash attention: giảm VRAM cho attention và nhanh hơn. Card Ampere (RTX 30xx) hỗ trợ. |
| `--jinja` | | Dùng chat template Jinja nhúng trong GGUF. Cần để có `chat_template_kwargs` (tắt thinking) và tool call. |
| `--chat-template-kwargs` | `{"enable_thinking":false}` | Tắt thinking làm mặc định (quyết định ngày 16/12/2026). Model 4B với context 8K: thinking tốn token và dễ làm hỏng output có cấu trúc. Request nào cần thinking thì gửi `"chat_template_kwargs": {"enable_thinking": true}`. |

## Các núm khi hết VRAM (chưa bật)

Theo thứ tự trong [`.claude/rules/infra.md`](../../.claude/rules/infra.md):

| Cờ | Tác dụng |
|---|---|
| `--cache-type-k q8_0 --cache-type-v q8_0` | KV cache 8 bit: giảm khoảng một nửa VRAM của KV cache, chất lượng gần như không đổi. Cần flash attention. |
| `--ubatch-size 256` (mặc định 512) | Giảm bộ đệm tính toán lúc đọc prompt, đổi lại đọc prompt chậm hơn |

## Tắt thinking

Qwen3.5 mặc định bật thinking. Server đã tắt sẵn bằng `--chat-template-kwargs`, nhưng smoke, bench và lớp `app/llm/` (Phase 1) vẫn gửi `"chat_template_kwargs": {"enable_thinking": false}` ở từng request để không phụ thuộc cấu hình server. Bench kiểm output không chứa `<think>` hay `reasoning_content`.
