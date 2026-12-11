from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # AI / Claude
    anthropic_api_key: str = ""
    claude_primary_model: str = "claude-sonnet-5-5"
    claude_fast_model: str = "claude-haiku-5-5"
    claude_vision_model: str = "claude-sonnet-5-5"
    llm_provider: str = "anthropic"  # "anthropic" | "mock"

    # Embeddings
    embedding_provider: str = "local"  # "voyage" | "openai" | "local"
    voyage_api_key: str = ""
    openai_api_key: str = ""
    embedding_model: str = "voyage-3-lite"
    embedding_dimension: int = 384

    # Database
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'knowledge_brain.db').as_posix()}"

    # Server
    task1_host: str = "0.0.0.0"
    task1_port: int = 8001

    # Crawler & Scheduler
    sitemap_url: str = "https://support.brilliantdirectories.com/support/sitemap.xml"
    crawl_max_concurrency: int = 2
    crawl_delay_seconds: float = 0.5
    crawl_timeout_seconds: float = 15.0
    crawl_max_retries: int = 3
    ingestion_cron_hour: int = 2
    ingestion_cron_minute: int = 0
    images_dir: str = str(BASE_DIR / "data" / "images")

    # Retrieval & RAG
    retrieval_mode: str = "hybrid"  # "semantic" | "keyword" | "hybrid"
    retrieval_top_k: int = 5
    min_evidence_score: float = 0.30

    @property
    def use_mock_llm(self) -> bool:
        key = self.anthropic_api_key.strip()
        return self.llm_provider.lower() == "mock" or not key or key == "your_anthropic_api_key_here"


settings = Settings()
