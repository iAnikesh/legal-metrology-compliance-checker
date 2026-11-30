"""Unit and rendering tests for backend.app.reports (PDF, DOCX, bounding-box annotations, edge cases)."""

from __future__ import annotations

import base64
import hashlib
import io
import re
import sys
import zlib
from pathlib import Path

from docx import Document
from PIL import Image

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.app.reports import (  # noqa: E402
    OFFICIAL_DISCLAIMER,
    BoundingBoxEvidence,
    ReportService,
    annotate_image,
    load_image_bytes,
    normalize_bounding_box,
    resolve_image_path,
)


def _create_sample_image(path: Path, size: tuple[int, int] = (400, 300), color: tuple[int, int, int] = (230, 235, 240)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color=color)
    img.save(path, format="JPEG")
    return path


def _extract_pdf_stream_text(pdf_bytes: bytes) -> str:
    """Decode ReportLab ASCII85/FlateDecode streams with stdlib to inspect rendered PDF text."""
    chunks: list[str] = [pdf_bytes.decode("latin-1", errors="ignore")]
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.DOTALL):
        raw = match.group(1).strip()
        decoded_bytes = None
        if raw.endswith(b"~>"):
            try:
                decoded_bytes = zlib.decompress(base64.a85decode(b"<~" + raw, adobe=True))
            except Exception:
                decoded_bytes = None
        if decoded_bytes is None:
            try:
                decoded_bytes = zlib.decompress(raw)
            except zlib.error:
                decoded_bytes = raw
        text_stream = decoded_bytes.decode("latin-1", errors="ignore")
        literals = re.findall(r"\((?:\\.|[^\\()])*\)", text_stream)
        if literals:
            joined = " ".join(lit[1:-1].replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\") for lit in literals)
            chunks.append(joined)
            chunks.append(joined.replace(" ", ""))
        chunks.append(text_stream)
    return "\n".join(chunks)


def _build_full_scan_payload(front_rel: str, back_rel: str) -> dict:
    return {
        "id": "scan-12345678-abcd-efgh",
        "product_id": "prod-001",
        "product_name": "Organic Oats Biscuits",
        "brand": "Harvest Mills",
        "category": "food",
        "barcode": "8901234567890",
        "created_at": "2026-11-30T10:15:00Z",
        "original_image_path": front_rel,
        "file_name": "front.jpg",
        "compliance_status": "NON_COMPLIANT",
        "extracted_data": {
            "category": "food",
            "product_name": "Organic Oats Biscuits",
            "images": [
                {
                    "image_id": "img-front",
                    "panel_type": "front",
                    "file_name": "front.jpg",
                    "relative_path": front_rel,
                },
                {
                    "image_id": "img-back",
                    "panel_type": "back",
                    "file_name": "back.jpg",
                    "relative_path": back_rel,
                },
            ],
            "extracted_fields": {
                "manufacturer_name": {
                    "field_name": "manufacturer_name",
                    "label": "Manufacturer Name",
                    "ai_value": "Harvest Mills Pvt Ltd",
                    "corrected_value": "Harvest Mills Foods Pvt. Ltd.",
                    "effective_value": "Harvest Mills Foods Pvt. Ltd.",
                    "confidence": 0.94,
                    "source_text": "Mfd by Harvest Mills Pvt Ltd",
                    "evidence": {"image_id": "img-back", "bounding_box": [20, 30, 260, 80]},
                    "status": "CORRECTED",
                },
                "manufacturer_address": {
                    "field_name": "manufacturer_address",
                    "label": "Manufacturer Address",
                    "ai_value": None,
                    "corrected_value": None,
                    "effective_value": None,
                    "confidence": None,
                    "source_text": None,
                    "evidence": None,
                    "status": "MISSING",
                },
                "generic_name": {
                    "field_name": "generic_name",
                    "label": "Generic Product Name",
                    "ai_value": "Oats Biscuits",
                    "effective_value": "Oats Biscuits",
                    "confidence": 0.92,
                    "source_text": "Oats Biscuits",
                    "evidence": {"image_id": "img-front", "bounding_box": [40, 40, 220, 95]},
                    "status": "EXTRACTED",
                },
                "net_quantity": {
                    "field_name": "net_quantity",
                    "label": "Net Quantity",
                    "ai_value": "200 g",
                    "effective_value": "200 g",
                    "confidence": 0.96,
                    "source_text": "Net Wt. 200g",
                    "evidence": {"image_id": "img-front", "bounding_box": [0.1, 0.5, 0.5, 0.7]},
                    "status": "EXTRACTED",
                },
                "manufacturing_date": {
                    "field_name": "manufacturing_date",
                    "label": "Manufacturing Date",
                    "ai_value": "11/2026",
                    "effective_value": "11/2026",
                    "confidence": 0.61,
                    "source_text": "PKD 11/2026",
                    "evidence": {"image_id": "img-back", "bounding_box": [30, 120, 190, 160]},
                    "status": "LOW_CONFIDENCE",
                },
                "mrp": {
                    "field_name": "mrp",
                    "label": "MRP",
                    "ai_value": "₹45.00",
                    "effective_value": "₹45.00",
                    "confidence": 0.98,
                    "source_text": "MRP ₹45.00 (incl. of all taxes)",
                    "evidence": {"image_id": "img-front", "bounding_box": [220, 210, 380, 270]},
                    "status": "EXTRACTED",
                },
                "consumer_care": {
                    "field_name": "consumer_care",
                    "label": "Consumer Care Details",
                    "ai_value": "care@harvestmills.in; 1800-111-222",
                    "effective_value": "care@harvestmills.in; 1800-111-222",
                    "confidence": 0.88,
                    "source_text": "Customer Care: care@harvestmills.in",
                    "evidence": None,
                    "status": "EXTRACTED",
                },
                "ingredients": {
                    "field_name": "ingredients",
                    "label": "Ingredients",
                    "ai_value": "Oats, Sugar, INS 102",
                    "effective_value": "Oats, Sugar, INS 102",
                    "confidence": 0.9,
                    "source_text": "Ingredients: Oats, Sugar, INS 102",
                    "evidence": None,
                    "status": "EXTRACTED",
                },
            },
        },
        "compliance_result": {
            "overall_status": "FAIL",
            "results": [
                {
                    "rule_id": "LM-NET-001",
                    "rule_number": "6(1)(c)",
                    "rule_description": "Net quantity must be clearly declared.",
                    "field": "net_quantity",
                    "status": "PASS",
                    "message": "Net quantity declared as 200 g.",
                    "confidence": 0.96,
                    "source_text": "Net Wt. 200g",
                    "evidence": {"image_id": "img-front", "bounding_box": [40, 150, 200, 210]},
                    "rule_version": "1.0",
                    "effective_date": "2011-04-01",
                    "regulatory_source": "Legal Metrology (Packaged Commodities) Rules, 2011",
                },
                {
                    "rule_id": "LM-MFR-001",
                    "rule_number": "6(1)(a)",
                    "rule_description": "Manufacturer complete address must be declared.",
                    "field": "manufacturer_address",
                    "status": "FAIL",
                    "message": "Manufacturer address is missing.",
                    "confidence": None,
                    "rule_version": "1.0",
                    "effective_date": "2011-04-01",
                    "regulatory_source": "Legal Metrology (Packaged Commodities) Rules, 2011",
                },
                {
                    "rule_id": "LM-PKD-001",
                    "rule_number": "6(1)(d)",
                    "rule_description": "Month and year of manufacture must be legible.",
                    "field": "manufacturing_date",
                    "status": "NEEDS_REVIEW",
                    "message": "OCR confidence below threshold (0.61).",
                    "confidence": 0.61,
                    "source_text": "PKD 11/2026",
                    "evidence": {"image_id": "img-back", "bounding_box": [30, 120, 190, 160]},
                    "rule_version": "1.1",
                    "effective_date": "2022-01-01",
                    "regulatory_source": "Legal Metrology (Packaged Commodities) Amendment Rules",
                },
            ],
            "ingredient_results": [
                {
                    "name": "Tartrazine",
                    "ins_number": "102",
                    "group": "B",
                    "india_status": "PERMITTED",
                    "eu_status": "REQUIRES_VERIFICATION",
                    "us_status": "PERMITTED",
                    "source": "FSSAI / EFSA / FDA",
                    "last_verified": "2026-10-01",
                }
            ],
        },
    }


def test_annotation_and_path_resolution_preserve_originals(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    img_path = _create_sample_image(upload_dir / "originals" / "panel.jpg", size=(320, 240))
    orig_hash = hashlib.sha256(img_path.read_bytes()).hexdigest()

    # Blocks traversal attempts while normalizing Windows relative paths
    assert resolve_image_path("../../etc/passwd", upload_dir=upload_dir) is None
    assert resolve_image_path(r"originals\panel.jpg", upload_dir=upload_dir) == img_path.resolve()

    raw_bytes = load_image_bytes(r"originals\panel.jpg", upload_dir=upload_dir)
    assert raw_bytes is not None

    with Image.open(io.BytesIO(raw_bytes)) as pil_img:
        boxes = [
            BoundingBoxEvidence(label="MRP", field="mrp", status="PASS", bounding_box=[20, 20, 120, 80]),
            BoundingBoxEvidence(label="Missing Addr", field="manufacturer_address", status="FAIL", bounding_box=[0.1, 0.6, 0.8, 0.9]),
        ]
        annotated = annotate_image(pil_img, boxes)
        assert annotated.size == pil_img.size
        assert annotated.tobytes() != pil_img.tobytes()

    # Polygon and normalized bounding box support
    assert normalize_bounding_box([[10, 10], [100, 10], [100, 50], [10, 50]], 320, 240) == (10, 10, 100, 50)
    assert normalize_bounding_box([0.25, 0.5, 0.75, 1.0], 400, 200) == (100, 100, 300, 199)
    assert hashlib.sha256(img_path.read_bytes()).hexdigest() == orig_hash


def test_pdf_and_docx_generation_from_scan_payload(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    front_path = _create_sample_image(upload_dir / "originals" / "front.jpg", size=(420, 300), color=(245, 245, 245))
    back_path = _create_sample_image(upload_dir / "originals" / "back.jpg", size=(420, 300), color=(225, 235, 245))
    front_hash = hashlib.sha256(front_path.read_bytes()).hexdigest()
    back_hash = hashlib.sha256(back_path.read_bytes()).hexdigest()

    scan_payload = _build_full_scan_payload("originals/front.jpg", "originals/back.jpg")
    service = ReportService(upload_dir=upload_dir)
    report_data = service.build_report_data(scan_payload, report_id="rep-001")

    assert report_data.header.report_id == "rep-001"
    assert report_data.product.product_name == "Organic Oats Biscuits"
    assert report_data.product.category == "food"
    assert report_data.compliance_summary.overall_status == "FAIL"
    assert report_data.compliance_summary.pass_count == 1
    assert report_data.compliance_summary.fail_count == 1
    assert report_data.compliance_summary.needs_review_count == 1
    assert len(report_data.evidence_images) == 2  # Multi-panel without primary duplication
    assert len(report_data.ingredient_screening) == 1
    assert any(d.field_key == "manufacturer_name" and d.status == "CORRECTED" for d in report_data.declarations)
    assert any(d.field_key == "mrp" and d.effective_value == "₹45.00" for d in report_data.declarations)

    pdf_out = tmp_path / "report.pdf"
    pdf_bytes = service.generate_pdf_from_data(report_data, output_path=pdf_out)
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"%%EOF" in pdf_bytes[-64:]
    assert pdf_out.read_bytes() == pdf_bytes

    pdf_text = _extract_pdf_stream_text(pdf_bytes)
    assert "Organic Oats Biscuits" in pdf_text
    assert "LM-MFR-001" in pdf_text
    assert "Tartrazine" in pdf_text
    assert "Rs. 45.00" in pdf_text
    assert "automated decision-support system" in pdf_text

    docx_out = tmp_path / "report.docx"
    docx_bytes = service.generate_docx_from_data(report_data, output_path=docx_out)
    assert docx_bytes[:2] == b"PK"
    assert docx_out.read_bytes() == docx_bytes

    doc = Document(io.BytesIO(docx_bytes))
    doc_text = "\n".join(p.text for p in doc.paragraphs)
    table_text = "\n".join(cell.text for t in doc.tables for row in t.rows for cell in row.cells)
    combined_docx_text = f"{doc_text}\n{table_text}"

    assert "Organic Oats Biscuits" in combined_docx_text
    assert "LM-MFR-001" in combined_docx_text
    assert "Tartrazine" in combined_docx_text
    assert "Rs." in combined_docx_text or "₹45.00" in combined_docx_text
    assert OFFICIAL_DISCLAIMER in combined_docx_text
    # Two panels x (original + annotated) = 4 inline images
    assert len(doc.inline_shapes) == 4

    assert hashlib.sha256(front_path.read_bytes()).hexdigest() == front_hash
    assert hashlib.sha256(back_path.read_bytes()).hexdigest() == back_hash


def test_long_names_empty_fields_and_multiple_rules_edge_cases(tmp_path: Path) -> None:
    service = ReportService(upload_dir=tmp_path / "uploads")

    # 1. Empty scan payload
    empty_scan = {"id": "empty-scan-01", "extracted_data": None, "compliance_result": None}
    empty_data = service.build_report_data(empty_scan)
    assert empty_data.product.product_name == "Unknown Product"
    assert len(empty_data.declarations) == 7
    assert empty_data.evidence_images == []
    assert service.generate_pdf_from_data(empty_data).startswith(b"%PDF-")
    assert Document(io.BytesIO(service.generate_docx_from_data(empty_data))).paragraphs

    # 2. Extremely long unbroken product name, XML control chars, multiple rule items
    long_name = ("SuperLongContinuousProductBrandIdentifier_" * 6) + "\x00\x07Test\u2014Edition"
    stress_scan = {
        "id": "stress-scan-02",
        "product_name": long_name,
        "extracted_data": {"extracted_fields": {"generic_name": long_name}},
        "compliance_result": {
            "overall_status": "NEEDS_REVIEW",
            "results": [
                {
                    "rule_id": f"LM-RULE-{i:03d}",
                    "rule_number": f"6({i})",
                    "rule_description": f"Rule verification check #{i} with extended regulatory citation wording.",
                    "status": ["PASS", "FAIL", "NEEDS_REVIEW"][i % 3],
                    "message": "Verification note " * 4,
                }
                for i in range(1, 16)
            ],
        },
    }
    stress_data = service.build_report_data(stress_scan)
    assert stress_data.compliance_summary.total_rules == 15
    assert stress_data.compliance_summary.pass_count == 5
    assert stress_data.compliance_summary.fail_count == 5
    assert stress_data.compliance_summary.needs_review_count == 5

    stress_pdf = service.generate_pdf_from_data(stress_data)
    stress_docx = service.generate_docx_from_data(stress_data)
    assert stress_pdf.startswith(b"%PDF-")
    assert len(stress_docx) > 5000
    assert Document(io.BytesIO(stress_docx)).tables
