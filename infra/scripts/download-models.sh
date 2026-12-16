#!/usr/bin/env bash
# Tải model GGUF cho llm-local (R3). Idempotent: file đã có và đúng SHA256 thì bỏ qua.
#
# Giá trị ghim nằm ngay dưới đây. Có thể ghi đè bằng .env hoặc biến môi trường (môi trường thắng),
# nhưng đổi model/lượng tử phải có ADR trong specs/decisions/.
#
#   MODELS_DIR=/tmp/ban-sao infra/scripts/download-models.sh   # chạy trên thư mục khác (V-G9)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Đọc .env, chỉ lấy biến chưa có trong môi trường.
if [[ -f "$ROOT_DIR/.env" ]]; then
    while IFS='=' read -r key value; do
        [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        [[ -n "${!key+x}" ]] || export "$key=$value"
    done <"$ROOT_DIR/.env"
fi

LLM_MODEL_REPO="${LLM_MODEL_REPO:-unsloth/Qwen3.5-4B-GGUF}"
LLM_MODEL_REVISION="${LLM_MODEL_REVISION:-e87f176479d0855a907a41277aca2f8ee7a09523}"
LLM_MODEL_FILE="${LLM_MODEL_FILE:-Qwen3.5-4B-Q4_K_M.gguf}"
LLM_MODEL_SHA256="${LLM_MODEL_SHA256:-00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4}"

MODELS_DIR="${MODELS_DIR:-$ROOT_DIR/models}"

target="$MODELS_DIR/$LLM_MODEL_FILE"
partial="$target.part"
url="https://huggingface.co/$LLM_MODEL_REPO/resolve/$LLM_MODEL_REVISION/$LLM_MODEL_FILE"

sha_of() { sha256sum "$1" | cut -d' ' -f1; }

mkdir -p "$MODELS_DIR"

if [[ -f "$target" ]]; then
    echo "Kiểm SHA256 của $LLM_MODEL_FILE ..."
    if [[ "$(sha_of "$target")" == "$LLM_MODEL_SHA256" ]]; then
        echo "✓ $LLM_MODEL_FILE đã có, đúng hash, bỏ qua."
        exit 0
    fi
    echo "✗ $target sai SHA256 (mong đợi $LLM_MODEL_SHA256). Đã xóa file. Chạy lại để tải mới." >&2
    rm -f "$target"
    exit 1
fi

echo "Tải $LLM_MODEL_REPO@${LLM_MODEL_REVISION:0:12} / $LLM_MODEL_FILE -> $MODELS_DIR"
auth=()
if [[ -n "${HF_TOKEN:-}" ]]; then
    auth=(-H "Authorization: Bearer $HF_TOKEN")
fi
# -C - : tải tiếp từ file .part nếu lần trước dừng giữa chừng.
curl -fL --progress-bar --retry 5 --retry-delay 3 -C - "${auth[@]}" -o "$partial" "$url"

echo "Kiểm SHA256 ..."
actual="$(sha_of "$partial")"
if [[ "$actual" != "$LLM_MODEL_SHA256" ]]; then
    echo "✗ Sai SHA256: nhận $actual, mong đợi $LLM_MODEL_SHA256. Đã xóa file tải về." >&2
    rm -f "$partial"
    exit 1
fi
mv "$partial" "$target"
echo "✓ Đã tải $LLM_MODEL_FILE"
