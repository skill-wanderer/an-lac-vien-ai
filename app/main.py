"""
An Lạc Viên AI — Thiện Thư: RAG chatbot API cho giáo dục Phật giáo,
powered by FastAPI, LangChain, Qdrant, and Gemini.
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.dependencies import get_embeddings, get_llm, get_qdrant, get_rewrite_llm
from app.limits import BodySizeLimit
from app.logs import RequestIdMiddleware, configure_logging
from app.models.schemas import HealthResponse
from app.routers.chat import router as chat_router
from app.services.models import model_problem

configure_logging()
logger = logging.getLogger("app.main")
settings = get_settings()


async def _check_models() -> str | None:
    try:
        problem = await model_problem(get_settings())
    except Exception as exc:
        logger.exception("The model check failed")
        problem = f"the model check failed: {type(exc).__name__}"
    if problem:
        logger.error("Not ready: %s", problem)
    return problem


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm up singletons on startup so first request isn't slow
    qdrant = get_qdrant()
    get_embeddings()
    get_llm()
    get_rewrite_llm()
    app.state.model_check = asyncio.create_task(_check_models())
    yield
    app.state.model_check.cancel()
    await qdrant.close()


docs = {} if settings.ENABLE_API_DOCS else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(
    title="An Lạc Viên AI — Thiện Thư",
    description="Chatbot trợ giáo Phật giáo dành cho người Việt, truy xuất tri thức từ kho tư liệu kinh điển lưu trữ trong Qdrant.",
    lifespan=lifespan,
    **docs,
)

app.add_middleware(BodySizeLimit, max_bytes=2_000_000)
app.add_middleware(RequestIdMiddleware)
# Added last, so it is outermost and browsers can read error responses too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=["X-Request-ID", "Retry-After"],
)

app.include_router(chat_router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health():
    """The process answers. Always 200, so an outage elsewhere doesn't get the container restarted."""
    qdrant_ok = False
    try:
        async with asyncio.timeout(3):
            qdrant_ok = await get_qdrant().collection_exists(settings.QDRANT_COLLECTION)
    except Exception as exc:
        logger.warning("Qdrant health check failed: %s", type(exc).__name__)
    return HealthResponse(
        status="ok" if qdrant_ok else "degraded",
        provider=settings.LLM_PROVIDER,
        qdrant_connected=qdrant_ok,
    )


@app.get("/ready", include_in_schema=False)
async def ready(request: Request):
    """
    200 once the configured models are known to work, 503 otherwise, so a release with a wrong model
    name or key never receives visitors. It is decided at start-up and doesn't change afterwards.
    """
    check = getattr(request.app.state, "model_check", None)
    is_ready = check is not None and check.done() and not check.cancelled() and check.result() is None
    return JSONResponse({"ready": is_ready}, status_code=200 if is_ready else 503)
