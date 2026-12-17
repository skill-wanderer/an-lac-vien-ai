"""
Embedding service — abstracts Gemini vs self-hosted embeddings.
Both paths return a LangChain Embeddings instance so the rest of the
app stays provider-agnostic.

Queries must be embedded by the model that embedded the collection, so this follows
EMBEDDING_PROVIDER and not LLM_PROVIDER.
"""

from langchain_core.embeddings import Embeddings

from app.config import Settings


def build_embeddings(settings: Settings) -> Embeddings:
    provider = settings.EMBEDDING_PROVIDER.lower()

    if provider == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(
            model=f"models/{settings.GEMINI_EMBEDDING_MODEL}",
            google_api_key=settings.GEMINI_API_KEY,
        )

    if provider == "selfhost":
        from langchain_openai import OpenAIEmbeddings

        dimensions = settings.SELFHOST_EMBEDDING_DIMENSIONS
        return OpenAIEmbeddings(
            model=settings.SELFHOST_EMBEDDING_MODEL,
            openai_api_base=settings.SELFHOST_BASE_URL,
            openai_api_key=settings.SELFHOST_API_KEY,
            # Send text. The default sends OpenAI token numbers, which other servers can't read.
            check_embedding_ctx_length=False,
            **({"dimensions": dimensions} if dimensions else {}),
        )

    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {provider!r}. Use 'gemini' or 'selfhost'.")
