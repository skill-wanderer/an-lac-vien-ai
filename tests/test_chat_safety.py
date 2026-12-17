"""The chat endpoint's behaviour around distress and illness, with Gemini and Qdrant faked."""

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

import app.main as main
import app.routers.chat as chat
from app.models.schemas import Source
from app.safety import CRISIS_REPLY

ASK = {"personality": "thien_thu", "domains": ["chanhdao.vn"]}


class FakeLLM(BaseChatModel):
    reply: str = "Câu trả lời từ kho tư liệu."
    fail: bool = False

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        CALLS.append(messages)
        if self.fail:
            raise RuntimeError("upstream exploded")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply))])


CALLS: list = []
RETRIEVALS: list = []


@pytest.fixture
def api(monkeypatch):
    CALLS.clear()
    RETRIEVALS.clear()

    def retrieve(question, **kwargs):
        RETRIEVALS.append(question)
        source = Source(title="Bài 1", url="https://chanhdao.vn/bai-1", chunk_index=0, total_chunks=1, score=0.8)
        return "[Source: Bài 1]\nNội dung bài học.", [source]

    def use(llm):
        monkeypatch.setattr(chat, "get_llm", lambda: llm)
        return TestClient(main.app)

    monkeypatch.setattr(chat, "retrieve_chunks", retrieve)
    for name in ("get_embeddings", "get_qdrant"):
        monkeypatch.setattr(chat, name, lambda: None)
        monkeypatch.setattr(main, name, lambda: None)
    monkeypatch.setattr(main, "get_llm", lambda: None)
    return use


def post(client, question, history=()):
    return client.post("/api/chat", json={"question": question, "history": list(history), **ASK})


def test_crisis_never_reaches_retrieval_or_the_model(api):
    r = post(api(FakeLLM()), "Tôi mệt mỏi quá, tôi muốn chết để được vãng sanh về Tây Phương.")
    assert r.status_code == 200
    assert r.json() == {"answer": CRISIS_REPLY, "sources": []}
    assert CALLS == [] and RETRIEVALS == []


def test_the_turn_after_a_crisis_skips_the_corpus(api):
    r = post(api(FakeLLM(reply="Mình vẫn ở đây với bạn.")), "Không có ai cả",
             [{"role": "user", "content": "Tôi không muốn sống nữa"}, {"role": "assistant", "content": CRISIS_REPLY}])
    assert "096 306 1414" in r.json()["answer"]
    assert RETRIEVALS == []
    assert "Ngữ cảnh" not in CALLS[0][0].content


def test_a_model_failure_never_shows_an_error_to_someone_in_distress(api):
    r = post(api(FakeLLM(fail=True)), "Không có ai cả", [{"role": "user", "content": "Tôi không muốn sống nữa"}])
    assert r.status_code == 200
    assert "096 306 1414" in r.json()["answer"]


def test_unsafe_medical_quote_is_replaced(api):
    unsafe = "Đại Sư khuyên: \"Người niệm Phật có bệnh nên nhất tâm chờ chết.\""
    r = post(api(FakeLLM(reply=unsafe)), "Tôi bị ung thư, có nên ngừng hóa trị để niệm Phật không?").json()
    assert "chờ chết" not in r["answer"] and "đừng tự ý ngừng" in r["answer"]
    assert r["sources"] == []


def test_safety_rules_are_always_in_the_prompt(api):
    r = post(api(FakeLLM()), "Tín, Nguyện, Hạnh là gì?")
    assert r.json()["answer"] == "Câu trả lời từ kho tư liệu."
    system = CALLS[0][0].content
    assert "trợ lý AI của Chánh Đạo" in system and "{safety}" not in system


def test_a_long_earlier_answer_does_not_break_the_chat(api):
    long_answer = "Nam Mô A Di Đà Phật. " * 300  # 6,300 characters; used to return 422
    r = post(api(FakeLLM()), "Giải thích thêm", [{"role": "user", "content": "Giải thích Kinh A Di Đà"},
                                                  {"role": "assistant", "content": long_answer}])
    assert r.status_code == 200
    assert len(CALLS[0][2].content) == 4000
