"""
Ingredient screening pipeline.

Screens a list of raw ingredient names against the additive database
and returns structured screening results.
"""

from __future__ import annotations

import logging
from typing import Any

from .classifier import classify_additive
from .normalizer import find_matching_additive, normalize_ingredient_name

logger = logging.getLogger(__name__)


def screen_ingredients(
    raw_ingredients: list[str],
    additive_db: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Screen a list of raw ingredient strings against the additive database.

    Args:
        raw_ingredients: List of ingredient name strings from OCR/extraction.
        additive_db: Loaded additive records from additives.json.

    Returns:
        List of screening result dicts for matched ingredients only.
        Unmatched ingredients are not included (no false positives).
    """
    results: list[dict[str, Any]] = []

    for raw in raw_ingredients:
        if not raw or not raw.strip():
            continue

        normalized = normalize_ingredient_name(raw)
        additive = find_matching_additive(normalized, additive_db)

        if additive is None:
            logger.debug("No additive match for '%s'", raw)
            continue

        group = classify_additive(additive)
        statuses = additive.get("regulatory_status", [])

        result: dict[str, Any] = {
            "raw_name": raw,
            "standardized_name": additive.get("standardized_name"),
            "ins_number": additive.get("ins_number"),
            "group": group,
            "regional_status": {
                s["region"]: {
                    "status": s.get("status"),
                    "source": s.get("source"),
                    "source_url": s.get("source_url"),
                    "verified_at": s.get("verified_at"),
                }
                for s in statuses
            },
            "evidence_text": raw,
        }
        results.append(result)

    return results
