"""
Ingredient group classifier.

Assigns each matched additive to Group A, B, or C based on its
regional regulatory status.

Group A: Not permitted in India.
Group B: Permitted in India but restricted/not permitted in at least one other region.
Group C: No major regulatory difference identified.
"""

from __future__ import annotations

from typing import Any

_NOT_PERMITTED_STATUSES = {"NOT_PERMITTED", "BANNED", "PROHIBITED"}
_RESTRICTED_STATUSES = {"RESTRICTED", "REQUIRES_VERIFICATION", "UNDER_REVIEW"}


def classify_additive(additive: dict[str, Any]) -> str:
    """
    Classify an additive into Group A, B, or C.

    Args:
        additive: Additive dict with 'regulatory_status' list.

    Returns:
        "A", "B", or "C".
    """
    statuses = additive.get("regulatory_status", [])
    india_status = _get_region_status(statuses, "india")

    if india_status in _NOT_PERMITTED_STATUSES:
        return "A"

    other_regions = [s for s in statuses if s.get("region", "").lower() != "india"]
    for region_status in other_regions:
        status = region_status.get("status", "").upper()
        if status in _NOT_PERMITTED_STATUSES or status in _RESTRICTED_STATUSES:
            return "B"

    return "C"


def _get_region_status(
    statuses: list[dict[str, Any]],
    region: str,
) -> str:
    """Return the status string for a specific region, or empty string if not found."""
    for entry in statuses:
        if entry.get("region", "").lower() == region.lower():
            return entry.get("status", "").upper()
    return ""
