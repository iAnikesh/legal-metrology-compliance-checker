"""
Pydantic schemas for the extraction module.

Defines input OCR formats, raw LLM extraction responses, validated field schemas,
and final structured extraction payloads with evidence references.
"""

from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class OCRLine(BaseModel):
    """A single line of text detected by OCR."""
    text: str
    confidence: float = 1.0
    bounding_box: Optional[list[float]] = None  # [x1, y1, x2, y2] or polygon coordinates


class OCRImage(BaseModel):
    """OCR results from a single image/panel."""
    image_id: str
    raw_text: str = ""
    lines: list[OCRLine] = []


class OCRInput(BaseModel):
    """Standardized OCR output passed from Vision to Extraction."""
    engine: str = "paddleocr"
    images: list[OCRImage] = []


class Evidence(BaseModel):
    """Visual evidence linking an extracted field back to the source image and OCR box."""
    image_id: Optional[str] = None
    bounding_box: Optional[list[float]] = None
    ocr_confidence: Optional[float] = None


class RawExtractedItem(BaseModel):
    """Single item as returned by the LLM containing value and matched source text."""
    value: Optional[str] = None
    source_text: Optional[str] = None


class ExtractedField(BaseModel):
    """Validated and normalized field with evidence and confidence."""
    field_name: str
    value: Optional[str] = None
    normalized_value: Optional[str] = None
    source_text: Optional[str] = None
    confidence: float = 0.0
    evidence: Optional[Evidence] = None
    is_supported_by_evidence: bool = True
    validation_status: str = "VALID"  # VALID | NEEDS_REVIEW | INVALID


class IngredientItem(BaseModel):
    """Single extracted ingredient."""
    value: str
    normalized_value: Optional[str] = None
    source_text: Optional[str] = None
    confidence: float = 1.0
    evidence: Optional[Evidence] = None


class RawLLMExtraction(BaseModel):
    """Schema expected directly from the LLM JSON response."""
    manufacturer_name: Optional[RawExtractedItem] = None
    manufacturer_address: Optional[RawExtractedItem] = None
    packer_name: Optional[RawExtractedItem] = None
    packer_address: Optional[RawExtractedItem] = None
    importer_name: Optional[RawExtractedItem] = None
    importer_address: Optional[RawExtractedItem] = None
    generic_name: Optional[RawExtractedItem] = None
    net_quantity: Optional[RawExtractedItem] = None
    mrp: Optional[RawExtractedItem] = None
    manufacturing_date: Optional[RawExtractedItem] = None
    packing_date: Optional[RawExtractedItem] = None
    best_before_date: Optional[RawExtractedItem] = None
    country_of_origin: Optional[RawExtractedItem] = None
    consumer_care_phone: Optional[RawExtractedItem] = None
    consumer_care_email: Optional[RawExtractedItem] = None
    consumer_care_address: Optional[RawExtractedItem] = None
    consumer_care: Optional[RawExtractedItem] = None
    ingredients: list[RawExtractedItem] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    """Final output returned by the Extraction Service."""
    fields: dict[str, ExtractedField] = Field(default_factory=dict)
    ingredients: list[IngredientItem] = Field(default_factory=list)
    raw_ocr_text: str = ""
    extraction_source: str = "mock"  # "gemini" | "openai" | "mock" | "regex"

    def to_rule_engine_dict(self) -> dict[str, Any]:
        """
        Convert structured fields into the dictionary format expected by the Rule Engine.
        Maps field values and appends '{field}_confidence' keys.
        """
        output: dict[str, Any] = {}
        for name, field in self.fields.items():
            val = field.normalized_value if field.normalized_value is not None else field.value
            output[name] = val
            output[f"{name}_confidence"] = field.confidence
        
        # Flatten combined manufacturer / consumer care if individual parts are present
        if "manufacturer_name" in self.fields and self.fields["manufacturer_name"].value:
            addr = self.fields.get("manufacturer_address")
            addr_str = f", {addr.value}" if addr and addr.value else ""
            output["manufacturer"] = f"{self.fields['manufacturer_name'].value}{addr_str}"
            output["manufacturer_confidence"] = self.fields["manufacturer_name"].confidence

        if "consumer_care_phone" in self.fields or "consumer_care_email" in self.fields:
            parts = []
            if self.fields.get("consumer_care_phone") and self.fields["consumer_care_phone"].value:
                parts.append(self.fields["consumer_care_phone"].value)
            if self.fields.get("consumer_care_email") and self.fields["consumer_care_email"].value:
                parts.append(self.fields["consumer_care_email"].value)
            if parts and not output.get("consumer_care"):
                output["consumer_care"] = "; ".join(parts)
                output["consumer_care_confidence"] = min(
                    self.fields.get("consumer_care_phone", ExtractedField(field_name="x", confidence=1.0)).confidence,
                    self.fields.get("consumer_care_email", ExtractedField(field_name="x", confidence=1.0)).confidence,
                )

        return output

    def get_ingredient_names(self) -> list[str]:
        """Return list of string names for ingredient screening."""
        return [
            ing.normalized_value or ing.value
            for ing in self.ingredients
            if ing.value and ing.value.strip()
        ]
