"""Runtime configuration. Keys can come from .env or be set (in memory only) from the UI."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATASET_DIR = DATA_DIR / "datasets"
DATASET_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "agentforge.db"

PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "label": "Groq (free tier)",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "label": "Google Gemini (free tier)",
    },
}


@dataclass
class RuntimeConfig:
    provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "auto"))
    groq_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    gemini_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-flash-latest"))
    concurrency: int = field(default_factory=lambda: int(os.getenv("LLM_CONCURRENCY", "2")))
    temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.1")))
    price_in: float = field(default_factory=lambda: float(os.getenv("PRICE_IN_PER_M", "0.59")))
    price_out: float = field(default_factory=lambda: float(os.getenv("PRICE_OUT_PER_M", "0.79")))

    def resolved_provider(self) -> str:
        if self.provider == "mock":
            return "mock"
        if self.provider == "groq":
            return "groq" if self.groq_key else "mock"
        if self.provider == "gemini":
            return "gemini" if self.gemini_key else "mock"
        # auto
        if self.groq_key:
            return "groq"
        if self.gemini_key:
            return "gemini"
        return "mock"

    def model_for(self, provider: str) -> str:
        return {"groq": self.groq_model, "gemini": self.gemini_model}.get(provider, "offline-simulation")

    def key_for(self, provider: str) -> str:
        return {"groq": self.groq_key, "gemini": self.gemini_key}.get(provider, "")


cfg = RuntimeConfig()

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
