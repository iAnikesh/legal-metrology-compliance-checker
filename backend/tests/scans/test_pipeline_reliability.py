"""End-to-end pipeline reliability, deduplication, quarantine, and failure-handling tests."""

from __future__ import annotations

import io
import sys
import uuid
from pathlib import Path

import cv2
from fastapi.testclient import TestClient
import numpy as np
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
from backend.app.models.product import Product, ProductStatusEnum  # noqa: E402
from backend.app.models.review import ApprovalStatus, DatasetSample, QuarantineStatus  # noqa: E402
from backend.app.models.scan import Scan  # noqa: E402
from backend.app.models.user import User  # noqa: E402


def _render_label_png(lines: list[str], blurry: bool = False) -> bytes:
    img = np.full((380, 900, 3), 255, dtype=np.uint8)
    for idx, line in enumerate(lines):
        y = 75 + idx * 72
        cv2.putText(img, line, (30, y), cv2.FONT_HERSHEY_SIMPLEX, 1.05, (0, 0, 0), 3)
    if blurry:
        img = cv2.GaussianBlur(img, (29, 29), 9.0)
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def pipeline_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "pipeline.db"
    upload_dir = tmp_path / "uploads"
    (upload_dir / "originals").mkdir(parents=True, exist_ok=True)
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
    inspector = User(
        id=str(uuid.uuid4()),
        email="inspector_pipe@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Pipeline Inspector",
        role=UserRole.INSPECTOR,
        is_active=True,
    )
    db.add(inspector)
    db.commit()

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "db_factory": TestingSessionLocal,
            "headers": {
                "Authorization": f"Bearer {create_access_token(inspector.id, extra_claims={'role': 'INSPECTOR'})}"
            },
        }
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()


def test_end_to_end_pipeline_dedup_quarantine_and_auth_image(pipeline_env) -> None:
    client: TestClient = pipeline_env["client"]
    headers = pipeline_env["headers"]
    db_factory = pipeline_env["db_factory"]

    label_png = _render_label_png([
        "Example Foods Biscuits",
        "Net Weight 100 g",
        "MRP Rs. 40.00",
        "Mfd by Example Foods",
    ])

    # 1. Submit full end-to-end scan
    resp1 = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[("images", ("front.png", label_png, "image/png"))],
        data={"category": "food", "product_name": "Oats Biscuit", "brand": "Harvest"},
    )
    assert resp1.status_code == 201
    scan_id_1 = resp1.json()["scan_id"]
    product_id_1 = resp1.json()["product_id"]

    detail1 = client.get(f"/api/v1/scans/{scan_id_1}", headers=headers)
    assert detail1.status_code == 200
    body1 = detail1.json()
    assert body1["status"] == "COMPLETED"
    assert body1["current_stage"] == "COMPLETED"
    assert body1["quality"]["overall_status"] == "ACCEPTABLE"
    assert body1["dataset_status"] == "QUARANTINE"
    assert body1["overall_status"] in {"PASS", "FAIL", "NEEDS_REVIEW"}
    assert len(body1["images"]) == 1
    assert len(body1["compliance_results"]) > 0

    # Image URL returned by detail endpoint succeeds with Authorization header
    img_url = body1["images"][0]["url"]
    img_resp = client.get(img_url, headers=headers)
    assert img_resp.status_code == 200
    assert img_resp.content == label_png

    # Verify DB quarantine & NEW product status
    with db_factory() as db:
        product = db.query(Product).filter(Product.id == product_id_1).first()
        sample = db.query(DatasetSample).filter(DatasetSample.scan_id == scan_id_1).first()
        assert product is not None
        assert product.status == ProductStatusEnum.NEW
        assert sample is not None
        assert sample.quarantine_status == QuarantineStatus.QUARANTINED
        assert sample.approval_status == ApprovalStatus.PENDING

    # 2. Re-submit with same image / case-insensitive brand+name -> reuses existing product_id
    resp2 = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[("images", ("front_copy.png", label_png, "image/png"))],
        data={"category": "food", "product_name": "oats biscuit", "brand": "HARVEST"},
    )
    assert resp2.status_code == 201
    assert resp2.json()["product_id"] == product_id_1


