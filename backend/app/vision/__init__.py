"""Vision module providing OpenCV image quality checks and PaddleOCR extraction."""

from .ocr_service import (
    OCRImageResultSchema,
    OCRLineSchema,
    OCROutputSchema,
    OCRService,
    get_ocr_service,
)
from .quality_service import (
    QUALITY_ACCEPTABLE,
    QUALITY_POOR,
    QUALITY_REJECTED,
    SUPPORTED_IMAGE_FORMATS,
    ImageQualityResult,
    QualityService,
    get_quality_service,
)
from .service import VisionService, get_vision_service

__all__ = [
    "ImageQualityResult",
    "OCRImageResultSchema",
    "OCRLineSchema",
    "OCROutputSchema",
    "OCRService",
    "QUALITY_ACCEPTABLE",
    "QUALITY_POOR",
    "QUALITY_REJECTED",
    "QualityService",
    "SUPPORTED_IMAGE_FORMATS",
    "VisionService",
    "get_ocr_service",
    "get_quality_service",
    "get_vision_service",
]
