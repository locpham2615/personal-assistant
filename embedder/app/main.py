"""Service embedding: GET /health, POST /embed (R5)."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import Settings
from app.encoder import Encoder, SentenceTransformerEncoder, format_query

log = logging.getLogger("embedder")

EncoderLoader = Callable[[], Encoder]


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1)
    kind: Literal["query", "document"]


class EmbedResponse(BaseModel):
    model: str
    dim: int
    vectors: list[list[float]]


def real_loader(settings: Settings) -> EncoderLoader:
    def load() -> Encoder:
        return SentenceTransformerEncoder(
            settings.embed_model,
            revision=settings.embed_model_revision,
            threads=settings.embed_threads,
            max_seq_length=settings.embed_max_seq_length,
        )

    return load


def create_app(settings: Settings | None = None, loader: EncoderLoader | None = None) -> FastAPI:
    settings = settings or Settings()
    load = loader or real_loader(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.encoder = None
        app.state.load_error = None

        async def load_in_background() -> None:
            try:
                app.state.encoder = await asyncio.to_thread(load)
                log.info("Đã nạp encoder %s", app.state.encoder.model_name)
            except Exception as exc:  # /health báo lỗi, container thành unhealthy
                log.exception("Nạp encoder thất bại")
                app.state.load_error = repr(exc)

        # Nạp ở nền để /health trả 503 (thay vì từ chối kết nối) trong lúc tải model.
        task = asyncio.create_task(load_in_background())
        yield
        task.cancel()

    app = FastAPI(title="embedder", lifespan=lifespan)

    def get_encoder(request: Request) -> Encoder:
        encoder: Encoder | None = request.app.state.encoder
        if encoder is None:
            raise HTTPException(status_code=503, detail="Encoder chưa nạp xong")
        return encoder

    @app.get("/health")
    def health(request: Request) -> JSONResponse:
        state = request.app.state
        if state.encoder is None:
            body = {"status": "error" if state.load_error else "loading", "error": state.load_error}
            return JSONResponse(body, status_code=503)
        return JSONResponse({"status": "ok", "model": state.encoder.model_name})

    @app.post("/embed")
    def embed(body: EmbedRequest, request: Request) -> EmbedResponse:
        if len(body.texts) > settings.embed_max_batch:
            raise HTTPException(
                status_code=422,
                detail=f"Tối đa {settings.embed_max_batch} câu mỗi request, nhận {len(body.texts)}",
            )
        encoder = get_encoder(request)
        texts = body.texts
        if body.kind == "query":
            texts = [format_query(t, settings.embed_query_instruction) for t in texts]
        vectors = encoder.encode(texts)
        return EmbedResponse(model=encoder.model_name, dim=encoder.dim, vectors=vectors)

    return app


def app_factory() -> FastAPI:
    """Điểm vào cho uvicorn: `uvicorn --factory app.main:app_factory`. Đọc cấu hình từ env."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    return create_app()
