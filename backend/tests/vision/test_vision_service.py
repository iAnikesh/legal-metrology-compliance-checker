"""End-to-end tests for VisionService including real PaddleOCR extraction."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.app.vision import (  # noqa: E402
    QUALITY_ACCEPTABLE,
    QUALITY_POOR,
    QUALITY_REJECTED,
    VisionService,
)


def _generate_label(path: Path, lines: list[str], fmt: str = "PNG") -> Path:
    img = np.full((360, 860, 3), 255, dtype=np.uint8)
    for idx, line in enumerate(lines):
        y = 75 + idx * 75
        cv2.putText(
            img,
            line,
            (35, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.1,
            (0, 0, 0),
            3,
        )
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    Image.fromarray(rgb).save(path, format=fmt)
    return path


def test_vision_service_end_to_end_with_real_paddleocr(tmp_path: Path) -> None:
    front_path = _generate_label(
        tmp_path / "front_panel.jpg",
        ["Example Foods Biscuits", "Net Weight 100 g", "MRP Rs. 40.00"],
        fmt="JPEG",
    )
    back_path = _generate_label(
        tmp_path / "back_panel.png",
        ["Manufactured by ABC Foods", "PKD 10/2026", "Ingredients: Wheat Flour"],
        fmt="PNG",
    )
    blank_path = tmp_path / "blank_panel.webp"
    Image.new("RGB", (400, 300), color=(255, 255, 255)).save(blank_path, format="WEBP")

    sharp_img = cv2.imread(str(front_path))
    blurry_path = tmp_path / "blurry_panel.png"
    cv2.imwrite(str(blurry_path), cv2.GaussianBlur(sharp_img, (21, 21), 7.0))

    invalid_path = tmp_path / "corrupt.jpg"
    invalid_path.write_bytes(b"corrupted")

    front_hash_before = hashlib.sha256(front_path.read_bytes()).hexdigest()
    back_hash_before = hashlib.sha256(back_path.read_bytes()).hexdigest()

    service = VisionService()
    assert service.initialize() is True

    # 1. Quality checks
    front_q = service.assess_quality(front_path)
    blurry_q = service.assess_quality(blurry_path)
    blank_q = service.assess_quality(blank_path)
    invalid_q = service.assess_quality(invalid_path)

    assert front_q["quality_status"] == QUALITY_ACCEPTABLE
    assert front_q["warning_message"] is None
    assert blurry_q["quality_status"] == QUALITY_POOR
    assert blurry_q["warning_message"] is not None
    assert blank_q["quality_status"] == QUALITY_POOR
    assert invalid_q["quality_status"] == QUALITY_REJECTED

    # 2. Multi-panel OCR extraction (clear + blank + invalid)
    ocr_res = service.extract_text([front_path, back_path, blank_path, invalid_path])
    assert ocr_res["engine"] == "paddleocr"
    assert ocr_res["status"] == "PARTIAL"
    assert len(ocr_res["images"]) == 4

    front_ocr, back_ocr, blank_ocr, invalid_ocr = ocr_res["images"]

    assert front_ocr["status"] == "SUCCESS"
    assert "40" in front_ocr["raw_text"]
    assert "100" in front_ocr["raw_text"]
    assert len(front_ocr["lines"]) >= 2
    for line in front_ocr["lines"]:
        assert 0.0 <= line["confidence"] <= 1.0
        x1, y1, x2, y2 = line["bounding_box"]
        assert 0 <= x1 < x2 <= 860
        assert 0 <= y1 < y2 <= 360

    assert back_ocr["status"] == "SUCCESS"
    assert "ABC" in back_ocr["raw_text"] or "Foods" in back_ocr["raw_text"]
    assert "10/2026" in back_ocr["raw_text"]

    assert blank_ocr["status"] == "SUCCESS"
    assert blank_ocr["raw_text"] == ""
    assert blank_ocr["lines"] == []

    assert invalid_ocr["status"] == "FAILED"
    assert invalid_ocr["raw_text"] == ""
    assert invalid_ocr["lines"] == []
    assert invalid_ocr["error"] is not None

    # 3. Original images must remain completely unmodified
    assert hashlib.sha256(front_path.read_bytes()).hexdigest() == front_hash_before
    assert hashlib.sha256(back_path.read_bytes()).hexdigest() == back_hash_before


def test_process_images_keeps_matching_image_ids(tmp_path: Path) -> None:
    panel = _generate_label(tmp_path / "panel.png", ["MRP Rs. 40"], fmt="PNG")
    service = VisionService()
    combined = service.process_images([panel])

    quality_img = combined["quality"]["images"][0]
    ocr_img = combined["ocr"]["images"][0]

    assert quality_img["image_id"] == ocr_img["image_id"]
    assert quality_img["quality_status"] == QUALITY_ACCEPTABLE
    assert "MRP" in ocr_img["raw_text"]


def test_quality_gating_for_acceptable_poor_and_rejected_images(tmp_path: Path) -> None:
    acceptable = _generate_label(tmp_path / "acceptable.png", ["MRP Rs. 40", "Net Weight 100 g"], fmt="PNG")
    sharp_bgr = cv2.imread(str(acceptable))
    blurry = tmp_path / "blurry.png"
    cv2.imwrite(str(blurry), cv2.GaussianBlur(sharp_bgr, (25, 25), 9.0))
    corrupt = tmp_path / "rejected.jpg"
    corrupt.write_bytes(b"corrupted-not-an-image")

    service = VisionService()
    assert service.initialize() is True

    # 1. POOR image skipped without explicit override
    with patch.object(service.ocr_service, "extract_text", wraps=service.ocr_service.extract_text) as spy_ocr:
        poor_res = service.process_images([{"image_id": "poor-1", "image_path": blurry}], allow_poor=False)
        assert spy_ocr.call_count == 0
        assert poor_res["quality"]["images"][0]["quality_status"] == QUALITY_POOR
        assert poor_res["quality"]["images"][0]["warning_message"]
        assert poor_res["ocr"]["status"] == "FAILED"
        assert poor_res["ocr"]["images"][0]["image_id"] == "poor-1"
        assert poor_res["ocr"]["images"][0]["status"] == "SKIPPED"

    # 2. POOR image runs OCR when explicit override is enabled
    with patch.object(service.ocr_service, "extract_text", wraps=service.ocr_service.extract_text) as spy_ocr:
        override_res = service.process_images([{"image_id": "poor-1", "image_path": blurry}], allow_poor=True)
        assert spy_ocr.call_count == 1
        assert override_res["quality"]["images"][0]["quality_status"] == QUALITY_POOR
        assert override_res["quality"]["images"][0]["warning_message"]
        assert override_res["ocr"]["images"][0]["image_id"] == "poor-1"
        assert override_res["ocr"]["images"][0]["status"] == "SUCCESS"

    # 3. REJECTED image never runs OCR, even with override enabled
    with patch.object(service.ocr_service, "extract_text", wraps=service.ocr_service.extract_text) as spy_ocr:
        all_rejected = service.process_images([{"image_id": "rej-1", "image_path": corrupt}], allow_poor=True)
        assert spy_ocr.call_count == 0
        assert all_rejected["quality"]["overall_status"] == QUALITY_REJECTED
        assert all_rejected["ocr"]["status"] == "FAILED"
        assert all_rejected["ocr"]["images"][0]["status"] == "FAILED"
        assert VisionService.filter_valid_ocr_results(all_rejected["ocr"])["images"] == []

    # 4. Mixed batch: acceptable runs OCR; poor/rejected skipped/failed; IDs preserved
    batch_inputs = [
        {"image_id": "id-ok", "image_path": acceptable},
        {"image_id": "id-poor", "image_path": blurry},
        {"image_id": "id-rej", "image_path": corrupt},
    ]
    with patch.object(service.ocr_service, "extract_text", wraps=service.ocr_service.extract_text) as spy_ocr:
        mixed = service.process_images(batch_inputs, allow_poor=False)
        assert spy_ocr.call_count == 1
        passed_to_ocr = spy_ocr.call_args[0][0]
        assert [item["image_id"] for item in passed_to_ocr] == ["id-ok"]

    assert [q["image_id"] for q in mixed["quality"]["images"]] == ["id-ok", "id-poor", "id-rej"]
    assert [q["quality_status"] for q in mixed["quality"]["images"]] == [
        QUALITY_ACCEPTABLE,
        QUALITY_POOR,
        QUALITY_REJECTED,
    ]
    assert [o["image_id"] for o in mixed["ocr"]["images"]] == ["id-ok", "id-poor", "id-rej"]
    assert [o["status"] for o in mixed["ocr"]["images"]] == ["SUCCESS", "SKIPPED", "FAILED"]
    assert mixed["ocr"]["status"] == "PARTIAL"

    valid_only = VisionService.filter_valid_ocr_results(mixed["ocr"])
    assert [o["image_id"] for o in valid_only["images"]] == ["id-ok"]
