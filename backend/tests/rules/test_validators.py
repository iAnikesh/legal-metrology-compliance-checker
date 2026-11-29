"""Tests for field validators."""

import pytest
from app.rules.validators import validate_field


def test_field_present_pass():
    result = validate_field("Rs. 40", None, {"type": "field_present"})
    assert result["status"] == "PASS"


def test_field_present_fail_none():
    result = validate_field(None, None, {"type": "field_present"})
    assert result["status"] == "FAIL"


def test_field_present_fail_empty_string():
    result = validate_field("   ", None, {"type": "field_present"})
    assert result["status"] == "FAIL"


def test_field_present_low_confidence_needs_review():
    result = validate_field("Rs. 40", 0.4, {"type": "field_present"})
    assert result["status"] == "NEEDS_REVIEW"


def test_field_present_medium_confidence_needs_review():
    result = validate_field("Rs. 40", 0.6, {"type": "field_present"})
    assert result["status"] == "NEEDS_REVIEW"


def test_field_present_high_confidence_pass():
    result = validate_field("Rs. 40", 0.95, {"type": "field_present"})
    assert result["status"] == "PASS"


def test_regex_match_pass():
    result = validate_field("10/2026", None, {"type": "regex_match", "pattern": r"\d{2}/\d{4}"})
    assert result["status"] == "PASS"


def test_regex_match_fail():
    result = validate_field("bad date", None, {"type": "regex_match", "pattern": r"\d{2}/\d{4}"})
    assert result["status"] == "FAIL"


def test_regex_match_no_pattern():
    result = validate_field("some value", None, {"type": "regex_match"})
    assert result["status"] == "NEEDS_REVIEW"


def test_unknown_validation_type():
    result = validate_field("value", None, {"type": "unsupported_type"})
    assert result["status"] == "NEEDS_REVIEW"


def test_manual_review_returns_needs_review_with_reason():
    result = validate_field(
        "anything",
        0.99,
        {"type": "manual_review", "reason": "Manual inspection required."},
    )
    assert result["status"] == "NEEDS_REVIEW"
    assert result["message"] == "Manual inspection required."
