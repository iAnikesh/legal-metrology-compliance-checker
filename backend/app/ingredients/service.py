"""
Ingredient screening service.

Public interface for the ingredients module.
The backend calls run_ingredient_screening() — no other module imports
internal submodules directly.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .screening import screen_ingredients

logger = logging.getLogger(__name__)

_DEFAULT_ADDITIVES_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "additives" / "additives.json"
)


def run_ingredient_screening(
    raw_ingredients: list[str],
    additives_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """
    Screen ingredients and return structured results.

    Args:
        raw_ingredients: List of ingredient name strings from the label.
        additives_path: Path to additives.json. Defaults to data/additives/additives.json.

    Returns:
        List of screening result dicts. Only matched ingredients are returned.
    """
    path = Path(additives_path) if additives_path else _DEFAULT_ADDITIVES_PATH
    additive_db = _load_additive_db(path)
    return screen_ingredients(raw_ingredients, additive_db)


def _load_additive_db(path: Path) -> list[dict[str, Any]]:
    """Load additives.json, returning an empty list on failure."""
    if not path.exists():
        logger.warning("Additives database not found at %s", path)
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            logger.warning("additives.json must be a JSON array. Got %s.", type(data).__name__)
            return []
        return data
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to load additives database: %s", exc)
        return []
