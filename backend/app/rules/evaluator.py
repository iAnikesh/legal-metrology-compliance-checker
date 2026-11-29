"""
Per-rule evaluation.

Decides PASS, FAIL, or NEEDS_REVIEW for a single versioned rule
against the extracted fields. The LLM must never be called here.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .validators import validate_field


def evaluate_rule(
    versioned_rule: dict[str, Any],
    extracted_fields: dict[str, Any],
) -> dict[str, Any]:
    """
    Evaluate one versioned rule against the extracted fields.

    Args:
        versioned_rule: A fully resolved rule dict (approved, correct version).
        extracted_fields: Dict of field_name -> extracted value (str or None).

    Returns:
        Compliance result dict with status, message, evidence, and provenance.
    """
    rule_id = versioned_rule.get("id", "UNKNOWN")
    rule_number = versioned_rule.get("rule_number", "")
    description = versioned_rule.get("description", "")
    field_name = versioned_rule.get("field", "")
    validation_cfg = versioned_rule.get("validation", {})
    source_info = versioned_rule.get("source", {})
    version = versioned_rule.get("version", "1.0")
    effective_from = versioned_rule.get("effective_from", "")

    raw_value = extracted_fields.get(field_name)
    confidence = extracted_fields.get(f"{field_name}_confidence")

    validation_result = validate_field(
        value=raw_value,
        confidence=confidence,
        validation_cfg=validation_cfg,
    )

    return {
        "rule_id": rule_id,
        "rule_number": rule_number,
        "field": field_name,
        "status": validation_result["status"],
        "message": validation_result["message"],
        "confidence": validation_result.get("confidence"),
        "source_text": str(raw_value) if raw_value is not None else None,
        "evidence": {"extracted_value": raw_value},
        "rule_version": version,
        "rule_description": description,
        "source": source_info.get("name", ""),
        "source_url": source_info.get("url", ""),
        "effective_from": effective_from,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }
