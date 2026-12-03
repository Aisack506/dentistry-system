from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DATABASE_URL: str
    TESTING: int = 1
    PROMETHEUS_USER: str
    PROMETHEUS_PASS: str
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    RATE_LIMIT: str = "5/minute"
    REFRESH_RATE_LIMIT: str = "20/minute"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REDIS_URL: str
    ISSUER: str
    DEBUG: bool = True
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    MAX_AVAILABILITY_RANGE_DAYS: int = 31

    RESEND_API_KEY: str
    MAIL_FROM: str

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )

settings = Settings()
