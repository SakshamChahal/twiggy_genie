"""Configuration loaded from environment variables (no hardcoded secrets)."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load backend/.env first, then root/.env if present (never overrides existing env vars)
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_ROOT / ".env")


class Settings:
    MONGODB_URI: str = os.getenv("MONGODB_URI", "").strip()
    MONGODB_DB_NAME: str = os.getenv("MONGODB_DB_NAME", "twiggy_genie").strip()
    USE_IN_MEMORY_DB: bool = os.getenv("USE_IN_MEMORY_DB", "false").strip().lower() in ("1", "true", "yes")

    JWT_SECRET: str = os.getenv("JWT_SECRET", "").strip()
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256").strip()
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))

    COMMERCE_HOST: str = os.getenv("COMMERCE_HOST", "127.0.0.1").strip()
    COMMERCE_PORT: int = int(os.getenv("COMMERCE_PORT", "8000"))
    COMMERCE_API_URL: str = os.getenv("COMMERCE_API_URL", "http://127.0.0.1:8000").rstrip("/")

    CONFIRMATION_TTL_SECONDS: int = int(os.getenv("CONFIRMATION_TTL_SECONDS", "600"))
    HIGH_VALUE_THRESHOLD: float = float(os.getenv("HIGH_VALUE_THRESHOLD", "2000"))
    ORDER_SIMULATOR_INTERVAL_SECONDS: float = float(os.getenv("ORDER_SIMULATOR_INTERVAL_SECONDS", "0"))

    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
        if o.strip()
    ]

    MCP_HOST: str = os.getenv("MCP_HOST", "127.0.0.1").strip()
    MCP_PORT: int = int(os.getenv("MCP_PORT", "8001"))
    MCP_SERVER_URL: str = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8001/mcp").strip()
    MCP_ALLOW_ALL_HOSTS: bool = os.getenv("MCP_ALLOW_ALL_HOSTS", "false").strip().lower() in ("1", "true", "yes")

    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    GROQ_MAX_TOKENS: int = int(os.getenv("GROQ_MAX_TOKENS", "1024"))
    GROQ_TEMPERATURE: float = float(os.getenv("GROQ_TEMPERATURE", "0.1"))

    @classmethod
    def resolve_dataset_dir(cls) -> Path:
        env_dir = os.getenv("DATASET_DIR", "").strip()
        candidates = []
        if env_dir:
            p = Path(env_dir)
            candidates.append(p if p.is_absolute() else PROJECT_ROOT / p)
        candidates.extend([
            BACKEND_DIR / "data" / "twiggy_genie_v1",
            PROJECT_ROOT / "twiggy_genie_v1",
            BACKEND_DIR / "data",
        ])
        for candidate in candidates:
            if (candidate / "restaurants.json").exists() and (candidate / "dishes.json").exists():
                return candidate
        return BACKEND_DIR / "data" / "twiggy_genie_v1"

    @classmethod
    def effective_jwt_secret(cls) -> str:
        """Return configured JWT_SECRET, or a process-local random secret for dev/test."""
        if cls.JWT_SECRET:
            return cls.JWT_SECRET
        # Never embed a fixed secret in source code; generate an ephemeral secret if unset.
        if not hasattr(cls, "_ephemeral_secret"):
            import secrets
            cls._ephemeral_secret = secrets.token_urlsafe(48)
        return cls._ephemeral_secret


settings = Settings()
