"""Shared styling constants, status colors, and safe text helpers for PDF and DOCX reports."""

from __future__ import annotations

import re
from typing import Tuple

# Core palette (Slate + semantic compliance colors matching the frontend UI)
BRAND_PRIMARY_HEX = "#0F172A"      # Slate 900
BRAND_SECONDARY_HEX = "#334155"    # Slate 700
BORDER_COLOR_HEX = "#CBD5E1"       # Slate 300
SURFACE_ALT_HEX = "#F8FAFC"        # Slate 50
TEXT_PRIMARY_HEX = "#0F172A"
TEXT_MUTED_HEX = "#475569"         # Slate 600

STATUS_COLORS: dict[str, dict[str, str]] = {
    "PASS": {
        "hex": "#047857",          # Emerald 700
        "bg_hex": "#ECFDF5",       # Emerald 50
        "box_hex": "#10B981",      # Emerald 500
    },
    "FAIL": {
        "hex": "#B91C1C",          # Red 700
        "bg_hex": "#FEF2F2",       # Red 50
        "box_hex": "#EF4444",      # Red 500
    },
    "NEEDS_REVIEW": {
        "hex": "#B45309",          # Amber 700
        "bg_hex": "#FFFBEB",       # Amber 50
        "box_hex": "#F59E0B",      # Amber 500
    },
    "PENDING": {
        "hex": "#475569",          # Slate 600
        "bg_hex": "#F1F5F9",       # Slate 100
        "box_hex": "#64748B",      # Slate 500
    },
    "NOT_PERMITTED": {
        "hex": "#B91C1C",
        "bg_hex": "#FEF2F2",
        "box_hex": "#EF4444",
    },
    "REQUIRES_VERIFICATION": {
        "hex": "#B45309",
        "bg_hex": "#FFFBEB",
        "box_hex": "#F59E0B",
    },
    "PERMITTED": {
        "hex": "#047857",
        "bg_hex": "#ECFDF5",
        "box_hex": "#10B981",
    },
}

_STATUS_RGB_MAP: dict[str, Tuple[int, int, int]] = {
    "PASS": (16, 185, 129),
    "PERMITTED": (16, 185, 129),
    "FAIL": (239, 68, 68),
    "NOT_PERMITTED": (239, 68, 68),
    "NEEDS_REVIEW": (245, 158, 11),
    "REQUIRES_VERIFICATION": (245, 158, 11),
    "PENDING": (100, 116, 139),
}

_COMPLIANCE_STATUS_MAP: dict[str, str] = {
    "PASS": "PASS",
    "COMPLIANT": "PASS",
    "VALID": "PASS",
    "FAIL": "FAIL",
    "NON_COMPLIANT": "FAIL",
    "ERROR": "FAIL",
    "INVALID": "FAIL",
    "NEEDS_REVIEW": "NEEDS_REVIEW",
    "WARNING": "NEEDS_REVIEW",
    "LOW_CONFIDENCE": "NEEDS_REVIEW",
    "REQUIRES_VERIFICATION": "NEEDS_REVIEW",
    "PENDING": "PENDING",
}

_XML_ILLEGAL_CHARS_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f]"
)


def normalize_compliance_outcome(value: str | None) -> str:
    """Map stored compliance status enums to standardized PASS/FAIL/NEEDS_REVIEW/PENDING."""
    if not value:
        return "PENDING"
    key = str(value).strip().upper()
    return _COMPLIANCE_STATUS_MAP.get(key, key if key in _STATUS_RGB_MAP else "PENDING")


def get_status_hex(status: str | None, key: str = "hex") -> str:
    """Return hex color string for a status token."""
    norm = (status or "PENDING").strip().upper()
    entry = STATUS_COLORS.get(norm) or STATUS_COLORS["PENDING"]
    return entry.get(key, STATUS_COLORS["PENDING"]["hex"])


def get_status_rgb(status: str | None) -> Tuple[int, int, int]:
    """Return RGB 3-tuple for Pillow bounding box drawing."""
    norm = (status or "PENDING").strip().upper()
    return _STATUS_RGB_MAP.get(norm, (59, 130, 246))


def sanitize_for_xml(text: object) -> str:
    """Strip control characters disallowed in XML/DOCX."""
    if text is None:
        return ""
    return _XML_ILLEGAL_CHARS_RE.sub("", str(text))


def sanitize_for_pdf(text: object) -> str:
    """Normalize text for built-in Helvetica WinAnsi PDF fonts without losing meaning."""
    cleaned = sanitize_for_xml(text)
    if not cleaned:
        return ""
    replacements = {
        "\u20b9": "Rs. ",   # Rupee symbol
        "\u2014": "-",      # Em dash
        "\u2013": "-",      # En dash
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    # Replace any remaining characters outside Latin-1 safely so Type1 fonts never render tofu
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")
