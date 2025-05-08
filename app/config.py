"""Application configuration."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Server
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    debug: bool = Field(default=False)
    workers: int = Field(default=1)

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_timeout: float = Field(default=300.0)
    default_model: str = Field(default="llama3")

    # Database (PostgreSQL)
    database_url: str = Field(default="postgresql+asyncpg://user:password@localhost:5432/llm_server")

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0")

    # Rate limiting
    default_rate_limit_rpm: int = Field(default=60, description="Requests per minute")
    default_rate_limit_tpd: int = Field(default=100000, description="Tokens per day")

    # Auth
    master_key: str = Field(default="sk-master-changeme", description="Master API key for admin operations")

    # Logging
    log_level: str = Field(default="INFO")

    class Config:
        env_file = ".env"


settings = Settings()
