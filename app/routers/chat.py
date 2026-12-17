"""
Chat router — /api/chat and /api/domains endpoints.
"""

import asyncio
import logging
import time

from fastapi import APIRouter, HTTPException, Request
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.config import Settings, get_settings, normalize_domain
from app.dependencies import get_embeddings, get_limiter, get_llm, get_qdrant, get_rewrite_llm
from app.limits import visitor_address
from app.logs import error_detail
from app.models.schemas import ChatMessage, ChatRequest, ChatResponse, DomainListResponse
from app.prompts import NOT_FOUND, question_with_context, system_prompt
from app.safety import Assessment, Level, assess
from app.services.markdown import clean_answer
from app.services.retriever import Passage, format_context, list_domains, retrieve, to_sources
from app.services.rewrite import standalone_question

logger = logging.getLogger("app.chat")
router = APIRouter(prefix="/api", tags=["chat"])

# How much of the conversation the model sees. The newest messages win.
MAX_HISTORY_MESSAGES = 10
MAX_HISTORY_CHARS = 12_000
SEARCH_TIMEOUT_SECONDS = 20

UNAVAILABLE = "Mình đang gặp trục trặc nên chưa trả lời được. Bạn thử lại sau ít phút nhé."
TOO_MANY = "Bạn đã hỏi khá nhiều trong thời gian ngắn. Bạn nghỉ một chút rồi hỏi tiếp nhé."


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, request: Request) -> ChatResponse:
    started = time.perf_counter()
    facts: dict[str, object] = {"outcome": "error"}
    try:
        return await _chat(req, request, facts)
    finally:
        facts["ms"] = _ms_since(started)
        logger.info("chat %s", " ".join(f"{key}={value}" for key, value in facts.items()))


async def _chat(req: ChatRequest, request: Request, facts: dict[str, object]) -> ChatResponse:
    settings = get_settings()
    earlier_questions = [m.content for m in req.history if m.role == "user"]

    # First, and not limited: the corpus must never be quoted to someone who wants to die.
    safety = assess(req.question, earlier_questions)
    facts["level"] = safety.level.value
    if safety.fixed_answer:
        facts["outcome"] = "fixed_reply"
        return ChatResponse(answer=safety.fixed_answer, sources=[])

    domains = _domains(req, settings)

    if wait := get_limiter().check(visitor_address(request, settings)):
        facts["outcome"] = "limited"
        if safety.fallback:
            return _fallback(safety)
        raise HTTPException(429, detail=error_detail(TOO_MANY), headers={"Retry-After": str(wait)})

    recent = _recent(req.history)
    if safety.level is Level.crisis_followup:
        messages = [
            SystemMessage(content=safety.instructions),
            *_as_messages(_from_a_question(recent[-6:])),
            HumanMessage(content=req.question),
        ]
        return await _answer(safety, messages, [], facts)

    query = req.question
    if recent:
        step = time.perf_counter()
        query = await standalone_question(req.question, recent, get_rewrite_llm())
        facts["rewrite_ms"] = _ms_since(step)
        # "Vậy mình có nên ngừng không?" is about stopping treatment only once it is written out.
        safety = assess(req.question, earlier_questions, rewritten=query)
        facts["level"] = safety.level.value
        if safety.fixed_answer:
            facts["outcome"] = "fixed_reply"
            return ChatResponse(answer=safety.fixed_answer, sources=[])

    step = time.perf_counter()
    try:
        async with asyncio.timeout(SEARCH_TIMEOUT_SECONDS):
            passages = await retrieve(
                query,
                embeddings=get_embeddings(),
                qdrant=get_qdrant(),
                settings=settings,
                domains=domains,
                url=req.url,
            )
    except Exception as exc:
        logger.exception("Search failed")
        facts["outcome"] = "search_failed"
        if safety.fallback:
            return _fallback(safety)
        raise HTTPException(502, detail=error_detail(UNAVAILABLE)) from exc
    facts.update(
        search_ms=_ms_since(step), passages=len(passages), top_score=passages[0].score if passages else 0
    )
    if not passages:
        logger.warning("No passages found (domains=%s, url filter=%s)", domains or "any", bool(req.url))
        if safety.fallback:
            facts["outcome"] = "fallback"
            return _fallback(safety)
        if req.url:
            facts["outcome"] = "not_found"
            return ChatResponse(answer=NOT_FOUND, sources=[])

    # Without passages the model still greets, or says it found nothing and asks back.
    context = format_context(passages) or "(Không tìm thấy trích đoạn nào phù hợp.)"
    messages = [
        SystemMessage(content=system_prompt(req.personality, safety.instructions)),
        *_as_messages(recent),
        HumanMessage(content=question_with_context(req.question, context)),
    ]
    return await _answer(safety, messages, passages, facts)


