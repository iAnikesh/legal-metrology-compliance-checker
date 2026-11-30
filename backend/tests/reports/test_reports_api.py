"""API integration tests for /api/v1/reports endpoints (PDF/DOCX downloads & authz)."""

from __future__ import annotations

import io
import sys
import uuid
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure repo root is importable when pytest runs from backend/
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
from backend.app.models.review import AuditLog  # noqa: E402
from backend.app.models.scan import ComplianceStatus, Scan, ScanStatus  # noqa: E402
from backend.app.models.user import User  # noqa: E402


@pytest.fixture()
def report_api_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_reports.db"
    upload_dir = tmp_path / "uploads"
    orig_dir = upload_dir / "originals"
    orig_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

    img_file = orig_dir / "panel.jpg"
    Image.new("RGB", (320, 240), color=(235, 240, 245)).save(img_file, format="JPEG")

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
        email="owner@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Owner User",
        role=UserRole.PUBLIC,
        is_active=True,
    )
    other_user = User(
        id=str(uuid.uuid4()),
        email="other@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Other Public User",
        role=UserRole.PUBLIC,
        is_active=True,
    )
    inspector = User(
        id=str(uuid.uuid4()),
        email="inspector@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Inspector User",
        role=UserRole.INSPECTOR,
        is_active=True,
    )
    reviewer = User(
        id=str(uuid.uuid4()),
        email="reviewer@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Reviewer User",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    admin = User(
        id=str(uuid.uuid4()),
        email="admin@example.com",
        hashed_password=hash_password("pass1234"),
        full_name="Admin User",
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add_all([owner, other_user, inspector, reviewer, admin])
    db.flush()

    product = Product(
        id=str(uuid.uuid4()),
        name="Test Spiced Chips",
        brand="SnackCo",
        category="food",
        barcode="8909876543210",
        created_by=owner.id,
    )
    db.add(product)
    db.flush()

    scan = Scan(
        id=str(uuid.uuid4()),
        product_id=product.id,
        user_id=owner.id,
        status=ScanStatus.COMPLETED,
        original_image_path="originals/panel.jpg",
        file_name="panel.jpg",
        compliance_status=ComplianceStatus.NON_COMPLIANT,
        violation_count=1,
        extracted_data={
            "category": "food",
            "product_name": "Test Spiced Chips",
            "images": [
                {
                    "image_id": "img-1",
                    "panel_type": "front",
                    "file_name": "panel.jpg",
                    "relative_path": "originals/panel.jpg",
                }
            ],
            "extracted_fields": {
                "generic_name": {
                    "field_name": "generic_name",
                    "ai_value": "Spiced Potato Chips",
                    "effective_value": "Spiced Potato Chips",
                    "confidence": 0.95,
                    "evidence": {"image_id": "img-1", "bounding_box": [20, 20, 200, 90]},
                    "status": "EXTRACTED",
                },
                "mrp": {
                    "field_name": "mrp",
                    "ai_value": None,
                    "effective_value": None,
                    "status": "MISSING",
                },
            },
        },
        compliance_result={
            "overall_status": "FAIL",
            "results": [
                {
                    "rule_id": "LM-MRP-001",
                    "rule_number": "6(1)(e)",
                    "rule_description": "MRP must be declared on retail packages.",
                    "field": "mrp",
                    "status": "FAIL",
                    "message": "MRP is missing.",
                    "rule_version": "1.0",
                    "effective_date": "2011-04-01",
                    "regulatory_source": "Legal Metrology (Packaged Commodities) Rules, 2011",
                }
            ],
            "ingredient_results": [],
        },
    )
    db.add(scan)
    db.commit()

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "db_factory": TestingSessionLocal,
            "scan_id": scan.id,
            "owner_token": create_access_token(owner.id, extra_claims={"role": owner.role.value}),
            "other_token": create_access_token(other_user.id, extra_claims={"role": other_user.role.value}),
            "inspector_token": create_access_token(inspector.id, extra_claims={"role": inspector.role.value}),
            "reviewer_token": create_access_token(reviewer.id, extra_claims={"role": reviewer.role.value}),
            "admin_token": create_access_token(admin.id, extra_claims={"role": admin.role.value}),
        }
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()


def test_report_endpoints_auth_and_missing_scan(report_api_env) -> None:
    client: TestClient = report_api_env["client"]
    scan_id: str = report_api_env["scan_id"]

    # Unauthenticated requests fail with 401
    assert client.post(f"/api/v1/reports/{scan_id}/pdf").status_code == 401
    assert client.post(f"/api/v1/reports/{scan_id}/docx").status_code == 401

    # Different PUBLIC user cannot download another user's report
    other_headers = {"Authorization": f"Bearer {report_api_env['other_token']}"}
    assert client.post(f"/api/v1/reports/{scan_id}/pdf", headers=other_headers).status_code == 403
    assert client.post(f"/api/v1/reports/{scan_id}/docx", headers=other_headers).status_code == 403

    # Missing scan returns 404
    inspector_headers = {"Authorization": f"Bearer {report_api_env['inspector_token']}"}
    assert client.post("/api/v1/reports/nonexistent-scan-id/pdf", headers=inspector_headers).status_code == 404
    assert client.post("/api/v1/reports/nonexistent-scan-id/docx", headers=inspector_headers).status_code == 404


def test_report_pdf_and_docx_downloads_and_audit(report_api_env) -> None:
    client: TestClient = report_api_env["client"]
    scan_id: str = report_api_env["scan_id"]
    owner_headers = {"Authorization": f"Bearer {report_api_env['owner_token']}"}
    inspector_headers = {"Authorization": f"Bearer {report_api_env['inspector_token']}"}

    # Owner downloads PDF
    pdf_resp = client.post(f"/api/v1/reports/{scan_id}/pdf", headers=owner_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert f"legal-metrology-report-{scan_id[:8]}.pdf" in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF-")

    # Inspector downloads DOCX for owner's scan
    docx_resp = client.post(f"/api/v1/reports/{scan_id}/docx", headers=inspector_headers)
    assert docx_resp.status_code == 200
    assert "wordprocessingml.document" in docx_resp.headers["content-type"]
    assert f"legal-metrology-report-{scan_id[:8]}.docx" in docx_resp.headers["content-disposition"]
    assert docx_resp.content[:2] == b"PK"

    doc = Document(io.BytesIO(docx_resp.content))
    full_text = "\n".join(
        [p.text for p in doc.paragraphs]
        + [c.text for t in doc.tables for row in t.rows for c in row.cells]
    )
    assert "Test Spiced Chips" in full_text
    assert "LM-MRP-001" in full_text
    assert "MRP is missing." in full_text
    assert len(doc.inline_shapes) == 2

    # Reviewer and Admin can also generate reports for the scan
    reviewer_headers = {"Authorization": f"Bearer {report_api_env['reviewer_token']}"}
    admin_headers = {"Authorization": f"Bearer {report_api_env['admin_token']}"}
    rev_pdf = client.post(f"/api/v1/reports/{scan_id}/pdf", headers=reviewer_headers)
    adm_docx = client.post(f"/api/v1/reports/{scan_id}/docx", headers=admin_headers)
    assert rev_pdf.status_code == 200 and rev_pdf.content.startswith(b"%PDF-")
    assert adm_docx.status_code == 200 and adm_docx.content[:2] == b"PK"

    # Audit events recorded
    with report_api_env["db_factory"]() as db:
        actions = {row.action for row in db.query(AuditLog).filter(AuditLog.resource_id == scan_id).all()}
    assert "report.generated_pdf" in actions
    assert "report.generated_docx" in actions
