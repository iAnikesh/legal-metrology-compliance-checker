"""
Rule engine entry point.

Orchestrates rule loading, applicability filtering, and evaluation.
The LLM must never make compliance decisions — this module is deterministic Python only.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from .applicability import filter_applicable_rules
from .evaluator import evaluate_rule
from .rule_loader import load_all_rules
from .versioning import select_rule_version

logger = logging.getLogger(__name__)


def run_compliance_check(
    extracted_fields: dict[str, Any],
    category: str,
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    """
    Run all applicable compliance checks against extracted fields.

    Args:
        extracted_fields: Dict mapping field names to extracted values.
        category: Product category string (e.g. "food").
        as_of: Date for rule version selection. Defaults to today.

    Returns:
        List of compliance result dicts, one per applicable rule.
    """
    if as_of is None:
        as_of = date.today()

    all_rules = load_all_rules()
    applicable = filter_applicable_rules(
        all_rules,
        category=category,
        as_of=as_of,
        extracted_fields=extracted_fields,
    )

    results: list[dict[str, Any]] = []
    for rule_def in applicable:
        versioned = select_rule_version(rule_def, as_of=as_of)
        if versioned is None:
            logger.debug("No approved version for rule %s on %s", rule_def.get("id"), as_of)
            continue
        result = evaluate_rule(versioned, extracted_fields)
        results.append(result)

    return results


def overall_status(results: list[dict[str, Any]]) -> str:
    """
    Derive overall compliance status from individual rule results.

    FAIL if any rule FAILs.
    NEEDS_REVIEW if any rule is NEEDS_REVIEW and none FAIL.
    PASS only if all rules PASS.
    """
    statuses = {r["status"] for r in results}
    if "FAIL" in statuses:
        return "FAIL"
    if "NEEDS_REVIEW" in statuses:
        return "NEEDS_REVIEW"
    return "PASS"
