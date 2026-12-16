# Lệnh thường dùng. Chạy `make` để xem danh sách.
SHELL := /bin/bash
.DEFAULT_GOAL := help

# Không `include .env` ở đây: biến trong makefile sẽ đè biến môi trường
# (VRAM_LIMIT_MIB=100 make smoke sẽ mất tác dụng). compose tự đọc .env;
# các script tự đọc .env và chỉ lấy biến chưa được đặt trong môi trường.

COMPOSE        := docker compose
RUFF_VERSION   := 0.17.7
PYTEST_VERSION := 9.2.0

.PHONY: help up down migrate seed test lint eval smoke bench check-context

help: ## Liệt kê các target
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

check-context:
	@ctx="$$(docker context show)"; \
	if [[ "$$ctx" == "desktop-linux" ]]; then \
		echo "✗ Docker context đang là '$$ctx' (Docker Desktop chạy trong VM, container không thấy GPU)."; \
		echo "  Chuyển sang Docker Engine gốc: docker context use default  (xem .claude/rules/infra.md)"; \
		exit 1; \
	fi
	@[[ -f .env ]] || { echo "✗ Chưa có .env. Chạy: cp .env.example .env"; exit 1; }

up: check-context ## Tải model (nếu thiếu) rồi bật toàn bộ service, chờ healthy
	./infra/scripts/download-models.sh
	$(COMPOSE) up -d --build --wait

down: ## Tắt toàn bộ service, giữ volume
	$(COMPOSE) down

migrate: ## (chưa có) Cập nhật cấu trúc database
	@echo "make migrate: chưa có, xem Phase 1–3."

seed: ## (chưa có) Nạp settings và glossary mặc định
	@echo "make seed: chưa có, xem Phase 1–3."

lint: ## Ruff check + format --check cho embedder/ và infra/
	uvx ruff@$(RUFF_VERSION) check embedder infra
	uvx ruff@$(RUFF_VERSION) format --check embedder infra

test: lint ## Lint và pytest; không cần GPU, không gọi mạng
	cd embedder && uv sync --locked && uv run pytest
	uv run --no-project --python 3.12 --with pytest==$(PYTEST_VERSION) pytest infra/tests

eval: ## (chưa có) Đo chất lượng bằng LLM thật
	@echo "make eval: chưa có, xem Phase 1."

smoke: ## Kiểm tra nhanh service, GPU, JSON schema, embedder, VRAM
	uv run --script infra/scripts/smoke.py

# Chặn máy suspend trong lúc bench: sau suspend, CUDA context của llm-local hỏng và bench treo.
INHIBIT := $(shell command -v systemd-inhibit >/dev/null 2>&1 && echo 'systemd-inhibit --what=idle:sleep:handle-lid-switch --who=make-bench --why=dang-do-baseline')

bench: ## Đo baseline VRAM và token/giây, ghi báo cáo vào backend/evals/reports/
	$(INHIBIT) uv run --script infra/scripts/bench.py
