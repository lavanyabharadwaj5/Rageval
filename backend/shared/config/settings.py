"""Application configuration using pydantic-settings."""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Application
    app_name: str = "RAG Eval Dashboard"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # Database
    database_url: str = "postgresql+asyncpg://rageval:rageval@localhost:5432/rageval"
    database_url_sync: str = "postgresql://rageval:rageval@localhost:5432/rageval"
    db_pool_size: int = 20
    db_max_overflow: int = 10

    # Redis (for queue and caching)
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 300

    # Evaluation
    eval_batch_size: int = 50
    eval_workers: int = 4
    default_faithfulness_threshold: float = 0.7
    default_relevance_threshold: float = 0.7
    default_correctness_threshold: float = 0.7

    # Authentication
    api_key: Optional[str] = None  # Set to enable API key auth (required for remote access)
    api_key_header: str = "X-API-Key"

    # Milvus (for Explorer page)
    milvus_host: str = "10.0.3.55"
    milvus_port: str = "19530"
    milvus_user: Optional[str] = None
    milvus_password: Optional[str] = None
    milvus_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    milvus_embedding_dim: Optional[int] = None  # required for OpenAI models
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None  # for Azure/custom OpenAI-compatible endpoints

    # Alerting
    alert_check_interval_seconds: int = 60
    alert_cooldown_minutes: int = 30
    alert_webhook_url: Optional[str] = None

    # CORS — add your remote server IPs/domains here
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173", "*"]

    model_config = {"env_file": ".env", "env_prefix": "RAGEVAL_"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
