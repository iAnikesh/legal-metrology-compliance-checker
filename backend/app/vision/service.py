"""Public VisionService facade combining image quality checks and PaddleOCR."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Sequence

from .ocr_service import OCRService, get_ocr_service
from .quality_service import QualityService, extract_image_spec, get_quality_service


class VisionService:
    """High-level interface exposed by the vision module to the backend."""

    def __init__(
        self,
        quality_service: QualityService | None = None,
        ocr_service: OCRService | None = None,
    ) -> None:
        self.quality_service = quality_service or get_quality_service()
        self.ocr_service = ocr_service or get_ocr_service()

    def initialize(self) -> bool:
        """Warm up the underlying PaddleOCR engine once at application startup."""
        return self.ocr_service.initialize()

    def assess_quality(
        self,
        image_path: str | Path | Sequence[str | Path | dict[str, Any]] | dict[str, Any] | None,
        image_id: str | None = None,
    ) -> dict[str, Any]:
        """Assess quality of a single image or a sequence of images.

        For a single path, returns ``blur_score``, ``quality_status``,
        ``warning_message``, ``is_valid``, and image metadata.
        For a sequence of paths, returns ``overall_status`` and ``images``.
        """
        if isinstance(image_path, (list, tuple)):
            return self.quality_service.assess_batch(image_path)
        if isinstance(image_path, dict):
            resolved_id, resolved_path = extract_image_spec(image_path)
            return self.quality_service.assess_quality(
                resolved_path,
                image_id=image_id or resolved_id,
            )
        return self.quality_service.assess_quality(image_path, image_id=image_id)

    def assess_batch(
        self,
        image_paths: Sequence[str | Path | dict[str, Any]],
    ) -> dict[str, Any]:
        """Assess quality across multiple product panel images."""
        return self.quality_service.assess_batch(image_paths)

    def extract_text(
        self,
        image_paths: Sequence[str | Path | dict[str, Any]] | str | Path,
    ) -> dict[str, Any]:
        """Extract text, confidence scores, and bounding boxes using PaddleOCR."""
        return self.ocr_service.extract_text(image_paths)

    def process_images(
        self,
        image_paths: Sequence[str | Path | dict[str, Any]] | str | Path,
    ) -> dict[str, Any]:
        """Run quality assessment and OCR while preserving consistent image IDs."""
        if isinstance(image_paths, (str, Path)):
            raw_items: list[str | Path | dict[str, Any]] = [image_paths]
        else:
            raw_items = list(image_paths or [])

        normalized: list[dict[str, Any]] = []
        for item in raw_items:
            image_id, path = extract_image_spec(item)
            normalized.append({"image_id": image_id, "image_path": path})

        quality = self.quality_service.assess_batch(normalized)
        ocr = self.ocr_service.extract_text(normalized)
        return {
            "quality": quality,
            "ocr": ocr,
        }


_default_vision_service: VisionService | None = None
_singleton_lock = threading.Lock()


def get_vision_service() -> VisionService:
    """Return the application-wide singleton VisionService instance."""
    global _default_vision_service
    if _default_vision_service is None:
        with _singleton_lock:
            if _default_vision_service is None:
                _default_vision_service = VisionService()
    return _default_vision_service
