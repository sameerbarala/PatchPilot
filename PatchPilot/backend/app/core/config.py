"""Core configuration and settings for PatchPilot."""
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    PROJECT_NAME: str = "PatchPilot"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api"

    # GitHub
    GITHUB_TOKEN: str = ""
    
    # LLM
    GEMINI_API_KEY: str = ""
    LLM_PROVIDER: str = "gemini"
    LLM_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FALLBACK_MODEL: str = ""
    TOKEN_BUDGET: int = 100000
    MAX_ATTEMPTS: int = 3

    # Database
    DATABASE_URL: str = "sqlite:///./patchpilot.db"

    # Docker Sandbox
    DOCKER_TIMEOUT: int = 120
    DOCKER_CPU_LIMIT: float = 1.0
    DOCKER_MEM_LIMIT: str = "512m"
    SANDBOX_IMAGE: str = "patchpilot-sandbox:latest"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
