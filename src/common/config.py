"""Configuration, loaded from environment variables (prefix MCP_) or a .env file.

Phase 1 deliberately keeps this small: a GitHub token, the API base, and a
timeout. Secrets Manager, Redis, SQS and DynamoDB settings arrive in later
phases so that each phase runs with nothing more than what it actually needs.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MCP_", extra="ignore")

    # A classic PAT or fine-grained token. Optional: public repos work without
    # one, but you get 60 req/hr instead of 5000, which you will hit fast.
    github_token: str | None = None
    github_api_base: str = "https://api.github.com"

    request_timeout_seconds: float = 15.0

    # Guard so a 200k-line diff doesn't blow up the MCP response. Phase 2 moves
    # the diff body into S3 and returns only a reference, which removes the need
    # to truncate at all.
    max_diff_chars: int = 100_000


@lru_cache
def get_settings() -> Settings:
    return Settings()
