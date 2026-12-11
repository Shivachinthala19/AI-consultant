from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: str = ""
    claude_primary_model: str = "claude-sonnet-5-5"
    claude_fast_model: str = "claude-haiku-5-5"
    llm_provider: str = "anthropic"

    task1_base_url: str = "http://127.0.0.1:8001"
    task3_host: str = "0.0.0.0"
    task3_port: int = 8003
    default_hourly_rate_usd: float = 125.0
    data_path: str = str(BASE_DIR / "data" / "task3_state.json")

    @property
    def use_mock_llm(self) -> bool:
        key = self.anthropic_api_key.strip()
        return self.llm_provider.lower() == "mock" or not key or key == "your_anthropic_api_key_here"


settings = Settings()
