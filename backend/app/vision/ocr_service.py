"""PaddleOCR integration service for extracting text, confidence, and bounding boxes.

Initializes a single reusable PaddleOCR instance and converts raw engine outputs
into the standardized vision OCR contract while preserving original image coordinates.
"""

from __future__ import annotations

import inspect
import logging
import math
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable, Sequence

from pydantic import BaseModel, Field

from .quality_service import extract_image_spec, load_image_bgr

logger = logging.getLogger(__name__)

DEFAULT_OCR_LANG = os.getenv("VISION_OCR_LANG", "en")
DEFAULT_OCR_VERSION = os.getenv("VISION_OCR_VERSION") or None
DEFAULT_TEXTLINE_ORIENTATION = (
    os.getenv("VISION_USE_TEXTLINE_ORIENTATION", "false").lower() == "true"
)
DEFAULT_MIN_CONFIDENCE = float(os.getenv("VISION_OCR_MIN_CONFIDENCE", "0.0"))
DEFAULT_TEXT_DET_LIMIT_TYPE = os.getenv("VISION_TEXT_DET_LIMIT_TYPE", "max")
DEFAULT_TEXT_DET_LIMIT_SIDE_LEN = int(os.getenv("VISION_TEXT_DET_LIMIT_SIDE_LEN", "1280"))


class OCRLineSchema(BaseModel):
    """Single recognized text line in original image pixel coordinates."""

    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    bounding_box: list[int] = Field(min_length=4, max_length=4)


class OCRImageResultSchema(BaseModel):
    """Standardized OCR output for a single packaged product image."""

    image_id: str
    raw_text: str
    lines: list[OCRLineSchema]
    status: str = "SUCCESS"
    error: str | None = None
    width: int | None = None
    height: int | None = None


class OCROutputSchema(BaseModel):
    """Standardized batch OCR output returned by the vision module."""

    engine: str = "paddleocr"
    images: list[OCRImageResultSchema]
    status: str = "SUCCESS"
    error: str | None = None


def _prepare_paddlex_environment() -> None:
    """Configure PaddleX env vars safely before importing paddleocr."""
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    # Work around PaddlePaddle 3.3.x PIR + oneDNN Unimplemented ConvertPirAttribute2RuntimeAttribute
    os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")
    os.environ.setdefault("FLAGS_use_mkldnn", "0")

    if "PADDLE_PDX_CACHE_HOME" not in os.environ:
        default_cache = Path.home() / ".paddlex"
        temp_probe = default_cache / "temp"
        try:
            temp_probe.mkdir(parents=True, exist_ok=True)
        except OSError:
            fallback_cache = Path(tempfile.gettempdir()) / "paddlex_cache"
            fallback_cache.mkdir(parents=True, exist_ok=True)
            os.environ["PADDLE_PDX_CACHE_HOME"] = str(fallback_cache)
            logger.debug(
                "Default PaddleX cache %s is not writable; using %s",
                default_cache,
                fallback_cache,
            )


def _normalize_confidence(score: Any) -> float:
    """Normalize confidence score to [0.0, 1.0]."""
    if score is None:
        return 0.0
    try:
        value = float(score)
    except (TypeError, ValueError):
        return 0.0

    if math.isnan(value) or math.isinf(value):
        return 0.0
    if 1.0 < value <= 100.0:
        value = value / 100.0
    value = max(0.0, min(1.0, value))
    return round(value, 4)


