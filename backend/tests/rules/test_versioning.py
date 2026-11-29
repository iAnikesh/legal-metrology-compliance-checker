"""Tests for rule version selection."""

from datetime import date

import pytest
from app.rules.versioning import select_rule_version

_SINGLE_VERSION_RULE = {
    "id": "LM-MRP-001",
    "rule_number": "6(1)",
    "description": "MRP must be declared.",
    "category": ["food"],
    "field": "mrp",
    "effective_from": "2011-04-01",
    "effective_to": None,
    "validation": {"type": "field_present"},
    "source": {"name": "LMPCR 2011", "url": ""},
    "approval": {"status": "approved"},
    "version": "1.0",
}

_PENDING_RULE = {
    **_SINGLE_VERSION_RULE,
    "approval": {"status": "pending"},
}


def test_single_version_approved_selected():
    result = select_rule_version(_SINGLE_VERSION_RULE, as_of=date(2026, 1, 1))
    assert result is not None
    assert result["id"] == "LM-MRP-001"


def test_single_version_pending_returns_none():
    result = select_rule_version(_PENDING_RULE, as_of=date(2026, 1, 1))
    assert result is None


def test_before_effective_from_returns_none():
    result = select_rule_version(_SINGLE_VERSION_RULE, as_of=date(2010, 1, 1))
    assert result is None


def test_multi_version_latest_selected():
    rule_with_versions = {
        "id": "LM-MRP-MULTI",
        "field": "mrp",
        "category": ["food"],
        "source": {"name": "LMPCR", "url": ""},
        "versions": [
            {
                "version": "1.0",
                "effective_from": "2011-04-01",
                "effective_to": "2026-01-31",
                "approval": {"status": "approved"},
                "validation": {"type": "field_present"},
                "rule_number": "6(1)",
                "description": "v1",
            },
            {
                "version": "2.0",
                "effective_from": "2026-02-01",
                "effective_to": None,
                "approval": {"status": "approved"},
                "validation": {"type": "field_present"},
                "rule_number": "6(1)",
                "description": "v2",
            },
        ],
    }
    result = select_rule_version(rule_with_versions, as_of=date(2026, 6, 1))
    assert result is not None
    assert result["version"] == "2.0"


def test_historical_version_selected_for_old_date():
    rule_with_versions = {
        "id": "LM-MRP-MULTI",
        "field": "mrp",
        "category": ["food"],
        "source": {"name": "LMPCR", "url": ""},
        "versions": [
            {
                "version": "1.0",
                "effective_from": "2011-04-01",
                "effective_to": "2026-01-31",
                "approval": {"status": "approved"},
                "validation": {"type": "field_present"},
                "rule_number": "6(1)",
                "description": "v1",
            },
            {
                "version": "2.0",
                "effective_from": "2026-02-01",
                "effective_to": None,
                "approval": {"status": "approved"},
                "validation": {"type": "field_present"},
                "rule_number": "6(1)",
                "description": "v2",
            },
        ],
    }
    result = select_rule_version(rule_with_versions, as_of=date(2025, 6, 1))
    assert result is not None
    assert result["version"] == "1.0"
