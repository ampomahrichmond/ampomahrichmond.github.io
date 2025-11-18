"""
Application configuration settings
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # Application
    APP_NAME: str = "Survey Workflow Application"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Database
    DATABASE_URL: str = "postgresql://survey_user:survey_pass@localhost:5432/survey_db"

    # Email
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: str = "noreply@survey.com"
    SMTP_FROM_NAME: str = "Survey Workflow System"

    # AI Integration (stubbed for now)
    AI_API_ENDPOINT: Optional[str] = None
    AI_API_KEY: Optional[str] = None

    # Frontend
    FRONTEND_URL: str = "http://localhost:3000"

    # File Upload
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB
    ALLOWED_EXTENSIONS: set = {".xlsx", ".xls"}

    # Reminders
    REMINDER_DAYS_UNDER_REVIEW: int = 7
    REMINDER_DAYS_DRAFT: int = 14

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
