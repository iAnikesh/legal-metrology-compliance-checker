"""
Extraction module public interface.

Provides Google Gemini-powered and mock structured declaration extraction from OCR text
for packaged food commodities.
"""

from .llm_service import BaseLLMProvider, GeminiProvider, LLMService, MockLLMProvider
from .schemas import (
    Evidence,
    ExtractedField,
    ExtractionResult,
    IngredientItem,
    OCRImage,
    OCRInput,
    OCRLine,
    RawExtractedItem,
    RawLLMExtraction,
)
from .service import ExtractionService
from .validators import (
    extract_email,
    extract_phone,
    normalize_date,
    normalize_mrp,
    normalize_net_quantity,
    normalize_text,
    validate_email,
    validate_phone,
)

__all__ = [
    "BaseLLMProvider",
    "Evidence",
    "ExtractedField",
    "ExtractionResult",
    "ExtractionService",
    "GeminiProvider",
    "IngredientItem",
    "LLMService",
    "MockLLMProvider",
    "OCRImage",
    "OCRInput",
    "OCRLine",
    "RawExtractedItem",
    "RawLLMExtraction",
    "extract_email",
    "extract_phone",
    "normalize_date",
    "normalize_mrp",
    "normalize_net_quantity",
    "normalize_text",
    "validate_email",
    "validate_phone",
]
