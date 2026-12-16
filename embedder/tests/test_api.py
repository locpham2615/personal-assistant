"""Test API của embedder với FakeEncoder (V-T1 – V-T6). Không GPU, không mạng."""

import math
import threading
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_QUERY_INSTRUCTION, Settings
from app.encoder import EMBED_DIM, FakeEncoder, format_query
from app.main import create_app


@pytest.fixture
def encoder() -> FakeEncoder:
    return FakeEncoder()


@pytest.fixture
def client(encoder: FakeEncoder) -> Iterator[TestClient]:
    app = create_app(Settings(embed_max_batch=64), loader=lambda: encoder)
    with TestClient(app) as c:
        wait_until_ready(c)
        yield c


def wait_until_ready(c: TestClient, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if c.get("/health").status_code == 200:
            return
        time.sleep(0.01)
    raise AssertionError("encoder không sẵn sàng")


def test_health_503_until_loaded_then_200(encoder: FakeEncoder) -> None:
    """V-T1, V-T2."""
    release = threading.Event()

    def slow_loader() -> FakeEncoder:
        release.wait(timeout=5)
        return encoder

    app = create_app(Settings(), loader=slow_loader)
    with TestClient(app) as c:
        resp = c.get("/health")
        assert resp.status_code == 503
        assert resp.json()["status"] == "loading"
        assert c.post("/embed", json={"texts": ["a"], "kind": "document"}).status_code == 503

        release.set()
        wait_until_ready(c)
        assert c.get("/health").json() == {"status": "ok", "model": "fake-encoder"}


def test_health_reports_load_error() -> None:
    def broken_loader() -> FakeEncoder:
        raise RuntimeError("không tải được model")

    app = create_app(Settings(), loader=broken_loader)
    with TestClient(app) as c:
        deadline = time.monotonic() + 5
        while c.get("/health").json()["status"] == "loading" and time.monotonic() < deadline:
            time.sleep(0.01)
        resp = c.get("/health")
        assert resp.status_code == 503
        assert resp.json()["status"] == "error"
        assert "không tải được model" in resp.json()["error"]


def test_embed_documents(client: TestClient) -> None:
    """V-T3."""
    resp = client.post("/embed", json={"texts": ["một", "hai", "ba"], "kind": "document"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["model"] == "fake-encoder"
    assert body["dim"] == EMBED_DIM
    assert len(body["vectors"]) == 3
    for v in body["vectors"]:
        assert len(v) == EMBED_DIM
        assert math.isclose(math.sqrt(sum(x * x for x in v)), 1.0, abs_tol=1e-3)


def test_query_gets_instruction(client: TestClient, encoder: FakeEncoder) -> None:
    """V-T4: encoder nhận câu đã thêm instruction đúng định dạng model card."""
    resp = client.post("/embed", json={"texts": ["Pod là gì?"], "kind": "query"})
    assert resp.status_code == 200
    expected = f"Instruct: {DEFAULT_QUERY_INSTRUCTION}\nQuery:Pod là gì?"
    assert encoder.calls == [[expected]]
    assert format_query("Pod là gì?", DEFAULT_QUERY_INSTRUCTION) == expected


def test_document_has_no_instruction(client: TestClient, encoder: FakeEncoder) -> None:
    """V-T5."""
    resp = client.post("/embed", json={"texts": ["Pod là đơn vị nhỏ nhất."], "kind": "document"})
    assert resp.status_code == 200
    assert encoder.calls == [["Pod là đơn vị nhỏ nhất."]]


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"texts": [], "kind": "query"}, id="empty"),
        pytest.param({"texts": ["x"] * 65, "kind": "document"}, id="over-max-batch"),
        pytest.param({"texts": ["x"], "kind": "foo"}, id="unknown-kind"),
        pytest.param({"kind": "query"}, id="missing-texts"),
    ],
)
def test_invalid_input_422(client: TestClient, encoder: FakeEncoder, payload: dict) -> None:
    """V-T6."""
    assert client.post("/embed", json=payload).status_code == 422
    assert encoder.calls == []


def test_max_batch_boundary_ok(client: TestClient) -> None:
    resp = client.post("/embed", json={"texts": ["x"] * 64, "kind": "document"})
    assert resp.status_code == 200
    assert len(resp.json()["vectors"]) == 64
