from pathlib import Path
from typing import List
from pydantic import computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET_KEY = "receiptiq-insecure-dev-secret-key-change-in-production-12345"
INSECURE_DEFAULT_DB_PASSWORD = "receiptiq_secret"


class Settings(BaseSettings):
    """ReceiptIQ Application Settings loaded from environment variables."""

    PROJECT_NAME: str = "ReceiptIQ"
    VERSION: str = "0.7.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Security & JWT configuration
    SECRET_KEY: str = INSECURE_DEFAULT_SECRET_KEY
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    AUTH_RATE_LIMIT_PER_MINUTE: int = 120

    # Backend server bind configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS configuration
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Database connection parameters
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5435
    POSTGRES_USER: str = "receiptiq"
    POSTGRES_PASSWORD: str = INSECURE_DEFAULT_DB_PASSWORD
    POSTGRES_DB: str = "receiptiq_db"

    # Storage parameters
    STORAGE_DIR: str = "storage/receipts"
    MAX_UPLOAD_SIZE_BYTES: int = 15 * 1024 * 1024  # 15 MB
    MAX_IMAGE_DIMENSION: int = 10000               # 10k x 10k px max
    MAX_PDF_PAGES: int = 10                        # Bounded PDF processing

    # OCR parameters
    OCR_ENGINE: str = "auto"                       # "auto", "tesseract", "mock"
    TESSERACT_CMD: str = "tesseract"
    DEFAULT_OCR_LANGUAGE: str = "eng"
    DEFAULT_OCR_PSM: int = 6                       # Assume uniform single block of text

    # AI Extraction parameters
    EXTRACTION_PROVIDER: str = "auto"              # "auto", "openai", "gemini", "rule_based", "mock"
    EXTRACTION_TIMEOUT_SECONDS: float = 30.0
    OPENAI_API_KEY: str | None = None
    OPENAI_API_BASE: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-1.5-flash"

    @model_validator(mode="after")
    def enforce_production_security_invariants(self) -> "Settings":
        """Prevents accidental startup in production with development secrets or debug mode."""
        if self.ENVIRONMENT.strip().lower() == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be False when ENVIRONMENT='production'.")
            if (
                not self.SECRET_KEY
                or self.SECRET_KEY == INSECURE_DEFAULT_SECRET_KEY
                or len(self.SECRET_KEY) < 32
            ):
                raise ValueError(
                    "SECRET_KEY must be replaced with a cryptographically random secret "
                    "of at least 32 characters when ENVIRONMENT='production'."
                )
            if self.POSTGRES_PASSWORD == INSECURE_DEFAULT_DB_PASSWORD:
                raise ValueError(
                    "POSTGRES_PASSWORD cannot use the development default in production."
                )
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        """Asynchronous database URI for asyncpg."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SYNC_DATABASE_URI(self) -> str:
        """Synchronous database URI for Alembic and migration scripts."""
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def STORAGE_PATH(self) -> Path:
        """Absolute or resolved Path to storage directory."""
        path = Path(self.STORAGE_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
