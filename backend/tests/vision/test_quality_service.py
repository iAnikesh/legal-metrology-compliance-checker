"""Unit tests for image validation and OpenCV quality assessment."""

from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.vision.quality_service import (
    QUALITY_ACCEPTABLE,
    QUALITY_POOR,
    QUALITY_REJECTED,
    QualityService,
)


def _create_sharp_label_image(path: Path, ext_format: str | None = None) -> Path:
    img = np.full((320, 720, 3), 255, dtype=np.uint8)
    cv2.putText(img, "MRP Rs. 40.00", (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 3)
    cv2.putText(img, "Net Weight 100 g", (30, 160), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    cv2.putText(img, "PKD 10/2026", (30, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    pil_img.save(path, format=ext_format)
    return path


def test_clear_product_images_supported_formats(tmp_path: Path) -> None:
    service = QualityService(blur_threshold=100.0)
    for filename, fmt in [
        ("front.jpg", "JPEG"),
        ("back.jpeg", "JPEG"),
        ("side.png", "PNG"),
        ("panel.webp", "WEBP"),
    ]:
        img_path = _create_sharp_label_image(tmp_path / filename, ext_format=fmt)
        before_hash = hashlib.sha256(img_path.read_bytes()).hexdigest()

        result = service.assess_quality(img_path)
        after_hash = hashlib.sha256(img_path.read_bytes()).hexdigest()

        assert result["is_valid"] is True
        assert result["quality_status"] == QUALITY_ACCEPTABLE
        assert result["blur_score"] >= 100.0
        assert result["warning_message"] is None
        assert result["width"] == 720
        assert result["height"] == 320
        assert result["image_hash"] == before_hash
        assert before_hash == after_hash


def test_blurry_image_returns_poor_status_and_warning(tmp_path: Path) -> None:
    sharp_path = _create_sharp_label_image(tmp_path / "sharp.png", ext_format="PNG")
    sharp_img = cv2.imread(str(sharp_path))
    blurred = cv2.GaussianBlur(sharp_img, (21, 21), 7.0)
    blur_path = tmp_path / "blurry.png"
    cv2.imwrite(str(blur_path), blurred)

    service = QualityService(blur_threshold=100.0)
    sharp_res = service.assess_quality(sharp_path)
    blur_res = service.assess_quality(blur_path)

    assert sharp_res["blur_score"] > blur_res["blur_score"]
    assert blur_res["is_valid"] is True
    assert blur_res["quality_status"] == QUALITY_POOR
    assert blur_res["blur_score"] < 100.0
    assert blur_res["warning_message"] is not None
    assert "blur" in blur_res["warning_message"].lower()


def test_configurable_blur_threshold(tmp_path: Path) -> None:
    img_path = _create_sharp_label_image(tmp_path / "mild.png", ext_format="PNG")
    img = cv2.imread(str(img_path))
    mild_blur = cv2.GaussianBlur(img, (5, 5), 1.5)
    mild_path = tmp_path / "mild_blur.png"
    cv2.imwrite(str(mild_path), mild_blur)

    lenient = QualityService(blur_threshold=50.0).assess_quality(mild_path)
    strict = QualityService(blur_threshold=500.0).assess_quality(mild_path)

    assert lenient["quality_status"] == QUALITY_ACCEPTABLE
    assert strict["quality_status"] == QUALITY_POOR


def test_blank_uniform_image_returns_poor_with_warning(tmp_path: Path) -> None:
    blank_path = tmp_path / "blank.png"
    Image.new("RGB", (400, 300), color=(255, 255, 255)).save(blank_path)

    result = QualityService().assess_quality(blank_path)
    assert result["is_valid"] is True
    assert result["quality_status"] == QUALITY_POOR
    assert result["blur_score"] == 0.0
    assert result["warning_message"] is not None
    assert "blank" in result["warning_message"].lower()


def test_zero_byte_empty_image_is_rejected(tmp_path: Path) -> None:
    empty_path = tmp_path / "empty.jpg"
    empty_path.write_bytes(b"")

    result = QualityService().assess_quality(empty_path)
    assert result["is_valid"] is False
    assert result["quality_status"] == QUALITY_REJECTED
    assert result["blur_score"] == 0.0
    assert result["warning_message"] is not None
    assert "empty" in result["warning_message"].lower()


def test_invalid_corrupted_and_unsupported_images_are_rejected(tmp_path: Path) -> None:
    service = QualityService()

    # Non-existent file
    missing = service.assess_quality(tmp_path / "missing.png")
    assert missing["is_valid"] is False
    assert missing["quality_status"] == QUALITY_REJECTED
    assert missing["warning_message"] is not None

    # Corrupted bytes with valid extension
    corrupt_path = tmp_path / "corrupt.jpg"
    corrupt_path.write_bytes(b"not-a-real-jpeg-image")
    corrupt = service.assess_quality(corrupt_path)
    assert corrupt["is_valid"] is False
    assert corrupt["quality_status"] == QUALITY_REJECTED
    assert corrupt["warning_message"] is not None

    # Unsupported extension
    txt_path = tmp_path / "notes.txt"
    txt_path.write_text("hello", encoding="utf-8")
    unsupported = service.assess_quality(txt_path)
    assert unsupported["is_valid"] is False
    assert unsupported["quality_status"] == QUALITY_REJECTED
    assert "unsupported" in unsupported["warning_message"].lower()

    # Disguised format (GIF bytes saved as .png)
    disguised_path = tmp_path / "disguised.png"
    Image.new("RGB", (100, 100), color=(255, 0, 0)).save(disguised_path, format="GIF")
    disguised = service.assess_quality(disguised_path)
    assert disguised["is_valid"] is False
    assert disguised["quality_status"] == QUALITY_REJECTED

    # Below minimum dimensions
    tiny_path = tmp_path / "tiny.png"
    Image.new("RGB", (16, 16), color=(10, 20, 30)).save(tiny_path, format="PNG")
    tiny = service.assess_quality(tiny_path)
    assert tiny["is_valid"] is False
    assert tiny["quality_status"] == QUALITY_REJECTED


def test_batch_quality_preserves_all_images_and_derives_overall_status(tmp_path: Path) -> None:
    sharp = _create_sharp_label_image(tmp_path / "front.png", ext_format="PNG")
    corrupt = tmp_path / "bad.jpg"
    corrupt.write_bytes(b"corrupt")

    service = QualityService(blur_threshold=100.0)
    batch_ok = service.assess_batch([{"image_id": "img-1", "image_path": sharp}])
    assert batch_ok["overall_status"] == QUALITY_ACCEPTABLE
    assert batch_ok["images"][0]["image_id"] == "img-1"

    batch_mixed = service.assess_batch([sharp, corrupt])
    assert batch_mixed["overall_status"] == QUALITY_REJECTED
    assert len(batch_mixed["images"]) == 2
    assert batch_mixed["images"][0]["quality_status"] == QUALITY_ACCEPTABLE
    assert batch_mixed["images"][1]["quality_status"] == QUALITY_REJECTED