async def _answer(
    safety: Assessment, messages: list[BaseMessage], passages: list[Passage], facts: dict[str, object]
) -> ChatResponse:
    """Ask the model, then check and clean its answer and add any help footer."""
    step = time.perf_counter()
    try:
        async with asyncio.timeout(get_settings().LLM_TIMEOUT_SECONDS):
            result = await get_llm().ainvoke(messages)
        text = str(result.text).strip()
        finish_reason = (result.response_metadata or {}).get("finish_reason", "")
        if not text:
            raise RuntimeError(f"the model returned no text (finish_reason={finish_reason})")
    except Exception as exc:
        logger.exception("The model call failed")
        facts["outcome"] = "model_failed"
        if safety.fallback:
            # Never answer someone in distress with an error message.
            return _fallback(safety)
        raise HTTPException(502, detail=error_detail(UNAVAILABLE)) from exc

    usage = result.usage_metadata or {}
    facts.update(
        model_ms=_ms_since(step), tokens_in=usage.get("input_tokens", 0), tokens_out=usage.get("output_tokens", 0)
    )
    if finish_reason == "MAX_TOKENS":
        logger.warning("The answer was cut off at LLM_MAX_OUTPUT_TOKENS")

    # The model may also repeat a link it was given earlier in the conversation.
    earlier = " ".join(str(m.content) for m in messages if isinstance(m, AIMessage))
    text = clean_answer(text, [*(p.url for p in passages), *_urls(earlier)])
    answer, replaced = safety.finish(text)
    if replaced:
        logger.warning("Replaced an unsafe answer with the written fallback (level=%s)", safety.level.value)
    facts["outcome"] = "replaced" if replaced else "answered"
    return ChatResponse(answer=answer, sources=[] if replaced else to_sources(passages))


def _fallback(safety: Assessment) -> ChatResponse:
    return ChatResponse(answer=safety.finish(safety.fallback)[0], sources=[])


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _urls(text: str) -> list[str]:
    return [word.strip("()[]<>.,;*") for word in text.replace("](", " ").split() if word.startswith("http")]


def _domains(req: ChatRequest, settings: Settings) -> list[str] | None:
    """The domains to search: the ones asked for, or every allowed one. None means all of them."""
    asked = list(dict.fromkeys(normalize_domain(d) for d in [*(req.domains or []), req.domain or ""] if d.strip()))
    allowed = settings.allowed_domains
    if allowed and (unknown := [d for d in asked if d not in allowed]):
        logger.warning("Refused a request for %d domain(s) outside ALLOWED_DOMAINS", len(unknown))
        raise HTTPException(400, detail=error_detail(f"Domain không được hỗ trợ: {', '.join(unknown)}."))
    return asked or allowed or None


def _recent(history: list[ChatMessage]) -> list[ChatMessage]:
    """The newest messages that fit the limits, oldest first, starting with a question."""
    kept: list[ChatMessage] = []
    room = MAX_HISTORY_CHARS
    for message in reversed(history[-MAX_HISTORY_MESSAGES:]):
        if room <= 0:
            break
        if text := message.content.strip()[:room]:
            kept.append(ChatMessage(role=message.role, content=text))
            room -= len(text)
    kept.reverse()
    return _from_a_question(kept)


def _from_a_question(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Gemini wants a conversation to start with the user's turn."""
    first = next((i for i, m in enumerate(messages) if m.role == "user"), len(messages))
    return messages[first:]


def _as_messages(messages: list[ChatMessage]) -> list[BaseMessage]:
    return [HumanMessage(content=m.content) if m.role == "user" else AIMessage(content=m.content) for m in messages]


@router.get("/domains", response_model=DomainListResponse)
async def domains():
    """The domains this bot can search."""
    settings = get_settings()
    try:
        found = await list_domains(get_qdrant(), settings)
    except Exception as exc:
        logger.exception("Listing domains failed")
        raise HTTPException(502, detail=error_detail(UNAVAILABLE)) from exc
    allowed = settings.allowed_domains
    return DomainListResponse(domains=[d for d in found if not allowed or d in allowed])
