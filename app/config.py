from functools import lru_cache

from pydantic_settings import BaseSettings


def _items(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    # LLM provider for answers: "gemini" or "selfhost"
    LLM_PROVIDER: str = "gemini"
    # Embedding provider: "gemini" or "selfhost". It must be the one that embedded the collection
    # (dharma_pages uses Gemini). Changing it means embedding every document again.
    EMBEDDING_PROVIDER: str = "gemini"

    # Google Gemini
    GEMINI_API_KEY: str = ""
    GEMINI_LLM_MODEL: str = "gemini-4-hydrogen"
    # Small, fast model that turns a follow-up into a question that can be searched on its own.
    # It thinks at "minimal", which Gemini 4 models refuse: keep a Gemini 3 Flash-Lite model here.
    GEMINI_REWRITE_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    # Gemini 4: "low", "medium", "high" or "xhigh" ("minimal" is refused). Gemini 3: "minimal" to
    # "high". Empty for older models.
    GEMINI_THINKING_LEVEL: str = "low"

    # Self-hosted (OpenAI-compatible)
    SELFHOST_BASE_URL: str = "http://localhost:11434/v1"
    SELFHOST_API_KEY: str = "not-needed"
    SELFHOST_LLM_MODEL: str = "llama3"
    SELFHOST_EMBEDDING_MODEL: str = "nomic-embed-text"
    # Only for models that can shorten their vectors; 0 leaves it out of the request
    SELFHOST_EMBEDDING_DIMENSIONS: int = 0

    # Limits on one answer. The output limit includes the model's thinking: on the red-team set
    # (2026-12-17), gemini-4-hydrogen at "low" used at most about 2,000.
    LLM_MAX_OUTPUT_TOKENS: int = 4096
    LLM_TIMEOUT_SECONDS: float = 60

    # Qdrant
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_HTTPS: bool = False
    # A read-only key is enough: this service never writes
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "dharma_pages"

    # RAG: how many different passages the model reads, and the lowest similarity worth reading.
    # Chosen with evals/run_retrieval.py on 2026-12-17: from 0.62 to 0.66 every answered question
    # keeps its lessons and almost every off-topic question finds nothing. Measure again after
    # changing the collection or the embedding model.
    RAG_TOP_K: int = 8
    RAG_SCORE_THRESHOLD: float = 0.62

    # Who may use the API. Both are comma-separated.
    # Websites this bot may search; empty allows every domain in the collection.
    ALLOWED_DOMAINS: str = ""
    # Web pages whose browsers may call the API.
    ALLOWED_ORIGINS: str = "https://chanhdao.vn"
    ENABLE_API_DOCS: bool = False

    # Answers per visitor address and for everyone together; 0 turns a limit off. Counted in this
    # process only, so run one worker.
    RATE_LIMIT_PER_MINUTE: int = 20
    RATE_LIMIT_PER_DAY: int = 300
    RATE_LIMIT_TOTAL_PER_DAY: int = 3000
    # Header in which the proxy puts the visitor's address. Leave it empty when nothing sits in
    # front of the app: otherwise visitors could write it themselves.
    CLIENT_IP_HEADER: str = "CF-Connecting-IP"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def allowed_domains(self) -> list[str]:
        return [normalize_domain(domain) for domain in _items(self.ALLOWED_DOMAINS)]

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.rstrip("/") for origin in _items(self.ALLOWED_ORIGINS)]


def normalize_domain(domain: str) -> str:
    """The form the crawler stores: lower case, without "www."."""
    return domain.strip().lower().removeprefix("www.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
