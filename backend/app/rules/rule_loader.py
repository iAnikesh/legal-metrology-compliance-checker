"""
Rule loader.

Loads YAML rule definitions from the data/rules/ directory.
Rules are not cached between calls to allow live updates during development.
In production, wrap with a cache layer if needed.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_DEFAULT_RULES_DIR = Path(__file__).resolve().parents[3] / "data" / "rules"


def load_all_rules(rules_dir: Path | str | None = None) -> list[dict[str, Any]]:
    """
    Load all YAML rule files from the rules directory.

    Args:
        rules_dir: Path to the directory containing rule YAML files.
                   Defaults to data/rules/ relative to the project root.

    Returns:
        List of rule dicts. Invalid files are skipped with a warning.
    """
    directory = Path(rules_dir) if rules_dir else _DEFAULT_RULES_DIR

    if not directory.exists():
        logger.warning("Rules directory not found: %s", directory)
        return []

    rules: list[dict[str, Any]] = []
    for yaml_file in sorted(directory.glob("*.yaml")):
        rule = _load_yaml_file(yaml_file)
        if rule is not None:
            rules.append(rule)

    logger.debug("Loaded %d rules from %s", len(rules), directory)
    return rules


def _load_yaml_file(path: Path) -> dict[str, Any] | None:
    """Load a single YAML file, returning None on error."""
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not isinstance(data, dict):
            logger.warning("Rule file %s does not contain a mapping. Skipped.", path)
            return None
        return data
    except yaml.YAMLError as exc:
        logger.warning("YAML parse error in %s: %s. Skipped.", path, exc)
        return None
    except OSError as exc:
        logger.warning("Cannot read %s: %s. Skipped.", path, exc)
        return None
