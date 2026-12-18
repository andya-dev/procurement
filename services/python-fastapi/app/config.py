from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

# Load root .env or infra/.env if present (supports both local dev and shallow /app Docker containers)
_HERE = Path(__file__).resolve()
_ROOT = _HERE.parents[3] if len(_HERE.parents) > 3 else _HERE.parent
for _env_candidate in (_ROOT / ".env", _ROOT / "infra" / ".env", Path(".env")):
    if _env_candidate.exists():
        load_dotenv(_env_candidate, override=False)
        break


@dataclass(frozen=True)
class Settings:
    architecture_option: str = "A"
    service_name: str = "buyamia-lfl-option-a-python"
    rule_version: str = "units-v1.3.0"
    prompt_version: str = "semantic-judge-v1.2.0"

    storage_backend: str = os.getenv("STORAGE_BACKEND", "postgres")  # "postgres" | "memory"
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql://buyamia:buyamia2026@127.0.0.1:5434/buyamia_lfl",
    )
    redis_url: str = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    redis_prefix: str = "lfl:a"

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    gemini_tier2_model: str = os.getenv("GEMINI_TIER2_MODEL", "gemini-3.5-flash")
    gemini_embed_model: str = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
    gemini_base_url: str = os.getenv(
        "GEMINI_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta",
    )
    qdrant_url: str = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
    qdrant_collection: str = "lfl_a_l2_cloud"
    qdrant_threshold: float = float(os.getenv("QDRANT_SEMANTIC_THRESHOLD", "0.93"))
    cascade_conf_threshold: float = float(os.getenv("CASCADE_OLLAMA_CONFIDENCE_THRESHOLD", "0.85"))
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    ollama_chat_model: str = os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:7b")

    port: int = int(os.getenv("OPTION_A_PORT", "8001"))
    cache_ttl_seconds: int = int(os.getenv("CACHE_TTL_SECONDS", "604800"))
    idempotency_ttl_seconds: int = int(os.getenv("IDEMPOTENCY_TTL_SECONDS", "86400"))
    singleflight_lock_ms: int = int(os.getenv("SINGLEFLIGHT_LOCK_MS", "15000"))
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "12"))
    cb_failure_threshold: int = int(os.getenv("CIRCUIT_BREAKER_FAILURE_THRESHOLD", "5"))
    cb_reset_seconds: int = int(os.getenv("CIRCUIT_BREAKER_RESET_SECONDS", "30"))
    batch_concurrency: int = int(os.getenv("BATCH_CONCURRENCY", "10"))


def load_settings() -> Settings:
    return Settings(
        storage_backend=os.getenv("STORAGE_BACKEND", "postgres"),
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql://buyamia:buyamia2026@127.0.0.1:5434/buyamia_lfl",
        ),
        redis_url=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        gemini_tier2_model=os.getenv("GEMINI_TIER2_MODEL", "gemini-3.5-flash"),
        gemini_embed_model=os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001"),
        gemini_base_url=os.getenv(
            "GEMINI_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta",
        ),
        qdrant_url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"),
        qdrant_threshold=float(os.getenv("QDRANT_SEMANTIC_THRESHOLD", "0.93")),
        llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "12")),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ollama_chat_model=os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:7b"),
    )
