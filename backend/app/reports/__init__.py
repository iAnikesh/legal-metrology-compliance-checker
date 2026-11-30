"""Reports module — PDF & DOCX generation, bounding-box evidence annotation, and orchestration."""

from .annotations import (
    annotate_image,
    create_annotated_image_bytes,
    get_image_dimensions,
    load_image_bytes,
    normalize_bounding_box,
    resolve_image_path,
)
from .docx_generator import generate_docx_report
from .pdf_generator import generate_pdf_report
from .service import ReportService
from .templates import (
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
    "ReportService",
    "RuleResultItem",
    "annotate_image",
    "create_annotated_image_bytes",
    "generate_docx_report",
    "generate_pdf_report",
    "get_image_dimensions",
    "load_image_bytes",
    "normalize_bounding_box",
    "resolve_image_path",
]
