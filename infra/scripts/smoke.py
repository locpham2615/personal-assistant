# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["httpx>=0.29", "pydantic>=2.14"]
# ///
"""make smoke (R7): kiểm tra nhanh toàn bộ service. Mỗi mục in ✓ hoặc ✗; có ✗ thì exit 1.

Chạy trên host: uv run --script infra/scripts/smoke.py
"""

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from envfile import load_dotenv
from pydantic import BaseModel
from vram_probe import VramProbe

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
LLM_URL = os.environ.get("LLM_HOST_URL", "http://127.0.0.1:8000").rstrip("/")
EMBEDDER_URL = os.environ.get("EMBEDDER_HOST_URL", "http://127.0.0.1:8001").rstrip("/")
VRAM_LIMIT_MIB = int(os.environ.get("VRAM_LIMIT_MIB", "3891"))
TIME_LIMIT_S = 60
EMBED_DIM = 1024

REAL_SERVICES = ["postgres", "redis", "llm-local", "embedder"]
PLACEHOLDERS = ["api", "worker", "beat", "web"]

# Timeout ngắn để smoke không bị treo khi một service đã tắt (V-N3).
TIMEOUT = httpx.Timeout(30.0, connect=3.0)
NO_THINKING = {"chat_template_kwargs": {"enable_thinking": False}}


class CheckFailed(Exception):
    pass


def compose(*args: str, timeout: float = 20) -> str:
    proc = subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        lines = (proc.stderr or proc.stdout).strip().splitlines()
        raise CheckFailed(lines[-1] if lines else f"docker compose {args[0]} lỗi")
    return proc.stdout.strip()


def compose_states() -> dict[str, dict]:
    out = compose("ps", "--all", "--format", "json")
    if not out:
        return {}
    # Tùy phiên bản compose: một mảng JSON hoặc mỗi dòng một object.
    rows = (
        json.loads(out) if out.startswith("[") else [json.loads(line) for line in out.splitlines()]
    )
    return {row["Service"]: row for row in rows}


def check_service(name: str, states: dict[str, dict], want_healthy: bool) -> str:
    row = states.get(name)
    if row is None:
        raise CheckFailed("không có container")
    state, health = row.get("State", ""), row.get("Health", "")
    if state != "running":
        raise CheckFailed(f"state={state}")
    if want_healthy and health != "healthy":
        raise CheckFailed(f"health={health or 'không có healthcheck'}")
    return f"{state}{', ' + health if health else ''}"


def check_pgvector() -> str:
    user, db = os.environ.get("POSTGRES_USER", ""), os.environ.get("POSTGRES_DB", "")
    sql = "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    version = compose("exec", "-T", "postgres", "psql", "-U", user, "-d", db, "-tAc", sql)
    if not version:
        raise CheckFailed("chưa có extension vector")
    return f"vector {version}"


def check_redis() -> str:
    reply = compose("exec", "-T", "redis", "redis-cli", "ping")
    if reply != "PONG":
        raise CheckFailed(f"trả lời {reply!r}")
    return "PONG"


def check_gpu_in_container() -> str:
    out = compose("exec", "-T", "llm-local", "nvidia-smi", "-L")
    if "GPU" not in out:
        raise CheckFailed(out or "không thấy GPU")
    return out.splitlines()[0]


def chat(client: httpx.Client, **payload: object) -> dict:
    resp = client.post(f"{LLM_URL}/v1/chat/completions", json={**NO_THINKING, **payload})
    resp.raise_for_status()
    return resp.json()


def check_llm_chat(client: httpx.Client) -> str:
    data = chat(
        client,
        messages=[{"role": "user", "content": "Trả lời đúng một từ: thủ đô của Việt Nam là gì?"}],
        max_tokens=16,
        temperature=0,
    )
    content = (data["choices"][0]["message"].get("content") or "").strip()
    if not content:
        raise CheckFailed("nội dung rỗng")
    tps = data.get("timings", {}).get("predicted_per_second")
    return f"{content[:40]!r}" + (f", {tps:.1f} tok/s" if tps else "")


class CityFact(BaseModel):
    city: str
    country: str
    is_capital: bool


def check_llm_json_schema(client: httpx.Client) -> str:
    data = chat(
        client,
        messages=[{"role": "user", "content": "Cho thông tin về thành phố Hà Nội dưới dạng JSON."}],
        max_tokens=96,
        temperature=0,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "city_fact",
                "strict": True,
                "schema": CityFact.model_json_schema(),
            },
        },
    )
    content = data["choices"][0]["message"].get("content") or ""
    fact = CityFact.model_validate_json(content)
    return fact.model_dump_json()


def check_embed(client: httpx.Client, kind: str) -> str:
    resp = client.post(f"{EMBEDDER_URL}/embed", json={"texts": ["Pod là gì?"], "kind": kind})
    resp.raise_for_status()
    body = resp.json()
    dims = {len(v) for v in body["vectors"]}
    if body["dim"] != EMBED_DIM or dims != {EMBED_DIM}:
        raise CheckFailed(f"dim={body['dim']}, độ dài vector={dims}")
    return f"dim {body['dim']}"


def main() -> int:
    started = time.monotonic()
    failures = 0

    def run(label: str, fn: Callable[[], str]) -> None:
        nonlocal failures
        try:
            print(f"✓ {label}: {fn()}")
        except CheckFailed as exc:
            failures += 1
            print(f"✗ {label}: {exc}")
        except Exception as exc:  # mọi lỗi đều thành một dòng ✗, không dừng smoke
            failures += 1
            print(f"✗ {label}: {type(exc).__name__}: {exc}")

    probe = VramProbe().start()
    try:
        states: dict[str, dict] = {}
        try:
            states = compose_states()
        except Exception as exc:  # từng service bên dưới sẽ báo ✗ "không có container"
            print(f"  (docker compose ps lỗi: {exc})")
        for name in REAL_SERVICES:
            run(f"{name} healthy", lambda n=name: check_service(n, states, want_healthy=True))
        for name in PLACEHOLDERS:
            run(f"{name} running", lambda n=name: check_service(n, states, want_healthy=False))

        run("postgres có pgvector", check_pgvector)
        run("redis PING", check_redis)
        run("llm-local thấy GPU", check_gpu_in_container)
        with httpx.Client(timeout=TIMEOUT) as client:
            run("llm-local chat", lambda: check_llm_chat(client))
            run("llm-local JSON schema + Pydantic", lambda: check_llm_json_schema(client))
            run("embedder query", lambda: check_embed(client, "query"))
            run("embedder document", lambda: check_embed(client, "document"))
    finally:
        probe.stop()

    def vram() -> str:
        if probe.error or probe.peak_mib is None:
            raise CheckFailed(f"không đọc được nvidia-smi: {probe.error}")
        detail = f"đỉnh {probe.peak_mib} MiB / ngưỡng {VRAM_LIMIT_MIB} MiB ({probe.samples} mẫu)"
        if probe.peak_mib > VRAM_LIMIT_MIB:
            raise CheckFailed(detail)
        return detail

    run("VRAM đỉnh", vram)

    elapsed = time.monotonic() - started

    def duration() -> str:
        detail = f"{elapsed:.1f} s / {TIME_LIMIT_S} s"
        if elapsed > TIME_LIMIT_S:
            raise CheckFailed(detail)
        return detail

    run("thời gian smoke", duration)

    print(f"\n{'XANH' if failures == 0 else f'ĐỎ: {failures} mục lỗi'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
