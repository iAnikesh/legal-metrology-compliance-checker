"""Tests for CORS policy and auth / RBAC enforcement."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import backend.app.models  # noqa: F401,E402
from backend.app.core.config import Settings  # noqa: E402
from backend.app.database.connection import Base  # noqa: E402
from backend.app.database.session import get_db  # noqa: E402
from backend.app.main import app, create_application  # noqa: E402
import backend.app.main as main_mod  # noqa: E402


def test_cors_preflight_allows_configured_dev_origin_and_auth_headers() -> None:
    app = create_application()
    client = TestClient(app)

    resp = client.options(
        "/api/v1/scans",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert resp.headers.get("access-control-allow-credentials") == "true"
    allow_headers = (resp.headers.get("access-control-allow-headers") or "").lower()
    assert "authorization" in allow_headers
    assert "content-type" in allow_headers
    allow_methods = resp.headers.get("access-control-allow-methods") or ""
    assert "POST" in allow_methods
    assert "PATCH" in allow_methods

    disallowed = client.options(
        "/api/v1/scans",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") is None


def test_cors_production_url_and_no_wildcard_with_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    prod_settings = Settings(
        ENVIRONMENT="production",
        FRONTEND_URL="https://app.metrology.example.com",
        ALLOWED_ORIGINS="*,https://app.metrology.example.com",
    )
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.setattr(main_mod, "settings", prod_settings)

    assert "*" not in prod_settings.allowed_origins_list
    assert prod_settings.allowed_origins_list == ["https://app.metrology.example.com"]

    prod_app = create_application()
    client = TestClient(prod_app)

    allowed = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://app.metrology.example.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://app.metrology.example.com"
    assert allowed.headers.get("access-control-allow-credentials") == "true"

    # Production with FRONTEND_URL does not allow localhost by default
    localhost_preflight = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert localhost_preflight.headers.get("access-control-allow-origin") is None


def test_auth_registration_login_and_me_routes(tmp_path: Path) -> None:
    db_path = tmp_path / "auth.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    try:
        email = f"user-{uuid.uuid4().hex[:8]}@example.com"
        reg = client.post(
            "/api/v1/auth/register",
            json={"name": "Test User", "email": email, "password": "secret123"},
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        assert reg.json()["user"]["role"] == "PUBLIC"

        # Wrong password rejected
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "wrong-password"},
        )
        assert bad_login.status_code == 401

        # Valid JSON login + /me check
        ok_login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "secret123"},
        )
        assert ok_login.status_code == 200
        assert ok_login.json()["access_token"]

        assert client.get("/api/v1/auth/me").status_code == 401
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == email
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

