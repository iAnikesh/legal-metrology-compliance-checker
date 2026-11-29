"""Integration tests for the rule engine."""

from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from app.rules.engine import overall_status, run_compliance_check

_MOCK_RULES = [
    {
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
    },
    {
        "id": "LM-MFR-001",
        "rule_number": "6(1)(a)",
        "description": "Manufacturer address must be declared.",
        "category": ["food"],
        "field": "manufacturer_address",
        "effective_from": "2011-04-01",
        "effective_to": None,
        "validation": {"type": "field_present"},
        "source": {"name": "LMPCR 2011", "url": ""},
        "approval": {"status": "approved"},
        "version": "1.0",
    },
]


def test_all_fields_present_returns_pass():
    fields = {"mrp": "Rs. 40", "manufacturer_address": "Example Street, Mumbai"}
    with patch("app.rules.engine.load_all_rules", return_value=_MOCK_RULES):
        results = run_compliance_check(fields, category="food", as_of=date(2026, 1, 1))
    assert all(r["status"] == "PASS" for r in results)


def test_missing_mrp_returns_fail():
    fields = {"manufacturer_address": "Example Street, Mumbai"}
    with patch("app.rules.engine.load_all_rules", return_value=_MOCK_RULES):
        results = run_compliance_check(fields, category="food", as_of=date(2026, 1, 1))
    mrp_result = next(r for r in results if r["rule_id"] == "LM-MRP-001")
    assert mrp_result["status"] == "FAIL"


def test_missing_manufacturer_address_returns_fail():
    fields = {"mrp": "Rs. 40"}
    with patch("app.rules.engine.load_all_rules", return_value=_MOCK_RULES):
        results = run_compliance_check(fields, category="food", as_of=date(2026, 1, 1))
    addr_result = next(r for r in results if r["rule_id"] == "LM-MFR-001")
    assert addr_result["status"] == "FAIL"


def test_unsupported_category_returns_no_results():
    fields = {"mrp": "Rs. 40"}
    with patch("app.rules.engine.load_all_rules", return_value=_MOCK_RULES):
        results = run_compliance_check(fields, category="textile", as_of=date(2026, 1, 1))
    assert results == []


def test_overall_status_all_pass():
    results = [{"status": "PASS"}, {"status": "PASS"}]
    assert overall_status(results) == "PASS"


def test_overall_status_any_fail():
    results = [{"status": "PASS"}, {"status": "FAIL"}]
    assert overall_status(results) == "FAIL"


def test_overall_status_needs_review():
    results = [{"status": "PASS"}, {"status": "NEEDS_REVIEW"}]
    assert overall_status(results) == "NEEDS_REVIEW"


def test_overall_status_fail_beats_needs_review():
    results = [{"status": "NEEDS_REVIEW"}, {"status": "FAIL"}]
    assert overall_status(results) == "FAIL"


def test_real_rules_dir_loads_and_evaluates():
    fields = {
        "manufacturer_address": "Example Foods, Mumbai",
        "generic_name": "Biscuits",
        "net_quantity": "100 g",
        "manufacturing_date": "10/2026",
        "mrp": "Rs. 40",
        "consumer_care": "support@example.com",
        "best_before_date": "12/2026",
        "is_imported": "false",
    }
    results = run_compliance_check(fields, category="food", as_of=date(2026, 1, 1))
    assert len(results) == 11
    by_id = {r["rule_id"]: r["status"] for r in results}
    for high_id in ("LM-MFR-001", "LM-GNM-001", "LM-NQT-001", "LM-MFD-001", "LM-MRP-001", "LM-CCR-001", "LM-BBD-001"):
        assert by_id[high_id] == "PASS"
    for manual_id in ("LM-PDP-001", "LM-LTS-001", "LM-LEG-001", "LM-ALT-001"):
        assert by_id[manual_id] == "NEEDS_REVIEW"
    assert overall_status(results) == "NEEDS_REVIEW"


def test_missing_consumer_care_fails_on_real_rules():
    fields = {
        "manufacturer_address": "Example Foods, Mumbai",
        "generic_name": "Biscuits",
        "net_quantity": "100 g",
        "manufacturing_date": "10/2026",
        "mrp": "Rs. 40",
    }
    results = run_compliance_check(fields, category="food", as_of=date(2026, 1, 1))
    ccr = next(r for r in results if r["rule_id"] == "LM-CCR-001")
    assert ccr["status"] == "FAIL"
    assert overall_status(results) == "FAIL"


def test_invalid_quantity_regex_fails():
    quantity_rule = {
        "id": "LM-NQT-REGEX",
        "rule_number": "6(1)(c)",
        "description": "Net quantity must include unit.",
        "category": ["food"],
        "field": "net_quantity",
        "effective_from": "2011-04-01",
        "effective_to": None,
        "validation": {"type": "regex_match", "pattern": r"^\d+(\.\d+)?\s*(g|kg|ml|l|units?)$"},
        "source": {"name": "LMPCR 2011", "url": ""},
        "approval": {"status": "approved"},
        "version": "1.0",
    }
    with patch("app.rules.engine.load_all_rules", return_value=[quantity_rule]):
        results = run_compliance_check({"net_quantity": "invalid"}, category="food", as_of=date(2026, 1, 1))
    assert results[0]["status"] == "FAIL"
