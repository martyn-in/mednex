"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
import secrets
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT_DIR / ".env")


class Settings:
    APP_NAME: str = os.getenv("MEDNEX_APP_NAME", "MedNex")
    ENV: str = os.getenv("MEDNEX_ENV", "production" if os.getenv("VERCEL") == "1" else "development")
    IS_VERCEL: bool = os.getenv("VERCEL") == "1"

    _RAW_DATA_DIR: str = os.getenv("MEDNEX_DATA_DIR", "")
    DATA_DIR: Path = (
        (Path(_RAW_DATA_DIR) if Path(_RAW_DATA_DIR).is_absolute() else (ROOT_DIR / _RAW_DATA_DIR))
        if _RAW_DATA_DIR
        else (Path("/tmp/mednex_data") if IS_VERCEL else (ROOT_DIR / "data"))
    )

    DATABASE_URL: str = os.getenv(
        "MEDNEX_DATABASE_URL",
        f"sqlite:///{(DATA_DIR / 'mednex.db').as_posix()}",
    )
    _RAW_SECRET_KEY: str = os.getenv("MEDNEX_SECRET_KEY", "").strip()
    if ENV == "production" and len(_RAW_SECRET_KEY.encode("utf-8")) < 32:
        raise RuntimeError(
            "MEDNEX_SECRET_KEY must be explicitly set and at least 32 bytes in production."
        )
    SECRET_KEY: str = _RAW_SECRET_KEY or secrets.token_urlsafe(48)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("MEDNEX_ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    ALLOW_DEMO_SESSIONS: bool = os.getenv("MEDNEX_ALLOW_DEMO_SESSIONS", "false").lower() == "true"
    TRUSTED_PROXY_COUNT: int = int(os.getenv("MEDNEX_TRUSTED_PROXY_COUNT", "1"))
    DATA_KEY: str = os.getenv("MEDNEX_DATA_KEY", "").strip()
    AUTH_COOKIE_NAME: str = os.getenv("MEDNEX_AUTH_COOKIE_NAME", "mednex_session")
    COOKIE_SECURE: bool = os.getenv("MEDNEX_COOKIE_SECURE", "true" if ENV == "production" else "false").lower() == "true"

    RULES_PATH: Path = ROOT_DIR / os.getenv("MEDNEX_RULES_PATH", "rules/clinical_rules_v1.json")
    OFFICIAL_RUBRIC_PATH: Path = ROOT_DIR / os.getenv("MEDNEX_OFFICIAL_RUBRIC_PATH", "rules/official_rubric.json")
    COST_MATRIX_PATH: Path = ROOT_DIR / os.getenv("MEDNEX_COST_MATRIX_PATH", "rules/evaluation_cost_matrix.json")
    MODELS_DIR: Path = ROOT_DIR / os.getenv("MEDNEX_MODELS_DIR", "models")
    OFFICIAL_DATASET_PATH: Path = ROOT_DIR / os.getenv("MEDNEX_OFFICIAL_DATASET_PATH", "data/official_opd_records.csv")

    _EXTRA_VERCEL_ORIGINS: list[str] = [
        f"https://{host}"
        for host in (os.getenv("VERCEL_URL", ""), os.getenv("VERCEL_PROJECT_PRODUCTION_URL", ""))
        if host
    ]
    CORS_ORIGINS: list[str] = list(
        dict.fromkeys(
            [
                o.strip()
                for o in os.getenv("MEDNEX_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
                if o.strip()
            ]
            + _EXTRA_VERCEL_ORIGINS
        )
    )
    SEED_DEMO_ON_STARTUP: bool = os.getenv("MEDNEX_SEED_DEMO_ON_STARTUP", "false").lower() in ("1", "true", "yes")
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_STT_MODEL: str = os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo")
    GROQ_STT_INDIC_MODEL: str = os.getenv("GROQ_STT_INDIC_MODEL", "whisper-large-v3")
    GROQ_TEXT_MODEL: str = os.getenv("GROQ_TEXT_MODEL", "qwen/qwen3.8-27b")
    GROQ_VISION_MODEL: str = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_VISION_MODEL: str = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
    CONVEX_SITE_URL: str = os.getenv("MEDNEX_CONVEX_SITE_URL", "").strip().rstrip("/")
    CONVEX_SYNC_SECRET: str = os.getenv("MEDNEX_CONVEX_SYNC_SECRET", "").strip()
    BLOB_READ_WRITE_TOKEN: str = os.getenv("BLOB_READ_WRITE_TOKEN", os.getenv("VERCEL_BLOB_READ_WRITE_TOKEN", "")).strip()


settings = Settings()
