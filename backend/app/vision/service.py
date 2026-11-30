"""Public VisionService facade combining image quality checks and PaddleOCR."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Sequence

from .ocr_service import OCROutputSchema, OCRService, get_ocr_service
from .quality_service import (
    QUALITY_ACCEPTABLE,
    QUALITY_POOR,
    QualityService,
    extract_image_spec,
    get_quality_service,
)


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
        allow_poor: bool = False,
    ) -> dict[str, Any]:
        """Run quality gating before OCR while preserving consistent image IDs.

        Quality gating policy:
        - ACCEPTABLE: run OCR normally.
        - POOR: emit quality warning; run OCR only when ``allow_poor=True``.
        - REJECTED: never run OCR.
        """
        normalized = self._normalize_inputs(image_paths)
        quality = self.quality_service.assess_batch(normalized)
        ocr = self.run_ocr_for_quality(normalized, quality, allow_poor=allow_poor)
        return {
            "quality": quality,
            "ocr": ocr,
        }

    def run_ocr_for_quality(
        self,
        image_paths: Sequence[str | Path | dict[str, Any]] | str | Path,
        quality_payload: dict[str, Any],
        allow_poor: bool = False,
    ) -> dict[str, Any]:
        """Execute OCR selectively based on a previously computed quality assessment."""
        normalized = self._normalize_inputs(image_paths)
        quality_by_id = {q["image_id"]: q for q in quality_payload.get("images", [])}

        eligible_items: list[dict[str, Any]] = []
        gated_results: dict[str, dict[str, Any]] = {}

        for item in normalized:
            img_id = item["image_id"]
            q_entry = quality_by_id.get(img_id, {})
            q_status = q_entry.get("quality_status")

            if q_status == QUALITY_ACCEPTABLE:
                eligible_items.append(item)
            elif q_status == QUALITY_POOR and allow_poor:
                eligible_items.append(item)
            elif q_status == QUALITY_POOR:
                gated_results[img_id] = {
                    "image_id": img_id,
                    "raw_text": "",
                    "lines": [],
                    "status": "SKIPPED",
                    "error": q_entry.get("warning_message")
                    or "Image quality is POOR; explicit override is required before OCR.",
                    "width": q_entry.get("width"),
                    "height": q_entry.get("height"),
                }
            else:
                gated_results[img_id] = {
                    "image_id": img_id,
                    "raw_text": "",
                    "lines": [],
                    "status": "FAILED",
                    "error": q_entry.get("warning_message")
                    or "Image rejected during quality assessment; OCR was not executed.",
                    "width": q_entry.get("width"),
                    "height": q_entry.get("height"),
                }

        ocr_by_id: dict[str, dict[str, Any]] = {}
        if eligible_items:
            raw_ocr = self.ocr_service.extract_text(eligible_items)
            for ocr_img in raw_ocr.get("images", []):
                ocr_by_id[ocr_img["image_id"]] = ocr_img

        merged_images: list[dict[str, Any]] = []
        for item in normalized:
            img_id = item["image_id"]
            if img_id in ocr_by_id:
                merged_images.append(ocr_by_id[img_id])
            elif img_id in gated_results:
                merged_images.append(gated_results[img_id])

        if not merged_images:
            batch_status = "FAILED"
            batch_error: str | None = "No valid images provided for OCR processing."
        else:
            succeeded = [img for img in merged_images if img.get("status") == "SUCCESS"]
            non_success = [img for img in merged_images if img.get("status") != "SUCCESS"]
            if not succeeded:
                batch_status = "FAILED"
                batch_error = non_success[0].get("error") or "All images failed quality or OCR checks."
            elif non_success:
                batch_status = "PARTIAL"
                batch_error = (
                    f"{len(non_success)} of {len(merged_images)} image(s) could not be OCR processed."
                )
            else:
                batch_status = "SUCCESS"
                batch_error = None

        return OCROutputSchema(
            engine="paddleocr",
            images=merged_images,
            status=batch_status,
            error=batch_error,
        ).model_dump()

    @staticmethod
    def _normalize_inputs(
        image_paths: Sequence[str | Path | dict[str, Any]] | str | Path,
    ) -> list[dict[str, Any]]:
        if isinstance(image_paths, (str, Path)):
            raw_items: list[str | Path | dict[str, Any]] = [image_paths]
        else:
            raw_items = list(image_paths or [])

        normalized: list[dict[str, Any]] = []
        for item in raw_items:
            image_id, path = extract_image_spec(item)
            normalized.append({"image_id": image_id, "image_path": path})
        return normalized

    @staticmethod
    def filter_valid_ocr_results(ocr_payload: dict[str, Any] | None) -> dict[str, Any]:
        """Return an OCR payload containing only successfully processed images."""
        if not isinstance(ocr_payload, dict):
            return {"engine": "paddleocr", "images": [], "status": "FAILED", "error": None}
        valid_images = [
            img for img in ocr_payload.get("images", []) if img.get("status") == "SUCCESS"
        ]
        return {
            "engine": ocr_payload.get("engine", "paddleocr"),
            "images": valid_images,
            "status": ocr_payload.get("status", "FAILED"),
            "error": ocr_payload.get("error"),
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
