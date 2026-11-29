"""
Application configuration loaded from environment variables.
"""

import os
from pathlib import Path


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./compliance.db")
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "change-this-secret")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "mock")
    AI_API_KEY: str = os.getenv("AI_API_KEY", "")
    OCR_ENGINE: str = os.getenv("OCR_ENGINE", "tesseract")
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "15"))


settings = Settings()