def test_poor_quality_gate_override_and_no_false_pass_on_empty_ocr(pipeline_env) -> None:
    client: TestClient = pipeline_env["client"]
    headers = pipeline_env["headers"]
    db_factory = pipeline_env["db_factory"]

    blurry_png = _render_label_png(["Net Weight 100 g", "MRP Rs. 40.00"], blurry=True)

    # 1. POOR image without override -> FAILED_QUALITY, preserved scan record, not PASS
    blocked = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[("images", ("blur.png", blurry_png, "image/png"))],
        data={"category": "food", "allow_poor_quality": "false"},
    )
    assert blocked.status_code == 201
    blocked_id = blocked.json()["scan_id"]

    blocked_detail = client.get(f"/api/v1/scans/{blocked_id}", headers=headers).json()
    assert blocked_detail["status"] == "FAILED_QUALITY"
    assert blocked_detail["current_stage"] == "FAILED_QUALITY"
    assert blocked_detail["overall_status"] != "PASS"
    assert blocked_detail["error_message"]
    assert blocked_detail["quality"]["overall_status"] == "POOR"
    assert len(blocked_detail["images"]) == 1

    # 2. Explicit POOR override runs OCR and finishes without crashing
    override_resp = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[("images", ("blur.png", blurry_png, "image/png"))],
        data={"category": "food", "allow_poor_quality": "true"},
    )
    assert override_resp.status_code == 201
    override_id = override_resp.json()["scan_id"]
    override_detail = client.get(f"/api/v1/scans/{override_id}", headers=headers).json()
    assert override_detail["status"] == "COMPLETED"
    assert override_detail["quality"]["overall_status"] == "POOR"
    assert override_detail["overall_status"] != "PASS"

    # 3. Blank image with override (0 OCR text -> extraction_source == "none") never yields false PASS
    blank_buf = io.BytesIO()
    Image.new("RGB", (300, 200), color=(255, 255, 255)).save(blank_buf, format="PNG")
    blank_resp = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[("images", ("blank.png", blank_buf.getvalue(), "image/png"))],
        data={"category": "food", "allow_poor_quality": "true"},
    )
    assert blank_resp.status_code == 201
    blank_id = blank_resp.json()["scan_id"]
    blank_detail = client.get(f"/api/v1/scans/{blank_id}", headers=headers).json()
    assert blank_detail["overall_status"] in {"FAIL", "NEEDS_REVIEW"}

    with db_factory() as db:
        scan_row = db.query(Scan).filter(Scan.id == blocked_id).first()
        assert scan_row is not None


def test_mixed_and_all_rejected_quality_in_api_plus_manual_corrections(pipeline_env) -> None:
    client: TestClient = pipeline_env["client"]
    headers = pipeline_env["headers"]

    # Valid PNG by header/bytes, but 16x16 fails QualityService minimum dimension gate (32x32)
    tiny_buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=(120, 140, 160)).save(tiny_buf, format="PNG")
    tiny_png = tiny_buf.getvalue()

    # 1. All images rejected by quality check -> FAILED_QUALITY, preserved scan record
    all_rej_resp = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[("images", ("tiny.png", tiny_png, "image/png"))],
        data={"category": "food", "allow_poor_quality": "true"},
    )
    assert all_rej_resp.status_code == 201
    all_rej_detail = client.get(f"/api/v1/scans/{all_rej_resp.json()['scan_id']}", headers=headers).json()
    assert all_rej_detail["status"] == "FAILED_QUALITY"
    assert all_rej_detail["quality"]["overall_status"] == "REJECTED"
    assert all_rej_detail["overall_status"] != "PASS"

    # 2. Mixed batch (1 acceptable + 1 tiny rejected) -> processes acceptable, preserves rejected metadata
    ok_png = _render_label_png([
        "Brand Biscuits",
        "Net Weight 250 g",
        "MRP Rs. 60.00",
    ])
    mixed_resp = client.post(
        "/api/v1/scans",
        headers=headers,
        files=[
            ("images", ("ok.png", ok_png, "image/png")),
            ("images", ("tiny.png", tiny_png, "image/png")),
        ],
        data={"category": "food"},
    )
    assert mixed_resp.status_code == 201
    mixed_id = mixed_resp.json()["scan_id"]
    mixed_detail = client.get(f"/api/v1/scans/{mixed_id}", headers=headers).json()
    assert mixed_detail["status"] == "COMPLETED"
    q_statuses = [q["quality_status"] for q in mixed_detail["quality"]["images"]]
    assert q_statuses == ["ACCEPTABLE", "REJECTED"]

    # 3. Manual correction preserves AI prediction separately and updates compliance
    before_mrp_ai = mixed_detail["extracted_fields"]["mrp"]["ai_value"]
    patch_resp = client.patch(
        f"/api/v1/scans/{mixed_id}/extraction",
        headers=headers,
        json={"fields": {"mrp": "65.00", "manufacturer_address": "123 Industrial Estate, Pune"}},
    )
    assert patch_resp.status_code == 200
    after_detail = client.get(f"/api/v1/scans/{mixed_id}", headers=headers).json()
    assert after_detail["extracted_fields"]["mrp"]["ai_value"] == before_mrp_ai
    assert after_detail["extracted_fields"]["mrp"]["corrected_value"] == "65.00"
    assert after_detail["extracted_fields"]["mrp"]["status"] == "CORRECTED"

