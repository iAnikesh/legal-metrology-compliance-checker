"""
Ingredient name normalizer.

Normalizes raw ingredient strings from product labels for database lookup.
Uses RapidFuzz for fuzzy synonym matching against the additive database.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from rapidfuzz import fuzz, process

logger = logging.getLogger(__name__)

_FUZZY_THRESHOLD = 85  # Minimum score (0–100) to accept a match.


def normalize_ingredient_name(raw_name: str) -> str:
    """
    Normalize a raw ingredient name for consistent lookup.

    Steps:
    1. Lowercase.
    2. Strip leading/trailing whitespace.
    3. Collapse multiple spaces.
    4. Remove parenthetical content that is not an INS number.

    Args:
        raw_name: Raw ingredient string from OCR/extraction.

    Returns:
        Normalized name string.
    """
    name = raw_name.lower().strip()
    name = re.sub(r"\s+", " ", name)
    # Keep content that looks like an INS number, remove other parentheticals.
    name = re.sub(r"\((?!ins\s*\d).*?\)", "", name, flags=re.IGNORECASE).strip()
    return name


def find_matching_additive(
    normalized_name: str,
    additive_db: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """
    Find the best matching additive record using fuzzy synonym matching.

    Args:
        normalized_name: Normalized ingredient name.
        additive_db: List of additive dicts loaded from additives.json.

    Returns:
        Matching additive dict, or None if no match above threshold.
    """
    if not additive_db:
        return None

    # Build a flat map: synonym -> additive record.
    choices: dict[str, dict[str, Any]] = {}
    for additive in additive_db:
        for synonym in additive.get("synonyms", []):
            choices[synonym.lower()] = additive
        std_name = additive.get("standardized_name", "").lower()
        if std_name:
            choices[std_name] = additive
        ins = additive.get("ins_number")
        if ins:
            choices[ins.lower()] = additive

    if not choices:
        return None

    result = process.extractOne(
        normalized_name,
        choices.keys(),
        scorer=fuzz.WRatio,
        score_cutoff=_FUZZY_THRESHOLD,
    )

    if result is None:
        return None

    matched_key, score, _ = result
    logger.debug("Matched '%s' to '%s' with score %d", normalized_name, matched_key, score)
    return choices[matched_key]
