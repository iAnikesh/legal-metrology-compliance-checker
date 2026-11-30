"""
FoodScan Backend — FastAPI Application Entry Point
"""
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.config import settings
import backend.app.database.connection as _db_conn
from backend.app.api import auth, scans, products, review, dashboard, rules, reports

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan — startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting FoodScan Backend v%s", settings.APP_VERSION)

    # Import all models so SQLAlchemy can discover them before create_all
    import backend.app.models  # noqa: F401

    _db_conn.Base.metadata.create_all(bind=_db_conn.engine)
    logger.info("Database tables verified/created")

    # Create default admin user if not present
    _ensure_admin()

    # Warm up VisionService (PaddleOCR) once at startup where practical
    try:
        from backend.app.vision import get_vision_service

        get_vision_service().initialize()
    except Exception as exc:
        logger.warning("VisionService startup warmup skipped: %s", exc)

    yield  # application is running

    # Shutdown
    logger.info("Shutting down FoodScan Backend")


def _ensure_admin():
    import backend.app.database.session as _sess
    from backend.app.models.user import User
    from backend.app.core.security import hash_password
    from backend.app.core.permissions import UserRole
    import uuid

    db = _sess.SessionLocal()
    try:
        admin = db.query(User).filter(User.email == settings.ADMIN_EMAIL).first()
        if not admin:
            admin = User(
                id=str(uuid.uuid4()),
                email=settings.ADMIN_EMAIL,
                hashed_password=hash_password(settings.ADMIN_PASSWORD),
                full_name="System Administrator",
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            logger.info("Default admin user created: %s", settings.ADMIN_EMAIL)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------

def create_application() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "FoodScan Backend API — authentication, product repository, "
            "scan orchestration, review workflow and dashboard."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ------------------------------------------------------------------ CORS
    cors_origins = settings.allowed_origins_list
    if "*" in settings.ALLOWED_ORIGINS or "*" in settings.FRONTEND_URL:
        logger.warning(
            "Ignoring wildcard '*' CORS origin because credentials are enabled."
        )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With"],
        expose_headers=["Content-Disposition"],
    )

    # ----------------------------------------------------- Exception handlers

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=jsonable_encoder({
                "detail": "Request validation failed",
                "errors": exc.errors(),
            }),
    )

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(
        request: Request, exc: SQLAlchemyError
    ) -> JSONResponse:
        logger.error("Database error: %s", exc, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "A database error occurred"},
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error("Unhandled error: %s", exc, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred"},
        )

    # ---------------------------------------------------------- Health check

    @app.get("/health", tags=["Health"], summary="Health check")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
        }

    # ------------------------------------------------------------ API routes
    API_PREFIX = "/api/v1"
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(scans.router, prefix=API_PREFIX)
    app.include_router(products.router, prefix=API_PREFIX)
    app.include_router(review.router, prefix=API_PREFIX)
    app.include_router(review.queue_router, prefix=API_PREFIX)
    app.include_router(dashboard.router, prefix=API_PREFIX)
    app.include_router(rules.router, prefix=API_PREFIX)
    app.include_router(reports.router, prefix=API_PREFIX)

    return app


app = create_application()
