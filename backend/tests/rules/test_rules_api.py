"""API tests for /api/v1/rules read, create, update, and approve endpoints."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import backend.app.models  # noqa: F401,E402
from backend.app.api import rules as rules_api  # noqa: E402
from backend.app.core.permissions import UserRole  # noqa: E402
from backend.app.core.security import create_access_token, hash_password  # noqa: E402
from backend.app.database.connection import Base  # noqa: E402
from backend.app.database.session import get_db  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.models.user import User  # noqa: E402
from backend.app.rules import rule_loader  # noqa: E402


@pytest.fixture()
def rules_api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "rules_api.db"
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)

    sample_rule = {
        "id": "LM-MRP-002",
        "rule_number": "6(1)",
        "description": "Retail sale price must be declared.",
        "category": ["food", "pan_masala"],
        "field": "mrp",
        "validation": {"type": "field_present", "required": True},
        "effective_from": "2026-02-01",
        "effective_to": None,
        "source": {"name": "Legal Metrology Rules, 2011", "url": ""},
        "approval": {"status": "pending", "approved_by": None},
        "version": "2.0",
    }
    (rules_dir / "LM-MRP-002.yaml").write_text(
        yaml.safe_dump(sample_rule, sort_keys=False),
        encoding="utf-8",
    )

    monkeypatch.setattr(rule_loader, "_DEFAULT_RULES_DIR", rules_dir)
    monkeypatch.setattr(rules_api, "_DEFAULT_RULES_DIR", rules_dir)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db

    db = TestingSessionLocal()
    public_user = User(
        id=str(uuid.uuid4()),
        email="public_rules@example.com",
        hashed_password=hash_password("pw"),
        full_name="Public User",
        role=UserRole.PUBLIC,
        is_active=True,
    )
    admin_user = User(
        id=str(uuid.uuid4()),
        email="admin_rules@example.com",
        hashed_password=hash_password("pw"),
        full_name="Admin User",
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add_all([public_user, admin_user])
    db.commit()

    yield {
        "client": TestClient(app),
        "rules_dir": rules_dir,
        "public_token": create_access_token(public_user.id, extra_claims={"role": public_user.role.value}),
        "admin_token": create_access_token(admin_user.id, extra_claims={"role": admin_user.role.value}),
    }

    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def test_public_user_can_read_rules_but_cannot_modify(rules_api_env) -> None:
    client: TestClient = rules_api_env["client"]
    pub_headers = {"Authorization": f"Bearer {rules_api_env['public_token']}"}

    list_resp = client.get("/api/v1/rules", headers=pub_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["rule_id"] == "LM-MRP-002"

    get_resp = client.get("/api/v1/rules/LM-MRP-002", headers=pub_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["approval_status"] == "PENDING"

    assert client.post(
        "/api/v1/rules",
        headers=pub_headers,
        json={"rule_number": "9(1)", "description": "Test draft"},
    ).status_code == 403
    assert client.put(
        "/api/v1/rules/LM-MRP-002",
        headers=pub_headers,
        json={"description": "Tamper"},
    ).status_code == 403
    assert client.post("/api/v1/rules/LM-MRP-002/approve", headers=pub_headers).status_code == 403


def test_admin_can_create_update_and_approve_rules(rules_api_env) -> None:
    client: TestClient = rules_api_env["client"]
    rules_dir: Path = rules_api_env["rules_dir"]
    admin_headers = {"Authorization": f"Bearer {rules_api_env['admin_token']}"}

    # Update existing rule and verify evaluation fields are preserved
    put_resp = client.put(
        "/api/v1/rules/LM-MRP-002",
        headers=admin_headers,
        json={
            "description": "Updated retail sale price declaration.",
            "category": "food, beverage",
        },
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert updated["description"] == "Updated retail sale price declaration."
    assert updated["category"] == "food, beverage"

    persisted = yaml.safe_load((rules_dir / "LM-MRP-002.yaml").read_text(encoding="utf-8"))
    assert persisted["field"] == "mrp"
    assert persisted["validation"] == {"type": "field_present", "required": True}

    # Approve existing rule
    approve_resp = client.post("/api/v1/rules/LM-MRP-002/approve", headers=admin_headers)
    assert approve_resp.status_code == 200
    assert approve_resp.json()["approval_status"] == "APPROVED"

    # Create a new pending draft
    create_resp = client.post(
        "/api/v1/rules",
        headers=admin_headers,
        json={
            "rule_number": "10(1)",
            "description": "Country of origin must be declared.",
            "category": "food",
            "effective_date": "2026-05-01",
            "source": "LM Rules 2011",
        },
    )
    assert create_resp.status_code == 201
    draft = create_resp.json()
    assert draft["rule_id"].startswith("LM-DRAFT-")
    assert draft["approval_status"] == "PENDING"
    assert (rules_dir / f"{draft['rule_id']}.yaml").exists()

    # Unknown rule returns 404
    assert client.post("/api/v1/rules/DOES-NOT-EXIST/approve", headers=admin_headers).status_code == 404
