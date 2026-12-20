from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "RecruitmentOS"
    environment: str = "development"  # development | production

    # CORS: comma-separated list of allowed frontend origins
    cors_origins: str = "http://localhost:3000"

    # Database
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "recruitmentos"

    # Auth
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    # Email (sandbox only until a real provider is configured)
    email_provider: str = "sandbox"  # sandbox | ses | sendgrid

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @model_validator(mode="after")
    def check_production_safety(self) -> "Settings":
        if self.is_production and (
            self.jwt_secret == "dev-only-change-me" or len(self.jwt_secret) < 32
        ):
            raise ValueError(
                "JWT_SECRET must be a random string of 32+ characters in production"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()