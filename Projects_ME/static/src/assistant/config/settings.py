"""All settings in one place. Values come from env vars (LDA_*) or a .env file."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LDA_", env_file=".env", extra="ignore")

    data_dir: Path = Path.home() / ".lda"
    api_token: str = ""
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    host: str = "127.0.0.1"
    port: int = 8765
    timezone: str = "UTC"

    model: str = "claude-sonnet-5-5"
    max_tokens: int = 2048
    agent_max_steps: int = 8
    write_mode: str = "auto"  # auto | propose | apply
    monthly_budget_usd: float = 50.0
    blocked_tools: set[str] = set()  # tools no assistant may ever use

    # folders the file tools may touch: {"name": "/abs/path"}
    workspaces: dict[str, str] = {}

    @property
    def db_path(self) -> Path:
        return self.data_dir / "assistant.db"


def load_settings(**overrides) -> Settings:
    settings = Settings(**overrides)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