def _to_bounding_box(raw_box: Any, width: int, height: int) -> list[int] | None:
    """Convert a polygon or 4-number box to clamped [x1, y1, x2, y2] int coords."""
    if raw_box is None:
        return None

    if hasattr(raw_box, "tolist"):
        raw_box = raw_box.tolist()

    if not isinstance(raw_box, (list, tuple)) or len(raw_box) == 0:
        return None

    # Flat [x1, y1, x2, y2]
    if len(raw_box) == 4 and all(
        isinstance(v, (int, float)) for v in raw_box
    ):
        x1, y1, x2, y2 = (float(v) for v in raw_box)
    else:
        # Polygon [[x1, y1], [x2, y2], ...]
        xs: list[float] = []
        ys: list[float] = []
        for point in raw_box:
            if hasattr(point, "tolist"):
                point = point.tolist()
            if isinstance(point, (list, tuple)) and len(point) >= 2:
                try:
                    xs.append(float(point[0]))
                    ys.append(float(point[1]))
                except (TypeError, ValueError):
                    continue
        if not xs or not ys:
            return None
        x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)

    if any(math.isnan(v) or math.isinf(v) for v in (x1, y1, x2, y2)):
        return None

    ix1 = max(0, min(width, int(round(min(x1, x2)))))
    iy1 = max(0, min(height, int(round(min(y1, y2)))))
    ix2 = max(ix1, min(width, int(round(max(x1, x2)))))
    iy2 = max(iy1, min(height, int(round(max(y1, y2)))))
    return [ix1, iy1, ix2, iy2]


def _extract_lines_from_v3_result(
    item: Any,
    width: int,
    height: int,
) -> list[OCRLineSchema]:
    """Parse PaddleOCR 3.x dict-like OCRResult objects."""
    rec_texts = item.get("rec_texts") or []
    rec_scores = item.get("rec_scores") or []
    rec_boxes = item.get("rec_boxes")
    rec_polys = item.get("rec_polys") or item.get("dt_polys")

    if rec_boxes is None or (hasattr(rec_boxes, "__len__") and len(rec_boxes) == 0):
        boxes_seq = rec_polys if rec_polys is not None else []
    else:
        boxes_seq = rec_boxes

    if hasattr(rec_texts, "tolist"):
        rec_texts = rec_texts.tolist()
    if hasattr(rec_scores, "tolist"):
        rec_scores = rec_scores.tolist()
    if hasattr(boxes_seq, "tolist"):
        boxes_seq = boxes_seq.tolist()

    lines: list[OCRLineSchema] = []
    for idx, text in enumerate(rec_texts):
        cleaned = str(text).strip() if text is not None else ""
        if not cleaned:
            continue
        raw_score = rec_scores[idx] if idx < len(rec_scores) else 0.0
        raw_box = boxes_seq[idx] if idx < len(boxes_seq) else None
        bbox = _to_bounding_box(raw_box, width=width, height=height)
        if bbox is None:
            continue
        lines.append(
            OCRLineSchema(
                text=cleaned,
                confidence=_normalize_confidence(raw_score),
                bounding_box=bbox,
            )
        )
    return lines


def _extract_lines_from_v2_result(
    raw_result: Any,
    width: int,
    height: int,
) -> list[OCRLineSchema]:
    """Parse legacy PaddleOCR 2.x list output."""
    if not raw_result:
        return []

    entries = raw_result
    # PaddleOCR 2.x wraps single image results as [ [line1, line2, ...] ]
    if (
        isinstance(entries, list)
        and len(entries) == 1
        and isinstance(entries[0], list)
        and (len(entries[0]) == 0 or isinstance(entries[0][0], (list, tuple)))
    ):
        entries = entries[0]

    lines: list[OCRLineSchema] = []
    for entry in entries or []:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        raw_box, text_info = entry[0], entry[1]
        if not isinstance(text_info, (list, tuple)) or len(text_info) < 2:
            continue
        cleaned = str(text_info[0]).strip() if text_info[0] is not None else ""
        if not cleaned:
            continue
        bbox = _to_bounding_box(raw_box, width=width, height=height)
        if bbox is None:
            continue
        lines.append(
            OCRLineSchema(
                text=cleaned,
                confidence=_normalize_confidence(text_info[1]),
                bounding_box=bbox,
            )
        )
    return lines


def _parse_engine_output(
    raw_output: Any,
    width: int,
    height: int,
) -> list[OCRLineSchema]:
    """Parse either PaddleOCR 3.x or 2.x output into normalized OCRLineSchema items."""
    if raw_output is None:
        return []

    items = list(raw_output) if not isinstance(raw_output, list) else raw_output
    if not items:
        return []

    first = items[0]
    if hasattr(first, "keys") and "rec_texts" in first:
        lines: list[OCRLineSchema] = []
        for item in items:
            lines.extend(_extract_lines_from_v3_result(item, width=width, height=height))
        return lines

    if isinstance(first, dict) and "error" in first:
        raise RuntimeError(str(first["error"]))

    return _extract_lines_from_v2_result(items, width=width, height=height)


