"""
Pydantic schemas for compliance API responses.
Shared across modules — do not modify from multiple branches independently.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class ComplianceResultSchema(BaseModel):
    rule_id: str
    rule_number: str
    field: str
    status: str  # PASS | FAIL | NEEDS_REVIEW
    message: str
    confidence: Optional[float] = None
    source_text: Optional[str] = None
    evidence: Optional[dict[str, Any]] = None
    rule_version: str
    rule_description: str
    source: str
    source_url: str
    effective_from: str
    evaluated_at: str


class ComplianceResponseSchema(BaseModel):
    scan_id: str
    overall_status: str  # PASS | FAIL | NEEDS_REVIEW
    results: list[ComplianceResultSchema]


class IngredientScreeningResultSchema(BaseModel):
    raw_name: str
    standardized_name: Optional[str] = None
    ins_number: Optional[str] = None
    group: str  # A | B | C
    regional_status: dict[str, Any]
    evidence_text: Optional[str] = None


class IngredientScreeningResponseSchema(BaseModel):
    scan_id: str
    ingredients: list[IngredientScreeningResultSchema]
