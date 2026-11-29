"""Basic image validation and quality assessment using OpenCV and Pillow.

Implements readability checks, supported format validation, and Laplacian-variance
blur detection without modifying original image files on disk.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Sequence

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

SUPPORTED_IMAGE_FORMATS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".webp"})
_SUPPORTED_PIL_FORMATS: frozenset[str] = frozenset({"JPEG", "PNG", "WEBP"})

QUALITY_ACCEPTABLE = "ACCEPTABLE"
QUALITY_POOR = "POOR"
QUALITY_REJECTED = "REJECTED"

# Configurable defaults documented for API contract compliance.
DEFAULT_BLUR_THRESHOLD = float(os.getenv("VISION_BLUR_THRESHOLD", "100.0"))
DEFAULT_MIN_IMAGE_WIDTH = int(os.getenv("VISION_MIN_IMAGE_WIDTH", "32"))
DEFAULT_MIN_IMAGE_HEIGHT = int(os.getenv("VISION_MIN_IMAGE_HEIGHT", "32"))
DEFAULT_MIN_PIXEL_STD = float(os.getenv("VISION_MIN_PIXEL_STD", "2.0"))


@dataclass
class LoadedImage:
    """Internal container for a validated and decoded BGR image."""

    image: np.ndarray | None = None
    width: int | None = None
    height: int | None = None
    image_format: str | None = None
    image_hash: str | None = None
    error: str | None = None


class ImageQualityResult(BaseModel):
    """Pydantic-validated quality assessment result for a single image."""

    image_id: str
    is_valid: bool
    blur_score: float = Field(ge=0.0)
    quality_status: Literal["ACCEPTABLE", "POOR", "REJECTED"]
    warning_message: str | None = None
    width: int | None = None
    height: int | None = None
    format: str | None = None
    image_hash: str | None = None


def extract_image_spec(
    item: str | Path | dict[str, Any],
) -> tuple[str, str | Path | None]:
    """Normalize a string, Path, or dict input into ``(image_id, image_path)``."""
    if isinstance(item, dict):
        image_id = str(item.get("image_id") or uuid.uuid4())
        image_path = item.get("image_path") if "image_path" in item else item.get("path")
        return image_id, image_path
    return str(uuid.uuid4()), item


def load_image_bgr(image_path: str | Path | None) -> LoadedImage:
    """Validate and decode an image into an OpenCV BGR array without mutating disk files."""
    if image_path is None or (isinstance(image_path, str) and not image_path.strip()):
        return LoadedImage(error="Invalid image path: path is empty.")

    try:
        path = Path(image_path)
    except TypeError:
        return LoadedImage(error="Invalid image path type.")

    if not path.exists() or not path.is_file():
        return LoadedImage(error=f"Image file not found: {path.name}")

    ext = path.suffix.lower()
    if ext not in SUPPORTED_IMAGE_FORMATS:
        return LoadedImage(
            error=(
                f"Unsupported image format '{ext or 'none'}' for {path.name}. "
                "Supported formats: JPG, JPEG, PNG, WEBP."
            )
        )

    try:
        file_bytes = path.read_bytes()
    except OSError as exc:
        logger.warning("Failed to read image file %s: %s", path.name, exc)
        return LoadedImage(error=f"Unable to read image file: {path.name}")

    if not file_bytes:
        return LoadedImage(error=f"Image file is empty (0 bytes): {path.name}")

    image_hash = hashlib.sha256(file_bytes).hexdigest()

    pil_format = _verify_with_pillow(file_bytes)
    if pil_format is None:
        return LoadedImage(
            image_hash=image_hash,
            error=f"Image file is unreadable or corrupted: {path.name}",
        )
    if pil_format not in _SUPPORTED_PIL_FORMATS:
        return LoadedImage(
            image_hash=image_hash,
            error=(
                f"Unsupported image content format '{pil_format}' for {path.name}. "
                "Supported formats: JPG, JPEG, PNG, WEBP."
            ),
        )

    bgr = _decode_bgr_array(file_bytes)
    if bgr is None or bgr.size == 0 or bgr.ndim < 2:
        return LoadedImage(
            image_hash=image_hash,
            error=f"Unable to decode pixel data for image: {path.name}",
        )

    if bgr.ndim == 2:
        bgr = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR)
    elif bgr.shape[2] == 4:
        bgr = cv2.cvtColor(bgr, cv2.COLOR_BGRA2BGR)

    height, width = int(bgr.shape[0]), int(bgr.shape[1])
    if width <= 0 or height <= 0:
        return LoadedImage(
            image_hash=image_hash,
            error=f"Image has invalid dimensions ({width}x{height}): {path.name}",
        )

    normalized_format = "JPG" if pil_format == "JPEG" and ext == ".jpg" else pil_format
    return LoadedImage(
        image=bgr,
        width=width,
        height=height,
        image_format=normalized_format,
        image_hash=image_hash,
    )


def _verify_with_pillow(file_bytes: bytes) -> str | None:
    """Verify image structure using Pillow and return upper-case format name."""
    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            pil_format = (img.format or "").upper()
            img.verify()
        return pil_format or None
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _decode_bgr_array(file_bytes: bytes) -> np.ndarray | None:
    """Decode bytes into BGR array via OpenCV, falling back to Pillow for edge cases."""
    try:
        buf = np.frombuffer(file_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if bgr is not None and bgr.size > 0:
            return bgr
    except cv2.error:
        pass

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            transposed = ImageOps.exif_transpose(img).convert("RGB")
            rgb = np.asarray(transposed)
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        return None


class QualityService:
    """Assesses basic readability and blur of packaged product images."""

    def __init__(
        self,
        blur_threshold: float | None = None,
        min_width: int | None = None,
        min_height: int | None = None,
        min_pixel_std: float | None = None,
    ) -> None:
        self.blur_threshold = (
            DEFAULT_BLUR_THRESHOLD if blur_threshold is None else float(blur_threshold)
        )
        self.min_width = (
            DEFAULT_MIN_IMAGE_WIDTH if min_width is None else int(min_width)
        )
        self.min_height = (
            DEFAULT_MIN_IMAGE_HEIGHT if min_height is None else int(min_height)
        )
        self.min_pixel_std = (
            DEFAULT_MIN_PIXEL_STD if min_pixel_std is None else float(min_pixel_std)
        )

    def assess_quality(
        self,
        image_path: str | Path | None,
        image_id: str | None = None,
    ) -> dict[str, Any]:
        """Run readability and Laplacian-variance blur checks on a single image."""
        resolved_id = str(image_id) if image_id else str(uuid.uuid4())
        loaded = load_image_bgr(image_path)

        if loaded.error or loaded.image is None:
            return ImageQualityResult(
                image_id=resolved_id,
                is_valid=False,
                blur_score=0.0,
                quality_status=QUALITY_REJECTED,
                warning_message=loaded.error or "Image is unreadable.",
                image_hash=loaded.image_hash,
            ).model_dump()

        assert loaded.width is not None and loaded.height is not None
        if loaded.width < self.min_width or loaded.height < self.min_height:
            return ImageQualityResult(
                image_id=resolved_id,
                is_valid=False,
                blur_score=0.0,
                quality_status=QUALITY_REJECTED,
                warning_message=(
                    f"Image dimensions ({loaded.width}x{loaded.height}) are below "
                    f"minimum required ({self.min_width}x{self.min_height})."
                ),
                width=loaded.width,
                height=loaded.height,
                format=loaded.image_format,
                image_hash=loaded.image_hash,
            ).model_dump()

        gray = cv2.cvtColor(loaded.image, cv2.COLOR_BGR2GRAY)
        blur_score = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)
        pixel_std = float(np.std(gray))

        if pixel_std < self.min_pixel_std:
            return ImageQualityResult(
                image_id=resolved_id,
                is_valid=True,
                blur_score=blur_score,
                quality_status=QUALITY_POOR,
                warning_message=(
                    "Image appears blank or uniform with no readable detail. "
                    "Please upload a clearer photo."
                ),
                width=loaded.width,
                height=loaded.height,
                format=loaded.image_format,
                image_hash=loaded.image_hash,
            ).model_dump()

        if blur_score < self.blur_threshold:
            return ImageQualityResult(
                image_id=resolved_id,
                is_valid=True,
                blur_score=blur_score,
                quality_status=QUALITY_POOR,
                warning_message=(
                    f"Image may be blurry (blur_score={blur_score:.2f} < "
                    f"threshold={self.blur_threshold:.2f}). Please retake a sharper photo."
                ),
                width=loaded.width,
                height=loaded.height,
                format=loaded.image_format,
                image_hash=loaded.image_hash,
            ).model_dump()

        return ImageQualityResult(
            image_id=resolved_id,
            is_valid=True,
            blur_score=blur_score,
            quality_status=QUALITY_ACCEPTABLE,
            warning_message=None,
            width=loaded.width,
            height=loaded.height,
            format=loaded.image_format,
            image_hash=loaded.image_hash,
        ).model_dump()

    def assess_batch(
        self,
        image_paths: Sequence[str | Path | dict[str, Any]],
    ) -> dict[str, Any]:
        """Assess quality across multiple images without failing on individual errors."""
        if not image_paths:
            return {"overall_status": QUALITY_REJECTED, "images": []}

        results: list[dict[str, Any]] = []
        for item in image_paths:
            image_id, path = extract_image_spec(item)
            results.append(self.assess_quality(path, image_id=image_id))

        statuses = {item["quality_status"] for item in results}
        if QUALITY_REJECTED in statuses:
            overall_status = QUALITY_REJECTED
        elif QUALITY_POOR in statuses:
            overall_status = QUALITY_POOR
        else:
            overall_status = QUALITY_ACCEPTABLE

        return {
            "overall_status": overall_status,
            "images": results,
        }


_default_quality_service: QualityService | None = None


def get_quality_service() -> QualityService:
    """Return a shared QualityService instance."""
    global _default_quality_service
    if _default_quality_service is None:
        _default_quality_service = QualityService()
    return _default_quality_service
