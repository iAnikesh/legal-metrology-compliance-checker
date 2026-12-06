from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "FoodScan Backend"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    SECRET_KEY: str = "change-this-in-production-must-be-32-chars-min"

    # JWT
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database
    DATABASE_URL: str = "sqlite:///./foodscan.db"

    # File Storage
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    MAX_UPLOAD_FILES: int = 10
    ALLOWED_EXTENSIONS: str = "jpg,jpeg,png,webp"

    # External Services
    VISION_SERVICE_URL: str = "http://localhost:8001"
    EXTRACTION_SERVICE_URL: str = "http://localhost:8002"
    RULES_SERVICE_URL: str = "http://localhost:8003"
    INGREDIENT_SERVICE_URL: str = "http://localhost:8004"
    REPORT_SERVICE_URL: str = "http://localhost:8005"

    # CORS
    ALLOWED_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173,"
        "http://localhost:3000,http://localhost:8080"
    )
    FRONTEND_URL: str = ""

    # Admin
    ADMIN_EMAIL: str = "admin@foodscan.com"
    ADMIN_PASSWORD: str = "changeme123"

    @property
    def allowed_extensions_list(self) -> List[str]:
        return [ext.strip().lower() for ext in self.ALLOWED_EXTENSIONS.split(",") if ext.strip()]

    @property
    def allowed_origins_list(self) -> List[str]:
        raw_allowed = [
            origin.strip().rstrip("/")
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]
        raw_frontend = (
            [
                origin.strip().rstrip("/")
                for origin in self.FRONTEND_URL.split(",")
                if origin.strip()
            ]
            if self.FRONTEND_URL
            else []
        )

        is_prod = self.ENVIRONMENT.strip().lower() in {"prod", "production"}
        if is_prod and raw_frontend and "ALLOWED_ORIGINS" not in os.environ:
            candidates = raw_frontend
        else:
            candidates = raw_allowed + raw_frontend

        origins: List[str] = []
        for origin in candidates:
            if origin == "*":
                continue
            if origin not in origins:
                origins.append(origin)
        return origins

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
