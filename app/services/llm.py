"""
LLM service — abstracts Gemini vs self-hosted chat models.
Returns a LangChain BaseChatModel so chains stay provider-agnostic.
"""

from langchain_core.language_models.chat_models import BaseChatModel

from app.config import Settings

# Enough for one rewritten question.
_REWRITE_TOKENS = 300


def build_llm(settings: Settings) -> BaseChatModel:
    """The model that answers."""
    return _build(
        settings,
        gemini_model=settings.GEMINI_LLM_MODEL,
        thinking_level=settings.GEMINI_THINKING_LEVEL,
        max_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
    )


def build_rewrite_llm(settings: Settings) -> BaseChatModel:
    """The model that rewrites follow-up questions. Self-hosting uses one model for both."""
    return _build(
        settings,
        gemini_model=settings.GEMINI_REWRITE_MODEL,
        thinking_level="minimal" if settings.GEMINI_THINKING_LEVEL else "",
        max_tokens=_REWRITE_TOKENS,
    )


def _build(settings: Settings, *, gemini_model: str, thinking_level: str, max_tokens: int) -> BaseChatModel:
    provider = settings.LLM_PROVIDER.lower()

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        # No temperature: Gemini 3.6 and 4 ignore it, and Gemini 4 refuses values out of range.
        return ChatGoogleGenerativeAI(
            model=gemini_model,
            google_api_key=settings.GEMINI_API_KEY,
            thinking_level=thinking_level or None,
            max_output_tokens=max_tokens,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=2,
        )

    if provider == "selfhost":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.SELFHOST_LLM_MODEL,
            base_url=settings.SELFHOST_BASE_URL,
            api_key=settings.SELFHOST_API_KEY,
            temperature=0.3,
            max_tokens=max_tokens,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=1,
        )

    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}. Use 'gemini' or 'selfhost'.")
