import os
from pathlib import Path
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load .env from project root (explicitly, just in case)
load_dotenv(Path("/Users/keven/Desktop/omni-app/.env"))


class Settings(BaseModel):
    # LLM API Keys
    OPENROUTER_API_KEY: str = Field(
        default_factory=lambda: os.getenv("OPENROUTER_API_KEY", "")
    )
    MOONSHOT_API_KEY: str = Field(
        default_factory=lambda: os.getenv("MOONSHOT_API_KEY", "")
    )
    LLAMA_CLOUD_API_KEY: str = Field(
        default_factory=lambda: os.getenv("LLAMA_CLOUD_API_KEY", "")
    )

    # Model Names (Configurable via Environment Variables)
    CLAUDE_MODEL: str = Field(
        default_factory=lambda: os.getenv("CLAUDE_MODEL", "anthropic/claude-sonnet-4")
    )
    KIMI_MODEL: str = Field(
        default_factory=lambda: os.getenv("KIMI_MODEL", "moonshotai/kimi-k2.5")
    )
    KIMI_BASE_URL: str = Field(
        default_factory=lambda: os.getenv(
            "KIMI_BASE_URL", ""
        )  # Empty = use OpenRouter by default
    )
    GEMINI_MODEL: str = Field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "google/gemini-2.5-pro")
    )

    # OAuth (cloud drives)
    AZURE_CLIENT_ID: str = Field(
        default_factory=lambda: os.getenv("AZURE_CLIENT_ID", "")
    )
    GOOGLE_CLIENT_ID: str = Field(
        default_factory=lambda: os.getenv("GOOGLE_CLIENT_ID", "")
    )

    # Thresholds
    PIXEL_MATCH_PASS_THRESHOLD: float = Field(default=0.999)
    PIXEL_MATCH_REVIEW_THRESHOLD: float = Field(default=0.99)
    MAX_ITERATIONS: int = Field(default=5)
    PIXELMATCH_THRESHOLD: float = Field(default=0.1)

    # Storage
    STORAGE_ROOT: Path = Field(default=Path("./storage"))
    COMPONENTS_DIR: Path = Field(default=Path("./components/ui"))

    # Puppeteer / Node.js
    PUPPETEER_RENDER_SCRIPT: Path = Field(default=Path("./scripts/puppeteer_render.js"))
    PIXELMATCH_BRIDGE_SCRIPT: Path = Field(
        default=Path("./scripts/pixelmatch_bridge.js")
    )

    class Config:
        env_file = ".env"


# Global instance
settings = Settings()
