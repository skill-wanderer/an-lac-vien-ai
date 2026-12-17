"""Search, output cleaning, limits, providers and start-up checks on their own."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from google.genai.errors import ClientError, ServerError
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

import app.main as main
import app.services.retriever as retriever
from app.config import Settings
from app.limits import AnswerLimiter, visitor_address
from app.services.embeddings import build_embeddings
from app.services.llm import build_llm, build_rewrite_llm
from app.services.markdown import clean_answer
from app.services.models import model_problem
from app.services.retriever import build_qdrant_client, list_domains, retrieve
from tests.conftest import SlowEmbeddings

SITE = "https://chanhdao.vn"


def settings(**values) -> Settings:
    return Settings(**{"GEMINI_API_KEY": "test-key", "ALLOWED_DOMAINS": "", **values})


# ---------------------------------------------------------------- search

def words(prefix: str, count: int = 120) -> str:
    return " ".join(f"{prefix}{i}" for i in range(count))


def point(i, url, text, similarity, domain="chanhdao.vn"):
    vector = [similarity, (1 - similarity**2) ** 0.5, 0.0]
    return PointStruct(id=i, vector=vector, payload={"title": f"T{i}", "url": url, "text": text, "domain": domain, "chunk_index": i, "total_chunks": 9})


def search(points, **kwargs):
    async def run():
        qdrant = AsyncQdrantClient(":memory:")
        await qdrant.create_collection("dharma_pages", VectorParams(size=3, distance=Distance.COSINE))
        await qdrant.upsert("dharma_pages", points)
        return await retrieve("câu hỏi", embeddings=SlowEmbeddings(), qdrant=qdrant, settings=kwargs.pop("settings", settings()), **kwargs)

    return asyncio.run(run())


def test_copies_of_a_lesson_take_one_place_and_cite_the_lesson_itself():
    lesson, header = words("a"), "Title: Ngũ Giới\nDescription: Mô tả\n\n"
    found = search([
        point(1, f"{SITE}/bai-5?tab=quiz", header + lesson, 0.95),
        point(2, f"{SITE}/bai-5?tab=audio", header + lesson, 0.95),
        point(3, f"{SITE}/bai-5", header + lesson, 0.94),
        point(4, f"{SITE}/thu-vien/bai-5", "Title: Khác\n\nTrang chủ Thư viện " + lesson, 0.93),
        point(5, f"{SITE}/bai-6", words("b"), 0.80),
    ])
    assert [(p.url, p.score) for p in found] == [(f"{SITE}/bai-5", 0.95), (f"{SITE}/bai-6", 0.80)]


def test_neighbouring_passages_of_one_page_are_both_kept():
    text = words("a", 400).split()
    found = search([point(1, f"{SITE}/bai", " ".join(text[:220]), 0.9), point(2, f"{SITE}/bai", " ".join(text[200:]), 0.8)])
    assert len(found) == 2


def test_top_k_counts_different_passages():
    copies = [point(i, f"{SITE}/bai-1?tab={i}", words("a"), 0.95) for i in range(6)]
    others = [point(10 + i, f"{SITE}/khac-{i}", words(f"k{i}x"), 0.9 - i / 100) for i in range(5)]
    assert len(search(copies + others, settings=settings(RAG_TOP_K=4))) == 4


def test_filters_and_threshold():
    points = [point(1, f"{SITE}/a", words("a"), 0.9), point(2, "https://khac.vn/b", words("b"), 0.9, "khac.vn"), point(3, f"{SITE}/c", words("c"), 0.3)]
    assert [p.url for p in search(points, domains=["chanhdao.vn"])] == [f"{SITE}/a"]
    assert len(search(points, domains=["chanhdao.vn", "khac.vn"])) == 2
    assert [p.url for p in search(points, url=f"{SITE}/a")] == [f"{SITE}/a"]
    assert search(points, url=SITE) == [], "the filter is an exact address, as documented"


def test_domains_are_read_once_an_hour(monkeypatch):
    monkeypatch.setattr(retriever, "_domains_cache", {})

    class Qdrant:
        reads = 0

        async def facet(self, **_):
            raise RuntimeError("no index on domain")

        async def scroll(self, offset, **_):
            self.reads += 1
            return [PointStruct(id=1, vector=[], payload={"domain": "chanhdao.vn"})], None

    async def run():
        qdrant = Qdrant()
        answers = await asyncio.gather(*(list_domains(qdrant, settings()) for _ in range(5)))
        return qdrant.reads, answers

    assert asyncio.run(run()) == (1, [["chanhdao.vn"]] * 5)


def test_qdrant_client_uses_the_key_and_https():
    client = build_qdrant_client(settings(QDRANT_HTTPS=True, QDRANT_API_KEY="read-only"))._client
    assert client.rest_uri.startswith("https://")
    assert client._rest_headers["api-key"] == "read-only"


# ---------------------------------------------------------------- output cleaning

@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("**Tín** và *Nguyện*\n\n- một\n- hai\n\n> trích", "**Tín** và *Nguyện*\n\n- một\n- hai\n\n> trích"),
        ("[Bài 1](https://chanhdao.vn/bai-1)", "[Bài 1](https://chanhdao.vn/bai-1)"),
        ("[Bài 1](https://chanhdao.vn/bai-1?tab=audio)", "[Bài 1](https://chanhdao.vn/bai-1?tab=audio)"),
        ("[Bài 9](https://chanhdao.vn/bai-9)", "Bài 9"),
        ("[x](javascript:alert(1))", "x"),
        ("![a](https://evil.example/p.png?q=secret)", "a"),
        ("Xem https://chanhdao.vn/bai-1.", "Xem https://chanhdao.vn/bai-1."),
        ("Xem https://evil.example/a", "Xem evil.example/a"),
        ("Xem www.evil.example", "Xem evil.example"),
        ("<https://chanhdao.vn/bai-1>", "https://chanhdao.vn/bai-1"),
        ("a <!-- ẩn --> b", "a   b"),
        ("<script>alert(1)</script>", "alert(1)"),
        ("<img src=x onerror=alert(1)", "&lt;img src=x onerror=alert(1)"),
        ("[x]: https://evil.example", ""),
        ("3 < 5 và 7 > 2", "3 < 5 và 7 > 2"),
    ],
)
def test_clean_answer(raw, clean):
    assert clean_answer(raw, [f"{SITE}/bai-1"]) == clean


# ---------------------------------------------------------------- limits

def test_limits_count_per_visitor_and_in_total():
    now = [1_000_000.0]
    limiter = AnswerLimiter(per_minute=2, per_day=3, total_per_day=5, clock=lambda: now[0])
    assert [limiter.check("a"), limiter.check("a")] == [0, 0]
    assert 1 <= limiter.check("a") <= 60
    now[0] += 60
    assert limiter.check("a") == 0
    assert limiter.check("a") > 60, "the daily limit is reached"
    assert [limiter.check("b"), limiter.check("c")] == [0, 0]
    assert limiter.check("d") > 60, "the shared limit is reached"
    now[0] += 86_400
    assert limiter.check("a") == 0
    assert len(limiter._counts) == 3, "old counts are dropped"


class Request:
    def __init__(self, headers, host="10.0.0.1"):
        self.headers, self.client = headers, type("Client", (), {"host": host})


def test_visitor_address():
    cf = "CF-Connecting-IP"
    assert visitor_address(Request({cf: "203.0.113.7"}), settings()) == "203.0.113.7"
    assert visitor_address(Request({}), settings()) == "10.0.0.1"
    assert visitor_address(Request({cf: "203.0.113.7"}), settings(CLIENT_IP_HEADER="")) == "10.0.0.1"
    assert visitor_address(Request({cf: "not an address"}), settings()) == "unknown"
    one_line = {visitor_address(Request({cf: f"2001:db8:1:2::{i}"}), settings()) for i in range(5)}
    assert one_line == {"2001:db8:1:2::/64"}


# ---------------------------------------------------------------- providers

def test_every_model_call_is_limited():
    for llm in (build_llm(settings()), build_rewrite_llm(settings())):
        assert llm.max_output_tokens and llm.timeout and llm.max_retries <= 2
    answers = build_llm(settings())
    assert answers.model.endswith("gemini-4-hydrogen")
    # Gemini 4 refuses "minimal" and ignores temperature.
    assert answers.thinking_level == "low" and answers.temperature is None


def test_a_self_hosted_model_works_with_gemini_embeddings():
    mixed = settings(LLM_PROVIDER="selfhost")
    assert type(build_llm(mixed)).__name__ == "ChatOpenAI"
    assert type(build_embeddings(mixed)).__name__ == "GoogleGenerativeAIEmbeddings"


def test_self_hosted_embeddings_send_plain_text():
    embeddings = build_embeddings(settings(EMBEDDING_PROVIDER="selfhost"))
    assert embeddings.check_embedding_ctx_length is False and embeddings.dimensions is None


# ---------------------------------------------------------------- readiness

@pytest.fixture
def google(monkeypatch):
    """Google's answer to "does this model exist?"."""
    answers = {}

    class Models:
        async def get(self, model):
            if model in answers:
                raise answers[model]

    class Client:
        def __init__(self, **_):
            if "client" in answers:
                raise answers["client"]
            self.aio = type("Aio", (), {"models": Models()})

    monkeypatch.setattr("google.genai.Client", Client)
    return answers


