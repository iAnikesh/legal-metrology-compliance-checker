"""
Field validators.

Each validator takes the raw extracted value and returns a status dict.
Validators are deterministic — no LLM calls.

Supported validation types:
- field_present: field must be non-empty
- regex_match: field value must match a regex pattern
"""

from __future__ import annotations

import re
from typing import Any

_LOW_CONFIDENCE_THRESHOLD = 0.5
_NEEDS_REVIEW_THRESHOLD = 0.75


def validate_field(
    value: Any,
    confidence: float | None,
    validation_cfg: dict[str, Any],
) -> dict[str, Any]:
    """
    Run the configured validator against a field value.

    Args:
        value: The extracted field value (str, None, or other).
        confidence: Extraction confidence score (0.0–1.0) or None.
        validation_cfg: Dict with at minimum a 'type' key.

    Returns:
        Dict with 'status' (PASS/FAIL/NEEDS_REVIEW) and 'message'.
    """
    # Low confidence triggers NEEDS_REVIEW regardless of value.
    if confidence is not None and confidence < _LOW_CONFIDENCE_THRESHOLD:
        return {
            "status": "NEEDS_REVIEW",
            "message": f"Extraction confidence {confidence:.2f} is below threshold {_LOW_CONFIDENCE_THRESHOLD}. Manual verification required.",
            "confidence": confidence,
        }

    validation_type = validation_cfg.get("type", "field_present")

    if validation_type == "field_present":
        return _validate_field_present(value, confidence)
    if validation_type == "regex_match":
        return _validate_regex_match(value, confidence, validation_cfg)
    if validation_type == "manual_review":
        return {
            "status": "NEEDS_REVIEW",
            "message": validation_cfg.get(
                "reason",
                "Cannot be reliably automated from available evidence. Manual inspection required.",
            ),
            "confidence": confidence,
        }

    # Unknown validator type — cannot reliably automate.
    return {
        "status": "NEEDS_REVIEW",
        "message": f"Unsupported validation type '{validation_type}'. Manual review required.",
        "confidence": confidence,
    }


def _validate_field_present(
    value: Any,
    confidence: float | None,
) -> dict[str, Any]:
    """Field must be non-None and non-empty after stripping whitespace."""
    is_present = value is not None and str(value).strip() != ""

    if not is_present:
        return {
            "status": "FAIL",
            "message": "Required field is absent or empty.",
            "confidence": confidence,
        }

    if confidence is not None and confidence < _NEEDS_REVIEW_THRESHOLD:
        return {
            "status": "NEEDS_REVIEW",
            "message": f"Field present but extraction confidence {confidence:.2f} is below {_NEEDS_REVIEW_THRESHOLD}. Verify manually.",
            "confidence": confidence,
        }

    return {
        "status": "PASS",
        "message": "Required field is present.",
        "confidence": confidence,
    }


def _validate_regex_match(
    value: Any,
    confidence: float | None,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Field value must match the configured regex pattern."""
    pattern = cfg.get("pattern")
    if not pattern:
        return {
            "status": "NEEDS_REVIEW",
            "message": "No regex pattern configured. Manual review required.",
            "confidence": confidence,
        }

    if value is None or str(value).strip() == "":
        return {
            "status": "FAIL",
            "message": "Required field is absent or empty.",
            "confidence": confidence,
        }

    if re.search(pattern, str(value), re.IGNORECASE):
        if confidence is not None and confidence < _NEEDS_REVIEW_THRESHOLD:
            return {
                "status": "NEEDS_REVIEW",
                "message": f"Pattern matched but confidence {confidence:.2f} is below {_NEEDS_REVIEW_THRESHOLD}.",
                "confidence": confidence,
            }
        return {
            "status": "PASS",
            "message": "Field value matches required pattern.",
            "confidence": confidence,
        }

    return {
        "status": "FAIL",
        "message": f"Field value does not match required pattern '{pattern}'.",
        "confidence": confidence,
    }
