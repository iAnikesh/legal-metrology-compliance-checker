"""Security and upload-validation API tests for scans and image retrieval."""

from __future__ import annotations

import io
import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import backend.app.models  # noqa: F401,E402
from backend.app.core.config import settings  # noqa: E402
from backend.app.core.permissions import UserRole  # noqa: E402
from backend.app.core.security import create_access_token, hash_password  # noqa: E402
from backend.app.database.connection import Base  # noqa: E402
from backend.app.database.session import get_db  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.models.product import Product  # noqa: E402
from backend.app.models.scan import Scan, ScanStatus  # noqa: E402
from backend.app.models.user import User  # noqa: E402


def _make_png_bytes(size: tuple[int, int] = (200, 160), color: tuple[int, int, int] = (240, 240, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def scan_api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "scan_security.db"
    upload_dir = tmp_path / "uploads"
    orig_dir = upload_dir / "originals"
    orig_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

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
    owner = User(
        id=str(uuid.uuid4()),
        email="owner_scan@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Scan Owner",
        role=UserRole.PUBLIC,
        is_active=True,
    )
    other_user = User(
        id=str(uuid.uuid4()),
        email="other_scan@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Other User",
        role=UserRole.PUBLIC,
        is_active=True,
    )
    admin_user = User(
        id=str(uuid.uuid4()),
        email="admin_scan@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Admin User",
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add_all([owner, other_user, admin_user])
    db.flush()

    secret_outside = tmp_path / "secret.txt"
    secret_outside.write_text("sensitive-outside-file")

    img_id = str(uuid.uuid4())
    valid_bytes = _make_png_bytes()
    (orig_dir / f"{img_id}.png").write_bytes(valid_bytes)

    product = Product(id=str(uuid.uuid4()), name="Sample Item", category="food", created_by=owner.id)
    db.add(product)
    db.flush()

    scan = Scan(
        id=str(uuid.uuid4()),
        product_id=product.id,
        user_id=owner.id,
        status=ScanStatus.COMPLETED,
        original_image_path=f"originals/{img_id}.png",
        extracted_data={
            "category": "food",
            "images": [
                {
                    "image_id": img_id,
                    "url": f"/api/v1/scans/x/images/{img_id}",
                    "relative_path": f"originals/{img_id}.png",
                },
                {
                    "image_id": "traversal-img",
                    "relative_path": "../secret.txt",
                },
            ],
        },
    )
    db.add(scan)
    db.commit()

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "upload_dir": upload_dir,
            "orig_dir": orig_dir,
            "scan_id": scan.id,
            "image_id": img_id,
            "image_bytes": valid_bytes,
            "owner_token": create_access_token(owner.id, extra_claims={"role": "PUBLIC"}),
            "other_token": create_access_token(other_user.id, extra_claims={"role": "PUBLIC"}),
            "admin_token": create_access_token(admin_user.id, extra_claims={"role": "ADMIN"}),
        }
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()


def test_secure_image_access_controls(scan_api_env) -> None:
    client: TestClient = scan_api_env["client"]
    scan_id: str = scan_api_env["scan_id"]
    image_id: str = scan_api_env["image_id"]

    # 1. Unauthorized (no token)
    assert client.get(f"/api/v1/scans/{scan_id}/images/{image_id}").status_code == 401

    # 2. Other PUBLIC user forbidden
    other_headers = {"Authorization": f"Bearer {scan_api_env['other_token']}"}
    assert client.get(f"/api/v1/scans/{scan_id}/images/{image_id}", headers=other_headers).status_code == 403

    # 3. Owner authorized
    owner_headers = {"Authorization": f"Bearer {scan_api_env['owner_token']}"}
    owner_resp = client.get(f"/api/v1/scans/{scan_id}/images/{image_id}", headers=owner_headers)
    assert owner_resp.status_code == 200
    assert owner_resp.content == scan_api_env["image_bytes"]

    # 4. Admin authorized
    admin_headers = {"Authorization": f"Bearer {scan_api_env['admin_token']}"}
    admin_resp = client.get(f"/api/v1/scans/{scan_id}/images/{image_id}", headers=admin_headers)
    assert admin_resp.status_code == 200
    assert admin_resp.content == scan_api_env["image_bytes"]

    # 5. Non-existent image_id must return 404 (no fallback to original_image_path)
    assert client.get(f"/api/v1/scans/{scan_id}/images/nonexistent-id", headers=owner_headers).status_code == 404

    # 6. Directory traversal via image_id and via stored relative_path must return 404
    assert client.get(f"/api/v1/scans/{scan_id}/images/..%2Fsecret.txt", headers=owner_headers).status_code == 404
    assert client.get(f"/api/v1/scans/{scan_id}/images/traversal-img", headers=owner_headers).status_code == 404


def test_upload_validation_and_partial_file_cleanup(scan_api_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client: TestClient = scan_api_env["client"]
    orig_dir: Path = scan_api_env["orig_dir"]
    owner_headers = {"Authorization": f"Bearer {scan_api_env['owner_token']}"}

    # Verify upload config endpoint matches backend settings
    cfg_resp = client.get("/api/v1/scans/config", headers=owner_headers)
    assert cfg_resp.status_code == 200
    cfg = cfg_resp.json()
    assert cfg["max_upload_size_mb"] == settings.MAX_UPLOAD_SIZE_MB
    assert cfg["max_upload_files"] == settings.MAX_UPLOAD_FILES

    before_files = set(p.name for p in orig_dir.iterdir())

    # 1. Oversized file rejected with 413
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 0)
    oversize_resp = client.post(
        "/api/v1/scans",
        headers=owner_headers,
        files=[("images", ("big.png", _make_png_bytes(), "image/png"))],
        data={"category": "food"},
    )
    assert oversize_resp.status_code == 413
    assert set(p.name for p in orig_dir.iterdir()) == before_files
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 10)

    # 2. Corrupt file disguised as .jpg rejected with 422
    corrupt_resp = client.post(
        "/api/v1/scans",
        headers=owner_headers,
        files=[("images", ("fake.jpg", b"not-a-real-image", "image/jpeg"))],
        data={"category": "food"},
    )
    assert corrupt_resp.status_code == 422
    assert set(p.name for p in orig_dir.iterdir()) == before_files

    # 3. Empty 0-byte file rejected with 422
    empty_resp = client.post(
        "/api/v1/scans",
        headers=owner_headers,
        files=[("images", ("empty.png", b"", "image/png"))],
        data={"category": "food"},
    )
    assert empty_resp.status_code == 422
    assert set(p.name for p in orig_dir.iterdir()) == before_files

    # 4. Partial batch failure (valid file #1 + corrupt file #2) cleans up file #1
    mixed_resp = client.post(
        "/api/v1/scans",
        headers=owner_headers,
        files=[
            ("images", ("good.png", _make_png_bytes(), "image/png")),
            ("images", ("bad.png", b"corrupt-bytes", "image/png")),
        ],
        data={"category": "food"},
    )
    assert mixed_resp.status_code == 422
    assert set(p.name for p in orig_dir.iterdir()) == before_files

    # 5. Excessive image count rejected with 422
    monkeypatch.setattr(settings, "MAX_UPLOAD_FILES", 2)
    too_many_resp = client.post(
        "/api/v1/scans",
        headers=owner_headers,
        files=[
            ("images", ("a.png", _make_png_bytes(), "image/png")),
            ("images", ("b.png", _make_png_bytes(), "image/png")),
            ("images", ("c.png", _make_png_bytes(), "image/png")),
        ],
        data={"category": "food"},
    )
    assert too_many_resp.status_code == 422
    assert set(p.name for p in orig_dir.iterdir()) == before_files