class OCRService:
    """Reusable PaddleOCR wrapper that preserves original coordinates and handles failures."""

    def __init__(
        self,
        lang: str = DEFAULT_OCR_LANG,
        ocr_version: str | None = DEFAULT_OCR_VERSION,
        use_textline_orientation: bool = DEFAULT_TEXTLINE_ORIENTATION,
        min_confidence: float = DEFAULT_MIN_CONFIDENCE,
        text_det_limit_type: str = DEFAULT_TEXT_DET_LIMIT_TYPE,
        text_det_limit_side_len: int = DEFAULT_TEXT_DET_LIMIT_SIDE_LEN,
        engine_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.lang = lang
        self.ocr_version = ocr_version
        self.use_textline_orientation = use_textline_orientation
        self.min_confidence = float(min_confidence)
        self.text_det_limit_type = text_det_limit_type
        self.text_det_limit_side_len = int(text_det_limit_side_len)
        self._engine_factory = engine_factory
        self._engine: Any = None
        self._init_error: str | None = None
        self._init_lock = threading.Lock()
        self._infer_lock = threading.Lock()

    @property
    def is_initialized(self) -> bool:
        """Return True if the underlying PaddleOCR engine has been loaded."""
        return self._engine is not None

    @property
    def init_error(self) -> str | None:
        """Return initialization error message if engine startup failed."""
        return self._init_error

    def initialize(self) -> bool:
        """Load the PaddleOCR engine once in a thread-safe manner.

        Returns True when ready, or False if initialization failed.
        """
        if self._engine is not None:
            return True
        if self._init_error is not None:
            return False

        with self._init_lock:
            if self._engine is not None:
                return True
            if self._init_error is not None:
                return False

            try:
                self._engine = self._build_engine()
                logger.info("PaddleOCR engine initialized successfully (lang=%s).", self.lang)
                return True
            except Exception as exc:
                self._init_error = f"{type(exc).__name__}: {exc}"
                logger.exception("Failed to initialize PaddleOCR engine: %s", exc)
                return False

    def _build_engine(self) -> Any:
        """Instantiate PaddleOCR or call an injected test factory."""
        if self._engine_factory is not None:
            return self._engine_factory()

        _prepare_paddlex_environment()
        from paddleocr import PaddleOCR  # pylint: disable=import-outside-toplevel

        sig = inspect.signature(PaddleOCR.__init__)
        params = sig.parameters

        # PaddleOCR 3.x uses PaddleX wrapper kwargs; disable document warping/rotation
        # so bounding boxes remain aligned with the original image coordinates.
        if "use_doc_unwarping" in params:
            kwargs: dict[str, Any] = {
                "lang": self.lang,
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
                "use_textline_orientation": self.use_textline_orientation,
                "text_det_limit_type": self.text_det_limit_type,
                "text_det_limit_side_len": self.text_det_limit_side_len,
            }
            if self.ocr_version is not None and "ocr_version" in params:
                kwargs["ocr_version"] = self.ocr_version
            if self.min_confidence > 0.0 and "text_rec_score_thresh" in params:
                kwargs["text_rec_score_thresh"] = self.min_confidence
            return PaddleOCR(**kwargs)

        # Fallback for PaddleOCR 2.x installations.
        kwargs = {
            "lang": self.lang,
            "use_angle_cls": self.use_textline_orientation,
        }
        if "det_limit_type" in params:
            kwargs["det_limit_type"] = self.text_det_limit_type
        if "det_limit_side_len" in params:
            kwargs["det_limit_side_len"] = self.text_det_limit_side_len
        if "show_log" in params:
            kwargs["show_log"] = False
        return PaddleOCR(**kwargs)

    def _run_inference(self, image_bgr: Any) -> Any:
        """Execute OCR inference using the active engine API."""
        assert self._engine is not None
        with self._infer_lock:
            if hasattr(self._engine, "predict") and callable(self._engine.predict):
                return self._engine.predict(image_bgr)
            if hasattr(self._engine, "ocr") and callable(self._engine.ocr):
                try:
                    return self._engine.ocr(image_bgr, cls=self.use_textline_orientation)
                except TypeError:
                    return self._engine.ocr(image_bgr)
            raise RuntimeError("Configured OCR engine exposes neither 'predict' nor 'ocr'.")

    def extract_from_image(
        self,
        image_path: str | Path | None,
        image_id: str | None = None,
    ) -> dict[str, Any]:
        """Extract OCR text, confidence, and bounding boxes from a single image."""
        resolved_id, resolved_path = extract_image_spec(
            image_path if isinstance(image_path, dict) else (image_path or "")
        )
        if image_id:
            resolved_id = str(image_id)

        loaded = load_image_bgr(resolved_path)
        if loaded.error or loaded.image is None:
            return OCRImageResultSchema(
                image_id=resolved_id,
                raw_text="",
                lines=[],
                status="FAILED",
                error=loaded.error or "Image could not be loaded.",
            ).model_dump()

        if not self.initialize():
            return OCRImageResultSchema(
                image_id=resolved_id,
                raw_text="",
                lines=[],
                status="FAILED",
                error=f"OCR engine initialization failed: {self._init_error}",
                width=loaded.width,
                height=loaded.height,
            ).model_dump()

        try:
            raw_output = self._run_inference(loaded.image)
            lines = _parse_engine_output(
                raw_output,
                width=loaded.width or 0,
                height=loaded.height or 0,
            )
            if self.min_confidence > 0.0:
                lines = [ln for ln in lines if ln.confidence >= self.min_confidence]
            raw_text = "\n".join(ln.text for ln in lines)
            return OCRImageResultSchema(
                image_id=resolved_id,
                raw_text=raw_text,
                lines=lines,
                status="SUCCESS",
                error=None,
                width=loaded.width,
                height=loaded.height,
            ).model_dump()
        except Exception as exc:
            logger.exception("OCR processing failed for image %s: %s", resolved_id, exc)
            return OCRImageResultSchema(
                image_id=resolved_id,
                raw_text="",
                lines=[],
                status="FAILED",
                error=f"OCR processing failed: {exc}",
                width=loaded.width,
                height=loaded.height,
            ).model_dump()

    def extract_text(
        self,
        image_paths: Sequence[str | Path | dict[str, Any]] | str | Path,
    ) -> dict[str, Any]:
        """Extract structured OCR output for one or more product images."""
        if isinstance(image_paths, (str, Path)):
            items: list[str | Path | dict[str, Any]] = [image_paths]
        else:
            items = list(image_paths or [])

        if not items:
            return OCROutputSchema(
                engine="paddleocr",
                images=[],
                status="SUCCESS",
                error=None,
            ).model_dump()

        image_results: list[OCRImageResultSchema] = []
        for item in items:
            image_id, path = extract_image_spec(item)
            res_dict = self.extract_from_image(path, image_id=image_id)
            image_results.append(OCRImageResultSchema(**res_dict))

        failed = [img for img in image_results if img.status == "FAILED"]
        if len(failed) == len(image_results):
            batch_status = "FAILED"
            batch_error = failed[0].error
        elif failed:
            batch_status = "PARTIAL"
            batch_error = f"{len(failed)} of {len(image_results)} image(s) failed OCR processing."
        else:
            batch_status = "SUCCESS"
            batch_error = None

        return OCROutputSchema(
            engine="paddleocr",
            images=image_results,
            status=batch_status,
            error=batch_error,
        ).model_dump()


_default_ocr_service: OCRService | None = None
_singleton_lock = threading.Lock()


def get_ocr_service() -> OCRService:
    """Return the application-wide singleton OCRService instance."""
    global _default_ocr_service
    if _default_ocr_service is None:
        with _singleton_lock:
            if _default_ocr_service is None:
                _default_ocr_service = OCRService()
    return _default_ocr_service
