"""
Rule applicability filtering.

Filters the full rule list to those that apply to a given product category
and are in effect on a given date.
"""

from __future__ import annotations

from datetime import date
from typing import Any


def filter_applicable_rules(
    rules: list[dict[str, Any]],
    category: str,
    as_of: date,
    extracted_fields: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Return rules that apply to the given category and date.

    A rule is applicable when:
    - The product category appears in the rule's category list (case-insensitive).
    - effective_from <= as_of.
    - effective_to is null or >= as_of.
    - approval.status is "approved".
    - No configured exception matches extracted_fields.

    Args:
        rules: Full list of loaded rule dicts.
        category: Product category (e.g. "food").
        as_of: Evaluation date.
        extracted_fields: Optional extracted fields for exception checking.

    Returns:
        Filtered list of applicable rule dicts.
    """
    applicable: list[dict[str, Any]] = []

    for rule in rules:
        if not _category_matches(rule, category):
            continue
        if not _date_in_range(rule, as_of):
            continue
        if not _is_approved(rule):
            continue
        if _matches_exception(rule, extracted_fields or {}):
            continue
        applicable.append(rule)

    return applicable


def _category_matches(rule: dict[str, Any], category: str) -> bool:
    rule_categories = [c.lower() for c in rule.get("category", [])]
    return category.lower() in rule_categories


def _date_in_range(rule: dict[str, Any], as_of: date) -> bool:
    effective_from_str = rule.get("effective_from")
    effective_to_str = rule.get("effective_to")

    if not effective_from_str:
        return False

    try:
        effective_from = date.fromisoformat(effective_from_str)
    except ValueError:
        return False

    if as_of < effective_from:
        return False

    if effective_to_str:
        try:
            effective_to = date.fromisoformat(effective_to_str)
            if as_of > effective_to:
                return False
        except ValueError:
            pass

    return True


def _is_approved(rule: dict[str, Any]) -> bool:
    approval = rule.get("approval", {})
    return approval.get("status", "").lower() == "approved"


def _matches_exception(rule: dict[str, Any], extracted_fields: dict[str, Any]) -> bool:
    """Return True if any configured exception matches extracted_fields."""
    exceptions = rule.get("exceptions") or []
    for exc in exceptions:
        field = exc.get("field")
        if not field or field not in extracted_fields:
            continue
        val = str(extracted_fields[field]).strip().lower()
        if "equals" in exc and val == str(exc["equals"]).strip().lower():
            return True
    return False
