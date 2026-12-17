"""Checks at start-up that the configured Gemini models exist and accept the key."""

import logging

from app.config import Settings

logger = logging.getLogger("app.models")


async def model_problem(settings: Settings) -> str | None:
    """
    Why a configured Gemini model can't be used, or None.

    Only a clear "no" from Google counts, such as a retired model or a wrong key. If Google can't be
    reached, the app still starts: it can at least answer people in crisis.
    """
    models = []
    if settings.EMBEDDING_PROVIDER.lower() == "gemini":
        models.append(settings.GEMINI_EMBEDDING_MODEL)
    if settings.LLM_PROVIDER.lower() == "gemini":
        models += [settings.GEMINI_LLM_MODEL, settings.GEMINI_REWRITE_MODEL]
    if not models:
        return None

    from google import genai
    from google.genai.errors import ClientError
    from google.genai.types import HttpOptions

    client = genai.Client(api_key=settings.GEMINI_API_KEY, http_options=HttpOptions(timeout=10_000))
    for model in dict.fromkeys(models):
        try:
            await client.aio.models.get(model=model)
        except ClientError as exc:
            if exc.code != 429:
                return f"Gemini refused {model!r}: {exc.code} {exc.status}"
        except Exception as exc:
            logger.warning("Couldn't check the model %r (%s); starting anyway", model, type(exc).__name__)
    return None