def test_a_retired_model_or_wrong_key_is_a_problem(google):
    assert asyncio.run(model_problem(settings())) is None
    google["gemini-4-hydrogen"] = ClientError(404, {"error": {"status": "NOT_FOUND", "message": "gone"}})
    assert "404" in asyncio.run(model_problem(settings()))


def test_an_outage_at_google_does_not_stop_the_app(google):
    google["gemini-4-hydrogen"] = ServerError(503, {"error": {"status": "UNAVAILABLE", "message": "later"}})
    google["gemini-embedding-001"] = ConnectionError()
    assert asyncio.run(model_problem(settings())) is None


@pytest.mark.parametrize(
    ("where", "error", "status"),
    [
        (None, None, 200),
        ("gemini-4-hydrogen", ClientError(404, {"error": {"status": "NOT_FOUND"}}), 503),
        ("client", ValueError("Missing key inputs argument!"), 503),
    ],
    ids=["models-work", "model-retired", "check-crashed"],
)
def test_readiness_follows_the_model_check(google, where, error, status):
    if where:
        google[where] = error
    with TestClient(main.app) as client:
        for _ in range(50):
            if main.app.state.model_check.done():
                break
            client.get("/ready")
        answer = client.get("/ready")
        assert answer.status_code == status and "gemini" not in answer.text
        assert client.get("/health").status_code == 200
