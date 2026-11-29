"""
Rule version selection.

Selects the correct approved rule version for a given as-of date.
Historical versions are never overwritten; each version has its own dict.
"""

from __future__ import annotations

from datetime import date
from typing import Any


def select_rule_version(
    rule: dict[str, Any],
    as_of: date,
) -> dict[str, Any] | None:
    """
    Select the most recent approved rule version effective on or before as_of.

    When a rule dict has a 'versions' list, pick the latest effective version.
    When there is no 'versions' list, treat the rule itself as a single version.

    Args:
        rule: A rule dict, possibly containing a 'versions' list.
        as_of: The evaluation date.

    Returns:
        The selected versioned rule dict, or None if none qualifies.
    """
    versions = rule.get("versions")

    if not versions:
        # Single-version rule — the rule dict is the version.
        if _version_is_active(rule, as_of) and _version_is_approved(rule):
            return rule
        return None

    # Multi-version: pick the latest version whose effective_from <= as_of.
    candidates = [
        v for v in versions
        if _version_is_active(v, as_of) and _version_is_approved(v)
    ]

    if not candidates:
        return None

    candidates.sort(key=lambda v: v.get("effective_from", ""), reverse=True)
    selected = dict(candidates[0])
    # Carry top-level rule metadata into the version dict.
    for key in ("id", "rule_number", "description", "category", "field", "source"):
        if key not in selected:
            selected[key] = rule.get(key)
    return selected


def _version_is_active(version: dict[str, Any], as_of: date) -> bool:
    effective_from_str = version.get("effective_from")
    effective_to_str = version.get("effective_to")

    if not effective_from_str:
        return False

    try:
        effective_from = date.fromisoformat(str(effective_from_str))
    except ValueError:
        return False

    if as_of < effective_from:
        return False

    if effective_to_str:
        try:
            effective_to = date.fromisoformat(str(effective_to_str))
            if as_of > effective_to:
                return False
        except ValueError:
            pass

    return True


def _version_is_approved(version: dict[str, Any]) -> bool:
    approval = version.get("approval", {})
    return approval.get("status", "").lower() == "approved"
