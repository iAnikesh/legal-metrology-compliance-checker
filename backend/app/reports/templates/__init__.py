"""Report templates, schemas, and shared visual styling definitions."""

from .report_schema import (
    DEFAULT_APPLICATION_NAME,
    OFFICIAL_DISCLAIMER,
    BoundingBoxEvidence,
    ComplianceSummary,
    DeclarationItem,
    EvidenceImageItem,
    IngredientScreeningItem,
    ProductInfo,
    ReportData,
    ReportHeader,
    RuleResultItem,
)
from .styles import (
    STATUS_COLORS,
    get_status_hex,
    get_status_rgb,
    normalize_compliance_outcome,
    sanitize_for_pdf,
    sanitize_for_xml,
)

__all__ = [
    "DEFAULT_APPLICATION_NAME",
    "OFFICIAL_DISCLAIMER",
    "BoundingBoxEvidence",
    "ComplianceSummary",
    "DeclarationItem",
    "EvidenceImageItem",
    "IngredientScreeningItem",
    "ProductInfo",
    "ReportData",
    "ReportHeader",
    "RuleResultItem",
    "STATUS_COLORS",
    "get_status_hex",
    "get_status_rgb",
    "normalize_compliance_outcome",
    "sanitize_for_pdf",
    "sanitize_for_xml",
]
