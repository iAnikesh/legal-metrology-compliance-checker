"""Tests for the ingredient screening pipeline."""

import pytest
from app.ingredients.screening import screen_ingredients
from app.ingredients.service import run_ingredient_screening

_MOCK_DB = [
    {
        "standardized_name": "Potassium Bromate",
        "ins_number": None,
        "synonyms": ["potassium bromate", "INS 924", "E924"],
        "regulatory_status": [
            {"region": "india", "status": "NOT_PERMITTED", "source": "FSSAI", "source_url": "", "verified_at": "2026-11-29"},
            {"region": "eu", "status": "NOT_PERMITTED", "source": "EU", "source_url": "", "verified_at": "2026-11-29"},
        ],
    },
    {
        "standardized_name": "Titanium Dioxide",
        "ins_number": "INS 171",
        "synonyms": ["titanium dioxide", "INS 171", "E171"],
        "regulatory_status": [
            {"region": "india", "status": "PERMITTED", "source": "FSSAI", "source_url": "", "verified_at": "2026-11-29"},
            {"region": "eu", "status": "NOT_PERMITTED", "source": "EU", "source_url": "", "verified_at": "2026-11-29"},
        ],
    },
]


def test_group_a_ingredient_detected():
    results = screen_ingredients(["Potassium Bromate"], _MOCK_DB)
    assert len(results) == 1
    assert results[0]["group"] == "A"
    assert results[0]["standardized_name"] == "Potassium Bromate"


def test_group_b_ingredient_detected():
    results = screen_ingredients(["Titanium Dioxide"], _MOCK_DB)
    assert len(results) == 1
    assert results[0]["group"] == "B"


def test_synonym_matching_e171():
    results = screen_ingredients(["E171"], _MOCK_DB)
    assert len(results) == 1
    assert results[0]["standardized_name"] == "Titanium Dioxide"


def test_unmatched_ingredient_not_returned():
    results = screen_ingredients(["Table Salt"], _MOCK_DB)
    assert results == []


def test_empty_ingredient_list():
    results = screen_ingredients([], _MOCK_DB)
    assert results == []


def test_empty_string_skipped():
    results = screen_ingredients(["", "   "], _MOCK_DB)
    assert results == []


def test_real_additives_service():
    results = run_ingredient_screening(["Potassium Bromate", "INS 171"])
    assert len(results) == 2
    assert results[0]["group"] == "A"
    assert results[1]["group"] == "B"
