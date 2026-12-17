"""
Shared singletons: Qdrant client, embeddings, models and the answer limiter.
"""

from functools import lru_cache

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from qdrant_client import AsyncQdrantClient

from app.config import get_settings
from app.limits import AnswerLimiter
from app.services.embeddings import build_embeddings
from app.services.llm import build_llm, build_rewrite_llm
from app.services.retriever import build_qdrant_client


@lru_cache
def get_qdrant() -> AsyncQdrantClient:
    return build_qdrant_client(get_settings())


@lru_cache
def get_embeddings() -> Embeddings:
    return build_embeddings(get_settings())


@lru_cache
def get_llm() -> BaseChatModel:
    return build_llm(get_settings())


@lru_cache
def get_rewrite_llm() -> BaseChatModel:
    return build_rewrite_llm(get_settings())


@lru_cache
def get_limiter() -> AnswerLimiter:
    settings = get_settings()
    return AnswerLimiter(
        settings.RATE_LIMIT_PER_MINUTE, settings.RATE_LIMIT_PER_DAY, settings.RATE_LIMIT_TOTAL_PER_DAY
    )
