"""
Qdrant retriever service — finds the passages that answer a question, with optional
domain / URL filtering.
"""

import asyncio
import re
import time
from dataclasses import dataclass, replace

from langchain_core.embeddings import Embeddings
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

from app.config import Settings
from app.models.schemas import Source

# chanhdao.vn serves one lesson at up to six addresses (a tab each for video, audio, slides and
# quiz, and the library), and the crawler stores them all. Without this, the 8 best matches held
# 2.8 different passages on average. So ask for more, and keep only the different ones.
_CANDIDATES_PER_PASSAGE = 8
# Two passages are copies when they share at least this much of the shorter one.
_COPY_OVERLAP = 0.5
_PHRASE_WORDS = 8

_DOMAINS_TTL_SECONDS = 3600
_domains_cache: dict[str, tuple[float, list[str]]] = {}
_domains_lock = asyncio.Lock()


@dataclass(frozen=True)
class Passage:
    title: str
    url: str
    text: str
    chunk_index: int
    total_chunks: int
    score: float


def build_qdrant_client(settings: Settings) -> AsyncQdrantClient:
    return AsyncQdrantClient(
        host=settings.QDRANT_HOST,
        port=settings.QDRANT_PORT,
        https=settings.QDRANT_HTTPS,
        api_key=settings.QDRANT_API_KEY or None,
        timeout=15,
    )


async def retrieve(
    question: str,
    *,
    embeddings: Embeddings,
    qdrant: AsyncQdrantClient,
    settings: Settings,
    domains: list[str] | None = None,
    url: str | None = None,
) -> list[Passage]:
    """
    The RAG_TOP_K best different passages for a question, best first.

    `domains` matches any of them. `url` matches one exact page.
    """
    must = []
    if domains:
        match = MatchValue(value=domains[0]) if len(domains) == 1 else MatchAny(any=domains)
        must.append(FieldCondition(key="domain", match=match))
    if url:
        must.append(FieldCondition(key="url", match=MatchValue(value=url)))

    response = await qdrant.query_points(
        collection_name=settings.QDRANT_COLLECTION,
        query=await embeddings.aembed_query(question),
        query_filter=Filter(must=must) if must else None,
        limit=settings.RAG_TOP_K * _CANDIDATES_PER_PASSAGE,
        score_threshold=settings.RAG_SCORE_THRESHOLD,
        with_payload=["title", "url", "text", "chunk_index", "total_chunks"],
    )
    candidates = [
        Passage(
            title=point.payload.get("title", ""),
            url=point.payload.get("url", ""),
            text=point.payload.get("text", ""),
            chunk_index=point.payload.get("chunk_index", 0),
            total_chunks=point.payload.get("total_chunks", 1),
            score=round(point.score, 4),
        )
        for point in response.points
    ]
    return _without_copies(candidates, settings.RAG_TOP_K)


def _phrases(text: str) -> set[str]:
    """Every run of 8 words, without the title and description the crawler puts first."""
    body = re.sub(r"\ATitle:.*?\n\n", "", text, count=1, flags=re.DOTALL)
    words = re.findall(r"\w+", body.lower())
    return {" ".join(words[i : i + _PHRASE_WORDS]) for i in range(max(1, len(words) - _PHRASE_WORDS + 1))}


def _without_copies(candidates: list[Passage], limit: int) -> list[Passage]:
    kept: list[Passage] = []
    phrases: list[set[str]] = []
    for candidate in candidates:
        own = _phrases(candidate.text)
        copy_of = next(
            (i for i, seen in enumerate(phrases) if len(own & seen) >= _COPY_OVERLAP * min(len(own), len(seen))),
            None,
        )
        if copy_of is None:
            if len(kept) < limit:
                kept.append(candidate)
                phrases.append(own)
        elif "?" in kept[copy_of].url and "?" not in candidate.url:
            # Cite the lesson itself rather than one of its tabs.
            kept[copy_of] = replace(candidate, score=kept[copy_of].score)
            phrases[copy_of] = own
    return kept


def format_context(passages: list[Passage]) -> str:
    return "\n\n---\n\n".join(f"[{p.title} — {p.url}]\n{p.text}" for p in passages)


def to_sources(passages: list[Passage]) -> list[Source]:
    """One source per page: its best passage."""
    best: dict[str, Passage] = {}
    for passage in passages:
        best.setdefault(passage.url, passage)
    return [
        Source(title=p.title, url=p.url, chunk_index=p.chunk_index, total_chunks=p.total_chunks, score=p.score)
        for p in best.values()
    ]


async def list_domains(qdrant: AsyncQdrantClient, settings: Settings) -> list[str]:
    """
    Unique domains in the collection, read at most once an hour.

    The facet API needs a keyword index on `domain`, which the crawler creates. Without it, this
    falls back to reading every point.
    """
    async with _domains_lock:
        cached = _domains_cache.get(settings.QDRANT_COLLECTION)
        if cached and time.monotonic() - cached[0] < _DOMAINS_TTL_SECONDS:
            return cached[1]
        try:
            response = await qdrant.facet(
                collection_name=settings.QDRANT_COLLECTION, key="domain", limit=1000, exact=True
            )
            domains = sorted(str(hit.value) for hit in response.hits if hit.value)
        except Exception:
            domains = await _scroll_domains(qdrant, settings)
        _domains_cache[settings.QDRANT_COLLECTION] = (time.monotonic(), domains)
        return domains


async def _scroll_domains(qdrant: AsyncQdrantClient, settings: Settings) -> list[str]:
    domains: set[str] = set()
    offset = None
    while True:
        points, offset = await qdrant.scroll(
            collection_name=settings.QDRANT_COLLECTION,
            limit=1000,
            offset=offset,
            with_payload=["domain"],
            with_vectors=False,
        )
        domains.update(p.payload["domain"] for p in points if p.payload.get("domain"))
        if offset is None:
            return sorted(domains)
