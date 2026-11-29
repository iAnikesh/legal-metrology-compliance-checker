"""End-to-end tests for VisionService including real PaddleOCR extraction."""

from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.vision import QUALITY_ACCEPTABLE, QUALITY_POOR, QUALITY_REJECTED, VisionService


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
