"""The real app with Gemini and Qdrant faked."""

import asyncio
import os

from app.config import Settings

# Before the app reads its settings: tests must not depend on a local .env or on variables set
# for running the app.
Settings.model_config["env_file"] = None
for name in Settings.model_fields:
    os.environ.pop(name, None)
os.environ.update(
    GEMINI_API_KEY="test-key",
    ALLOWED_DOMAINS="chanhdao.vn",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.embeddings import Embeddings  # noqa: E402
from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402

import app.main as main  # noqa: E402
import app.routers.chat as chat  # noqa: E402
from app.limits import AnswerLimiter  # noqa: E402
from app.services.retriever import Passage  # noqa: E402

LESSON = Passage("Bài 1", "https://chanhdao.vn/bai-1", "Nội dung bài học.", 0, 1, 0.8)


class FakeLLM(BaseChatModel):
    reply: str = "Câu trả lời từ kho tư liệu."
    error: Exception | None = None
    delay: float = 0
    calls: list = []

    model_config = {"arbitrary_types_allowed": True}

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise AssertionError("the app must not block on the model")

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append(messages)
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply))])


class SlowEmbeddings(Embeddings):
    delay = 0.0

    def embed_documents(self, texts):
        raise AssertionError("the app must not block on embeddings")

    embed_query = embed_documents

    async def aembed_query(self, text):
        await asyncio.sleep(self.delay)
        return [1.0, 0.0, 0.0]


class Api:
    """What a test can set up and look at."""

    def __init__(self, monkeypatch):
        self.llm, self.rewriter = FakeLLM(calls=[]), FakeLLM(reply="Câu hỏi viết lại", calls=[])
        self.passages: list[Passage] = [LESSON]
        self.searches: list[str] = []
        self.search_error: Exception | None = None
        self.search_args: dict = {}
        self.client = TestClient(main.app, raise_server_exceptions=False)

        async def retrieve(question, **kwargs):
            self.searches.append(question)
            self.search_args = kwargs
            if self.search_error:
                raise self.search_error
            return self.passages

        monkeypatch.setattr(chat, "retrieve", retrieve)
        monkeypatch.setattr(chat, "get_llm", lambda: self.llm)
        monkeypatch.setattr(chat, "get_rewrite_llm", lambda: self.rewriter)
        monkeypatch.setattr(chat, "get_embeddings", lambda: None)
        monkeypatch.setattr(chat, "get_qdrant", lambda: None)
        self.limit(0, 0, 0, monkeypatch)
        self._monkeypatch = monkeypatch

    def limit(self, per_minute, per_day=0, total=0, monkeypatch=None):
        limiter = AnswerLimiter(per_minute, per_day, total)
        (monkeypatch or self._monkeypatch).setattr(chat, "get_limiter", lambda: limiter)

    def ask(self, question, history=(), headers=None, **body):
        body = {"personality": "thien_thu", "domains": ["chanhdao.vn"], **body}
        messages = [{"role": "user" if i % 2 == 0 else "assistant", "content": m} for i, m in enumerate(history)]
        return self.client.post("/api/chat", json={"question": question, "history": messages, **body}, headers=headers)

    @property
    def system(self) -> str:
        return self.llm.calls[-1][0].content

    @property
    def turn(self) -> str:
        return self.llm.calls[-1][-1].content


@pytest.fixture
def api(monkeypatch):
    return Api(monkeypatch)
