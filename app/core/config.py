from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "App Store Sentiment Analytics"
    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./app_store_sentiment.sqlite3"
    app_store_base_url: str = "https://itunes.apple.com"
    app_store_timeout_seconds: float = 15.0
    app_store_max_pages: int = 10
    artifacts_dir: str = "artifacts"
    sentiment_transformer_model: str = "cardiffnlp/twitter-roberta-base-sentiment-latest"
    sentiment_transformer_device: int = -1
    sentiment_transformer_max_length: int = 512
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    insights_model: str = "gpt-5.6-sol"
    openai_timeout_seconds: float = 60.0
    openai_max_retries: int = 3
    openai_retry_backoff_seconds: float = 2.0
    insights_max_output_tokens: int = 4000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
