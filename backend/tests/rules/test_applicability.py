"""Tests for rule applicability filtering."""

from datetime import date

import pytest
from app.rules.applicability import filter_applicable_rules

_APPROVED_FOOD_RULE = {
    "id": "LM-MRP-001",
    "category": ["food"],
    "field": "mrp",
    "effective_from": "2011-04-01",
    "effective_to": None,
    "validation": {"type": "field_present"},
    "approval": {"status": "approved"},
    "version": "1.0",
}

_PENDING_RULE = {
    "id": "LM-MRP-002",
    "category": ["food"],
    "field": "mrp",
    "effective_from": "2026-02-01",
    "effective_to": None,
    "validation": {"type": "field_present"},
    "approval": {"status": "pending"},
    "version": "2.0",
}

_EXPIRED_RULE = {
    "id": "LM-OLD-001",
    "category": ["food"],
    "field": "mrp",
    "effective_from": "2011-04-01",
    "effective_to": "2020-01-01",
    "validation": {"type": "field_present"},
    "approval": {"status": "approved"},
    "version": "1.0",
}


def test_approved_rule_included():
    result = filter_applicable_rules([_APPROVED_FOOD_RULE], category="food", as_of=date(2026, 1, 1))
    assert len(result) == 1


def test_pending_rule_excluded():
    result = filter_applicable_rules([_PENDING_RULE], category="food", as_of=date(2026, 6, 1))
    assert len(result) == 0


def test_wrong_category_excluded():
    result = filter_applicable_rules([_APPROVED_FOOD_RULE], category="textile", as_of=date(2026, 1, 1))
    assert len(result) == 0


def test_expired_rule_excluded():
    result = filter_applicable_rules([_EXPIRED_RULE], category="food", as_of=date(2026, 1, 1))
    assert len(result) == 0


def test_future_rule_excluded():
    result = filter_applicable_rules([_PENDING_RULE], category="food", as_of=date(2025, 1, 1))
    assert len(result) == 0


def test_unsupported_category_returns_empty():
    result = filter_applicable_rules([_APPROVED_FOOD_RULE], category="unknown_cat", as_of=date(2026, 1, 1))
    assert result == []


def test_rule_exception_excludes_rule():
    rule_with_exception = {
        **_APPROVED_FOOD_RULE,
        "exceptions": [{"field": "pack_type", "equals": "wholesale"}],
    }
    result = filter_applicable_rules(
        [rule_with_exception],
        category="food",
        as_of=date(2026, 1, 1),
        extracted_fields={"pack_type": "wholesale"},
    )
    assert result == []


def test_rule_exception_non_matching_keeps_rule():
    rule_with_exception = {
        **_APPROVED_FOOD_RULE,
        "exceptions": [{"field": "pack_type", "equals": "wholesale"}],
    }
    result = filter_applicable_rules(
        [rule_with_exception],
        category="food",
        as_of=date(2026, 1, 1),
        extracted_fields={"pack_type": "retail"},
    )
    assert len(result) == 1
