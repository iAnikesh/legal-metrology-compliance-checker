"""Tests for ingredient group classifier."""

import pytest
from app.ingredients.classifier import classify_additive

_GROUP_A_ADDITIVE = {
    "standardized_name": "Potassium Bromate",
    "regulatory_status": [
        {"region": "india", "status": "NOT_PERMITTED"},
        {"region": "eu", "status": "NOT_PERMITTED"},
    ],
}

_GROUP_B_ADDITIVE = {
    "standardized_name": "Titanium Dioxide",
    "regulatory_status": [
        {"region": "india", "status": "PERMITTED"},
        {"region": "eu", "status": "NOT_PERMITTED"},
    ],
}

_GROUP_C_ADDITIVE = {
    "standardized_name": "Common Salt",
    "regulatory_status": [
        {"region": "india", "status": "PERMITTED"},
        {"region": "eu", "status": "PERMITTED"},
        {"region": "usa", "status": "PERMITTED"},
    ],
}


def test_group_a_classification():
    assert classify_additive(_GROUP_A_ADDITIVE) == "A"


def test_group_b_classification():
    assert classify_additive(_GROUP_B_ADDITIVE) == "B"


def test_group_c_classification():
    assert classify_additive(_GROUP_C_ADDITIVE) == "C"


def test_requires_verification_is_group_b():
    additive = {
        "standardized_name": "Some Additive",
        "regulatory_status": [
            {"region": "india", "status": "PERMITTED"},
            {"region": "usa", "status": "REQUIRES_VERIFICATION"},
        ],
    }
    assert classify_additive(additive) == "B"
