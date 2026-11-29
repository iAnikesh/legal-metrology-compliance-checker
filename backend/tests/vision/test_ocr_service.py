"""Unit tests for OCRService covering output schema, reuse, and error handling."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from app.vision.ocr_service import OCRService


def _write_png(path: Path, width: int = 400, height: int = 200, mode: str = "RGB") -> Path:
    color: Any = (255, 255, 255, 255) if mode == "RGBA" else (255 if mode == "L" else (255, 255, 255))
    Image.new(mode, (width, height), color=color).save(path, format="PNG")
    return path


class _FakePaddleOCRv3:
    def __init__(self) -> None:
        self.calls = 0

    def predict(self, image: np.ndarray) -> list[dict[str, Any]]:
        self.calls += 1
        return [
            {
                "rec_texts": ["MRP Rs. 40", "  Net Weight 100 g  ", ""],
                "rec_scores": [np.float32(0.95321), 98.5, 0.99],
                "rec_boxes": np.array([[10, 20, 200, 60], [10, 80, 9999, 9999], [0, 0, 10, 10]]),
            }
        ]


class _FakePaddleOCRv2:
    def ocr(self, image: np.ndarray, cls: bool = False) -> list[Any]:
        return [
            [
                [[[12, 18], [210, 18], [210, 58], [12, 58]], ("MRP Rs. 40", 0.94)],
                [[[15, 70], [250, 70], [250, 110], [15, 110]], ("PKD 10/2026", 1.2)],
            ]
        ]


def test_standard_ocr_output_and_normalization_v3(tmp_path: Path) -> None:
    img_path = _write_png(tmp_path / "label.png", width=400, height=200)
    fake_engine = _FakePaddleOCRv3()
    factory_calls = 0

    def factory() -> _FakePaddleOCRv3:
        nonlocal factory_calls
        factory_calls += 1
        return fake_engine

    service = OCRService(engine_factory=factory)
    output = service.extract_text([img_path])
    # Second call should reuse the same initialized engine instance
    service.extract_text([img_path])

    assert factory_calls == 1
    assert fake_engine.calls == 2
    assert output["engine"] == "paddleocr"
    assert output["status"] == "SUCCESS"
    assert len(output["images"]) == 1

    img_res = output["images"][0]
    uuid.UUID(img_res["image_id"])  # Valid UUID string
    assert img_res["raw_text"] == "MRP Rs. 40\nNet Weight 100 g"
    assert len(img_res["lines"]) == 2
    assert img_res["lines"][0] == {
        "text": "MRP Rs. 40",
        "confidence": 0.9532,
        "bounding_box": [10, 20, 200, 60],
    }
    # Percentage normalized to 0-1 and bbox clamped to original image width/height (400x200)
    assert img_res["lines"][1] == {
        "text": "Net Weight 100 g",
        "confidence": 0.985,
        "bounding_box": [10, 80, 400, 200],
    }


def test_legacy_v2_polygon_output_parsing(tmp_path: Path) -> None:
    img_path = _write_png(tmp_path / "v2.png", width=500, height=300)
    service = OCRService(engine_factory=_FakePaddleOCRv2)

    output = service.extract_text([{"image_id": "img-123", "image_path": img_path}])
    img_res = output["images"][0]

    assert img_res["image_id"] == "img-123"
    assert img_res["raw_text"] == "MRP Rs. 40\nPKD 10/2026"
    assert img_res["lines"][0]["bounding_box"] == [12, 18, 210, 58]
    assert 0.0 <= img_res["lines"][0]["confidence"] <= 1.0
    assert 0.0 <= img_res["lines"][1]["confidence"] <= 1.0


def test_grayscale_and_rgba_png_images_supported(tmp_path: Path) -> None:
    gray = _write_png(tmp_path / "gray.png", mode="L")
    rgba = _write_png(tmp_path / "rgba.png", mode="RGBA")
    service = OCRService(engine_factory=_FakePaddleOCRv3)

    output = service.extract_text([gray, rgba])
    assert output["status"] == "SUCCESS"
    assert len(output["images"]) == 2
    assert all(img["status"] == "SUCCESS" for img in output["images"])


def test_engine_init_failure_does_not_crash_and_preserves_images(tmp_path: Path) -> None:
    img_path = _write_png(tmp_path / "front.png")

    def failing_factory() -> Any:
        raise RuntimeError("Paddle weights unavailable")

    service = OCRService(engine_factory=failing_factory)
    output = service.extract_text([{"image_id": "scan-img-1", "image_path": img_path}])

    assert service.is_initialized is False
    assert "Paddle weights unavailable" in (service.init_error or "")
    assert output["engine"] == "paddleocr"
    assert output["status"] == "FAILED"
    assert len(output["images"]) == 1
    assert output["images"][0]["image_id"] == "scan-img-1"
    assert output["images"][0]["raw_text"] == ""
    assert output["images"][0]["lines"] == []
    assert output["images"][0]["status"] == "FAILED"
    assert "initialization failed" in output["images"][0]["error"].lower()


def test_partial_failure_preserves_valid_image_results(tmp_path: Path) -> None:
    good_img = _write_png(tmp_path / "good.png")
    bad_img = tmp_path / "empty.png"
    bad_img.write_bytes(b"")
    missing_img = tmp_path / "does_not_exist.jpg"

    service = OCRService(engine_factory=_FakePaddleOCRv3)
    output = service.extract_text([good_img, bad_img, missing_img])

    assert output["engine"] == "paddleocr"
    assert output["status"] == "PARTIAL"
    assert len(output["images"]) == 3
    assert output["images"][0]["status"] == "SUCCESS"
    assert output["images"][0]["raw_text"] != ""
    assert output["images"][1]["status"] == "FAILED"
    assert output["images"][1]["raw_text"] == ""
    assert output["images"][2]["status"] == "FAILED"


def test_per_image_ocr_exception_does_not_abort_batch(tmp_path: Path) -> None:
    first = _write_png(tmp_path / "first.png")
    second = _write_png(tmp_path / "second.png")

    class _FlakyEngine:
        def __init__(self) -> None:
            self.count = 0

        def predict(self, image: np.ndarray) -> list[dict[str, Any]]:
            self.count += 1
            if self.count == 1:
                raise ValueError("Simulated inference failure")
            return [
                {
                    "rec_texts": ["Ingredients: Wheat Flour"],
                    "rec_scores": [0.91],
                    "rec_boxes": [[10, 10, 180, 40]],
                }
            ]

    service = OCRService(engine_factory=_FlakyEngine)
    output = service.extract_text([first, second])

    assert output["status"] == "PARTIAL"
    assert output["images"][0]["status"] == "FAILED"
    assert "Simulated inference failure" in output["images"][0]["error"]
    assert output["images"][1]["status"] == "SUCCESS"
    assert output["images"][1]["raw_text"] == "Ingredients: Wheat Flour"


def test_empty_input_list_returns_empty_images() -> None:
    service = OCRService(engine_factory=_FakePaddleOCRv3)
    output = service.extract_text([])
    assert output == {
        "engine": "paddleocr",
        "images": [],
        "status": "SUCCESS",
        "error": None,
    }
