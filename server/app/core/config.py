from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = ""
    TAVILY_API_KEY: str = ""

    # Chat LLM via OpenAI-compatible API (e.g. OpenRouter)
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://openrouter.ai/api/v1"
    CHAT_MODEL: str = "google/gemini-2.5-flash"

    # Local embeddings via sentence-transformers (768 dims, no API key)
    LOCAL_EMBEDDING_MODEL: str = "sentence-transformers/all-mpnet-base-v2"
    EMBEDDING_DIMENSIONS: int = 768


settings = Settings()
