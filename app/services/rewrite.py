"""
Turns a follow-up such as "Giải thích thêm ý thứ hai" into a question that can be searched on
its own. Searching for the follow-up itself finds nothing useful.
"""

import asyncio
import logging

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.models.schemas import ChatMessage
from app.prompts import REWRITE

logger = logging.getLogger("app.rewrite")

_TIMEOUT_SECONDS = 8
_MAX_CHARS = 500
_SPEAKERS = {"user": "Người học", "assistant": "Thiện Thư"}


async def standalone_question(question: str, history: list[ChatMessage], llm: BaseChatModel) -> str:
    """`history` is oldest first and not empty. Never fails: without the model it searches for both questions."""
    talk = "\n\n".join(f"{_SPEAKERS[m.role]}: {m.content}" for m in history[-4:])
    prompt = f"<hoi_thoai>\n{talk}\n</hoi_thoai>\n\nCâu hỏi cuối: {question}"
    try:
        async with asyncio.timeout(_TIMEOUT_SECONDS):
            result = await llm.ainvoke([SystemMessage(content=REWRITE), HumanMessage(content=prompt)])
        rewritten = " ".join(str(result.text).split()).strip('"“” ')
        if 0 < len(rewritten) <= _MAX_CHARS:
            return rewritten
        logger.warning("The rewritten question had %d characters; searching for both questions", len(rewritten))
    except Exception as exc:
        logger.warning("Couldn't rewrite the follow-up (%s); searching for both questions", type(exc).__name__)

    previous = next((m.content for m in reversed(history) if m.role == "user"), "")
    return f"{previous[:_MAX_CHARS]}\n{question}".strip()
