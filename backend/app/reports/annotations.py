"""Bounding-box image annotation utilities for compliance evidence visualization.

Original image files on disk are NEVER modified; annotations are rendered into
new in-memory RGB/PNG byte buffers (or written to a separate annotated path).
"""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from .templates.report_schema import BoundingBoxEvidence
from .templates.styles import get_status_rgb

logger = logging.getLogger(__name__)


def resolve_image_path(
    image_path: str | Path | None,
    upload_dir: str | Path | None = None,
    allow_absolute: bool = True,
) -> Optional[Path]:
    """Safely resolve a stored image path without allowing directory traversal outside base roots."""
    if not image_path:
        return None

    normalized_raw = str(image_path).replace("\\", "/")
    raw_path = Path(normalized_raw)

    # Build candidate search roots
    backend_root = Path(__file__).resolve().parents[2]
    repo_root = Path(__file__).resolve().parents[3]
    candidate_roots: list[Path] = []
    if upload_dir:
        candidate_roots.append(Path(upload_dir))
    candidate_roots.extend([
        Path("uploads"),
        backend_root / "uploads",
        repo_root / "backend" / "uploads",
        repo_root / "data" / "product_images",
    ])

    if raw_path.is_absolute():
        if allow_absolute and raw_path.exists() and raw_path.is_file():
            return raw_path
        resolved_abs = raw_path.resolve()
        for root in candidate_roots:
            try:
                resolved_root = root.resolve()
                resolved_abs.relative_to(resolved_root)
                if resolved_abs.exists() and resolved_abs.is_file():
                    return resolved_abs
            except (OSError, ValueError):
                continue
        return None

    # Reject explicit traversal segments in relative paths
    if ".." in raw_path.parts:
        logger.warning("Blocked path traversal attempt in image path: %s", image_path)
        return None

    for root in candidate_roots:
        try:
            resolved_root = root.resolve()
            candidate = (resolved_root / raw_path).resolve()
            candidate.relative_to(resolved_root)
            if candidate.exists() and candidate.is_file():
                return candidate
        except (OSError, ValueError):
            continue

    # Final check relative to CWD without escaping CWD
    try:
        cwd_resolved = Path.cwd().resolve()
        cwd_candidate = (cwd_resolved / raw_path).resolve()
        cwd_candidate.relative_to(cwd_resolved)
        if cwd_candidate.exists() and cwd_candidate.is_file():
            return cwd_candidate
    except (OSError, ValueError):
        pass

    return None


def load_image_bytes(
    image_path: str | Path | None,
    upload_dir: str | Path | None = None,
) -> Optional[bytes]:
    """Read image bytes safely and normalize orientation to PNG bytes for consistent embedding."""
    resolved = resolve_image_path(image_path, upload_dir=upload_dir)
    if resolved is None:
        return None
    try:
        with Image.open(resolved) as img:
            normalized = ImageOps.exif_transpose(img).convert("RGB")
            buf = io.BytesIO()
            normalized.save(buf, format="PNG")
            return buf.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Failed to load image %s: %s", resolved, exc)
        return None


def get_image_dimensions(image_bytes: bytes | None) -> tuple[Optional[int], Optional[int]]:
    """Return (width, height) of encoded image bytes, or (None, None) on failure."""
    if not image_bytes:
        return None, None
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            return img.size
    except (UnidentifiedImageError, OSError, ValueError):
        return None, None


def normalize_bounding_box(
    raw_box: Any,
    img_width: int,
    img_height: int,
) -> Optional[tuple[int, int, int, int]]:
    """Normalize [x1, y1, x2, y2], polygon [[x,y], ...], or [0..1] coords into clamped pixels."""
    if not raw_box or img_width <= 0 or img_height <= 0:
        return None

    try:
        # Handle polygon list of [x, y] pairs
        if (
            isinstance(raw_box, Sequence)
            and not isinstance(raw_box, (str, bytes))
            and len(raw_box) >= 3
            and isinstance(raw_box[0], Sequence)
        ):
            xs = [float(pt[0]) for pt in raw_box if len(pt) >= 2]
            ys = [float(pt[1]) for pt in raw_box if len(pt) >= 2]
            if not xs or not ys:
                return None
            coords = [min(xs), min(ys), max(xs), max(ys)]
        elif isinstance(raw_box, Sequence) and not isinstance(raw_box, (str, bytes)):
            flat = [float(v) for v in raw_box]
            if len(flat) == 4:
                coords = flat
            elif len(flat) >= 8 and len(flat) % 2 == 0:
                xs = flat[0::2]
                ys = flat[1::2]
                coords = [min(xs), min(ys), max(xs), max(ys)]
            else:
                return None
        else:
            return None
    except (TypeError, ValueError, IndexError):
        return None

    x1, y1, x2, y2 = coords
    # Detect normalized [0..1] coordinates when image is substantially larger than 1px
    if (
        0.0 <= x1 <= 1.0
        and 0.0 <= y1 <= 1.0
        and 0.0 <= x2 <= 1.0
        and 0.0 <= y2 <= 1.0
        and (x2 <= 1.0 and y2 <= 1.0)
        and (img_width > 20 and img_height > 20)
        and (x2 - x1) <= 1.0
        and (y2 - y1) <= 1.0
        and any(0.0 < v < 1.0 for v in (x1, y1, x2, y2))
    ):
        x1 *= img_width
        x2 *= img_width
        y1 *= img_height
        y2 *= img_height

    # Ensure proper ordering
    left, right = sorted((x1, x2))
    top, bottom = sorted((y1, y2))

    # Clamp to image bounds
    ix1 = max(0, min(img_width - 1, int(round(left))))
    iy1 = max(0, min(img_height - 1, int(round(top))))
    ix2 = max(0, min(img_width - 1, int(round(right))))
    iy2 = max(0, min(img_height - 1, int(round(bottom))))

    if ix2 <= ix1 or iy2 <= iy1:
        return None

    return ix1, iy1, ix2, iy2


