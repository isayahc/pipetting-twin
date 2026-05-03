from autogen import LLMConfig

from app.core.config import settings


def gemini_llm_config() -> LLMConfig:
    """Chat LLM config — OpenAI-compatible client pointed at OpenRouter.

    Despite the function name, this routes through ag2[openai], not ag2[gemini].
    Set CHAT_MODEL (e.g. ``google/gemini-2.5-flash``) to choose the upstream model.
    """
    if not settings.OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    entry: dict = {
        "model": settings.CHAT_MODEL,
        "api_type": "openai",
        "api_key": settings.OPENAI_API_KEY,
    }
    if settings.OPENAI_BASE_URL:
        entry["base_url"] = settings.OPENAI_BASE_URL
    return LLMConfig(entry)
