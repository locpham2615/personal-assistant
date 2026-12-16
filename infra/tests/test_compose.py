"""Test tĩnh cho compose.yaml (V-T9). Chỉ cần lệnh `docker compose`, không cần daemon hay GPU."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
ALL_SERVICES = {"postgres", "redis", "llm-local", "embedder", "api", "worker", "beat", "web"}
REAL_SERVICES = {"postgres", "redis", "llm-local", "embedder"}
PLACEHOLDERS = ALL_SERVICES - REAL_SERVICES


@pytest.fixture(scope="module")
def config() -> dict[str, Any]:
    out = subprocess.run(
        ["docker", "compose", "--env-file", ".env.example", "config", "--format", "json"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(out)


@pytest.fixture(scope="module")
def services(config: dict[str, Any]) -> dict[str, Any]:
    return config["services"]


def test_all_eight_services(services: dict[str, Any]) -> None:
    assert set(services) == ALL_SERVICES


def test_ports_bind_localhost_only(services: dict[str, Any]) -> None:
    for name, svc in services.items():
        for port in svc.get("ports", []):
            assert port.get("host_ip") == "127.0.0.1", f"{name}: {port}"


def test_published_ports(services: dict[str, Any]) -> None:
    published = {
        name: sorted(int(p["published"]) for p in svc.get("ports", []))
        for name, svc in services.items()
    }
    assert published["postgres"] == [5432]
    assert published["redis"] == [6379]
    assert published["llm-local"] == [8000]
    assert published["embedder"] == [8001]
    for name in PLACEHOLDERS:
        assert published[name] == []


def _tag(image: str) -> str | None:
    name = image.split("@", 1)[0]
    last = name.rsplit("/", 1)[-1]
    return last.split(":", 1)[1] if ":" in last else None


@pytest.mark.parametrize(
    ("image", "expected"),
    [
        ("redis:7.4.12-alpine3.22@sha256:abc", "7.4.12-alpine3.22"),
        ("ghcr.io/ggml-org/llama.cpp:server-cuda-b1", "server-cuda-b1"),
        ("localhost:5000/foo", None),
        ("busybox", None),
    ],
)
def test_tag_parser(image: str, expected: str | None) -> None:
    assert _tag(image) == expected


def test_images_pinned(services: dict[str, Any]) -> None:
    for name, svc in services.items():
        tag = _tag(svc["image"])
        assert tag, f"{name}: image thiếu tag: {svc['image']}"
        assert tag != "latest", f"{name}: không dùng latest"
        if "build" not in svc:
            assert "@sha256:" in svc["image"], f"{name}: image kéo về phải ghim digest"


def test_real_services_have_healthcheck(services: dict[str, Any]) -> None:
    for name in REAL_SERVICES:
        hc = services[name].get("healthcheck")
        assert hc and hc.get("test"), f"{name} thiếu healthcheck"


def test_slow_services_have_long_start_period(services: dict[str, Any]) -> None:
    def seconds(value: str) -> float:
        # compose chuẩn hóa thành dạng "2m0s", "5m0s"...
        total, num = 0.0, ""
        for ch in value:
            if ch.isdigit() or ch == ".":
                num += ch
            else:
                total += float(num) * {"h": 3600, "m": 60, "s": 1}[ch]
                num = ""
        return total

    assert seconds(services["llm-local"]["healthcheck"]["start_period"]) >= 120
    assert seconds(services["embedder"]["healthcheck"]["start_period"]) >= 300


def test_placeholders(services: dict[str, Any]) -> None:
    for name in PLACEHOLDERS:
        svc = services[name]
        assert svc["labels"].get("placeholder") == "true"
        assert svc["command"] == ["sleep", "infinity"]


def test_llm_gpu_and_fixed_flags(services: dict[str, Any]) -> None:
    llm = services["llm-local"]
    devices = llm["deploy"]["resources"]["reservations"]["devices"]
    assert devices[0]["driver"] == "nvidia"
    assert devices[0]["count"] == 1
    cmd = llm["command"]
    assert cmd[cmd.index("--ctx-size") + 1] == "8192"
    assert cmd[cmd.index("--parallel") + 1] == "1"


def test_bind_mounts_have_selinux_label(services: dict[str, Any]) -> None:
    for name, svc in services.items():
        for vol in svc.get("volumes", []):
            if vol["type"] == "bind":
                assert vol.get("bind", {}).get("selinux") in {"z", "Z"}, f"{name}: {vol}"