def annotate_image(
    image: Image.Image,
    boxes: Iterable[BoundingBoxEvidence | dict[str, Any]],
) -> Image.Image:
    """Return a new annotated RGB PIL Image with color-coded bounding boxes and labels."""
    base = ImageOps.exif_transpose(image).convert("RGBA")
    width, height = base.size

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    outline_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    outline_draw = ImageDraw.Draw(outline_layer)

    stroke_width = max(2, min(width, height) // 180)
    font = ImageFont.load_default()

    for idx, item in enumerate(boxes):
        if isinstance(item, BoundingBoxEvidence):
            raw_box = item.bounding_box
            status = item.status
            label = item.label or item.field or f"Box {idx + 1}"
        elif isinstance(item, dict):
            raw_box = item.get("bounding_box")
            status = str(item.get("status") or "PENDING")
            label = str(item.get("label") or item.get("field") or f"Box {idx + 1}")
        else:
            continue

        norm_box = normalize_bounding_box(raw_box, width, height)
        if norm_box is None:
            continue

        x1, y1, x2, y2 = norm_box
        r, g, b = get_status_rgb(status)

        # Semi-transparent fill
        overlay_draw.rectangle([x1, y1, x2, y2], fill=(r, g, b, 38))
        # Crisp solid border
        outline_draw.rectangle([x1, y1, x2, y2], outline=(r, g, b, 255), width=stroke_width)

        # Draw compact label tag above box (or inside top-left if near image top edge)
        tag_text = f"{label} [{status}]"
        try:
            text_bbox = outline_draw.textbbox((0, 0), tag_text, font=font)
            tw = text_bbox[2] - text_bbox[0]
            th = text_bbox[3] - text_bbox[1]
        except Exception:
            tw = len(tag_text) * 6
            th = 10

        pad_x = 4
        pad_y = 2
        tag_w = tw + pad_x * 2
        tag_h = th + pad_y * 2

        tag_x1 = max(0, min(x1, max(0, width - tag_w - 1)))
        tag_y1 = y1 - tag_h - 2 if y1 >= tag_h + 2 else y1 + 2
        tag_x2 = min(width - 1, tag_x1 + tag_w)
        tag_y2 = min(height - 1, tag_y1 + tag_h)

        outline_draw.rectangle([tag_x1, tag_y1, tag_x2, tag_y2], fill=(r, g, b, 230))
        outline_draw.text((tag_x1 + pad_x, tag_y1 + pad_y), tag_text, fill=(255, 255, 255, 255), font=font)

    combined = Image.alpha_composite(base, overlay)
    combined = Image.alpha_composite(combined, outline_layer)
    return combined.convert("RGB")


def create_annotated_image_bytes(
    image_source: bytes | str | Path | None,
    boxes: Iterable[BoundingBoxEvidence | dict[str, Any]],
    upload_dir: str | Path | None = None,
    output_path: str | Path | None = None,
) -> Optional[bytes]:
    """Create annotated PNG bytes from image bytes or file path without altering original file."""
    if image_source is None:
        return None

    try:
        if isinstance(image_source, (bytes, bytearray)):
            img_stream = io.BytesIO(bytes(image_source))
            with Image.open(img_stream) as pil_img:
                annotated = annotate_image(pil_img, boxes)
        else:
            resolved = resolve_image_path(image_source, upload_dir=upload_dir)
            if resolved is None:
                return None
            with Image.open(resolved) as pil_img:
                annotated = annotate_image(pil_img, boxes)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Unable to annotate image: %s", exc)
        return None

    out_buf = io.BytesIO()
    annotated.save(out_buf, format="PNG")
    png_bytes = out_buf.getvalue()

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(png_bytes)

    return png_bytes
