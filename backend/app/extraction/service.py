"""
Core extraction service.

Coordinates the end-to-end extraction workflow:
1. Combines multi-image OCR text into a single prompt.
2. Invokes the LLM provider once (or mock extractor).
3. Matches extracted declarations back to OCR bounding boxes (evidence matching).
4. Validates and normalizes field values.
5. Computes explainable confidence scores.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional, Union

from .llm_service import LLMService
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

logger = logging.getLogger(__name__)


class ExtractionService:
    """
    Main service coordinating OCR text aggregation, single LLM extraction call,
    evidence linking, and normalization.
    """

    def __init__(self, llm_service: Optional[LLMService] = None) -> None:
        self.llm_service = llm_service or LLMService()

    def extract_from_ocr(
        self,
        ocr_input: Union[OCRInput, dict[str, Any], list[dict[str, Any]], str],
    ) -> ExtractionResult:
        """
        Process OCR input, execute single LLM call, link bounding boxes, and return structured result.

        Args:
            ocr_input: May be an OCRInput model, dict matching OCRInput, list of image dicts,
                       or raw text string.

        Returns:
            ExtractionResult containing structured fields with evidence and normalized values.
        """
        standardized_input = self._standardize_ocr_input(ocr_input)
        combined_text = self._combine_ocr_text(standardized_input)

        if not combined_text.strip():
            logger.warning("No OCR text provided for extraction.")
            return ExtractionResult(
                fields={},
                ingredients=[],
                raw_ocr_text="",
                extraction_source="none",
            )

        # 1. Single LLM API Call
        raw_extraction, source_name = self.llm_service.extract_declarations(combined_text)

        # 2. Evidence Matching & Normalization
        fields: dict[str, ExtractedField] = {}
        for field_name, raw_item in self._iter_raw_fields(raw_extraction):
            extracted_field = self._process_field(
                field_name=field_name,
                raw_item=raw_item,
                ocr_input=standardized_input,
            )
            fields[field_name] = extracted_field

        # 3. Ingredients Processing
        ingredients: list[IngredientItem] = []
        for ing_item in raw_extraction.ingredients:
            if ing_item and ing_item.value:
                clean_val = normalize_text(ing_item.value)
                if clean_val:
                    evidence, conf = self._find_evidence(
                        source_text=ing_item.source_text or clean_val,
                        ocr_input=standardized_input,
                    )
                    ingredients.append(
                        IngredientItem(
                            value=ing_item.value,
                            normalized_value=clean_val,
                            source_text=ing_item.source_text,
                            confidence=conf,
                            evidence=evidence,
                        )
                    )

        return ExtractionResult(
            fields=fields,
            ingredients=ingredients,
            raw_ocr_text=combined_text,
            extraction_source=source_name,
        )

    def _process_field(
        self,
        field_name: str,
        raw_item: Optional[RawExtractedItem],
        ocr_input: OCRInput,
    ) -> ExtractedField:
        """Process a single declaration field: match evidence, normalize, and score confidence."""
        if not raw_item or not raw_item.value:
            return ExtractedField(
                field_name=field_name,
                value=None,
                normalized_value=None,
                source_text=None,
                confidence=0.0,
                evidence=None,
                is_supported_by_evidence=True,
                validation_status="VALID",
            )

        raw_val = raw_item.value
        source_text = raw_item.source_text or raw_val

        # Step A: Find visual evidence in OCR lines
        evidence, ocr_conf = self._find_evidence(source_text, ocr_input)
        has_evidence = evidence is not None

        # Step B: Normalize and validate value
        normalized_val, val_status, format_conf = self._normalize_field(field_name, raw_val)

        # Step C: Compute explainable confidence
        # Combines OCR line confidence, source matching, and format correctness
        if not has_evidence:
            final_conf = round(max(0.2, format_conf * 0.4), 2)
            val_status = "NEEDS_REVIEW"
        else:
            final_conf = round((ocr_conf * 0.6) + (format_conf * 0.4), 2)

        return ExtractedField(
            field_name=field_name,
            value=raw_val,
            normalized_value=normalized_val,
            source_text=source_text,
            confidence=final_conf,
            evidence=evidence,
            is_supported_by_evidence=has_evidence,
            validation_status=val_status,
        )

    def _normalize_field(
        self,
        field_name: str,
        raw_val: str,
    ) -> tuple[Optional[str], str, float]:
        """Apply type-specific normalization and format validity scoring."""
        if field_name == "mrp":
            norm, is_valid = normalize_mrp(raw_val)
            status = "VALID" if is_valid else "NEEDS_REVIEW"
            conf = 1.0 if is_valid else 0.5
            return norm or raw_val, status, conf

        if field_name == "net_quantity":
            norm, is_valid = normalize_net_quantity(raw_val)
            status = "VALID" if is_valid else "NEEDS_REVIEW"
            conf = 1.0 if is_valid else 0.6
            return norm or raw_val, status, conf

        if field_name in ("manufacturing_date", "packing_date", "best_before_date"):
            norm, is_valid = normalize_date(raw_val)
            status = "VALID" if is_valid else "NEEDS_REVIEW"
            conf = 1.0 if is_valid else 0.5
            return norm or raw_val, status, conf

        if field_name == "consumer_care_email":
            clean_email = extract_email(raw_val)
            is_valid = validate_email(clean_email)
            return clean_email or raw_val, "VALID" if is_valid else "NEEDS_REVIEW", 1.0 if is_valid else 0.5

        if field_name == "consumer_care_phone":
            clean_phone = extract_phone(raw_val)
            is_valid = validate_phone(clean_phone)
            return clean_phone or raw_val, "VALID" if is_valid else "NEEDS_REVIEW", 1.0 if is_valid else 0.5

        if field_name == "consumer_care":
            # Might be combined phone, email, address
            clean = normalize_text(raw_val)
            return clean, "VALID", 0.9

        # Standard text fields
        clean = normalize_text(raw_val)
        return clean, "VALID", 0.95

    def _find_evidence(
        self,
        source_text: str,
        ocr_input: OCRInput,
    ) -> tuple[Optional[Evidence], float]:
        """
        Locate the best matching OCR line across all images using exact, substring,
        or token overlap matching. Never hallucinates coordinates.
        """
        if not source_text or not ocr_input.images:
            return None, 0.0

        cleaned_needle = re.sub(r"[^\w\s]", "", source_text.lower()).strip()
        needle_tokens = set(cleaned_needle.split())

        best_evidence: Optional[Evidence] = None
        best_score = 0.0
        best_ocr_conf = 0.8

        for img in ocr_input.images:
            for line in img.lines:
                haystack = line.text
                cleaned_haystack = re.sub(r"[^\w\s]", "", haystack.lower()).strip()

                # Exact or full substring match
                if cleaned_needle in cleaned_haystack or cleaned_haystack in cleaned_needle:
                    score = 1.0
                else:
                    # Token overlap score
                    haystack_tokens = set(cleaned_haystack.split())
                    if needle_tokens and haystack_tokens:
                        intersection = needle_tokens.intersection(haystack_tokens)
                        score = len(intersection) / max(len(needle_tokens), len(haystack_tokens))
                    else:
                        score = 0.0

                if score > best_score and score >= 0.4:
                    best_score = score
                    best_ocr_conf = line.confidence
                    best_evidence = Evidence(
                        image_id=img.image_id,
                        bounding_box=line.bounding_box,
                        ocr_confidence=line.confidence,
                    )

        if best_evidence:
            return best_evidence, round(best_ocr_conf * best_score, 2)
        return None, 0.0

    def _standardize_ocr_input(
        self,
        ocr_input: Union[OCRInput, dict[str, Any], list[dict[str, Any]], str],
    ) -> OCRInput:
        """Convert various input representations into a typed OCRInput model."""
        if isinstance(ocr_input, OCRInput):
            return ocr_input

        if isinstance(ocr_input, str):
            # Plain string
            lines = [
                OCRLine(text=line.strip(), confidence=0.9)
                for line in ocr_input.splitlines()
                if line.strip()
            ]
            return OCRInput(
                engine="text_direct",
                images=[OCRImage(image_id="default-img", raw_text=ocr_input, lines=lines)],
            )

        if isinstance(ocr_input, list):
            # List of image dicts
            images = []
            for idx, item in enumerate(ocr_input):
                img_id = item.get("image_id", f"img-{idx}")
                raw_text = item.get("raw_text", "")
                lines = [
                    OCRLine(**line) if isinstance(line, dict) else OCRLine(text=str(line))
                    for line in item.get("lines", [])
                ]
                if not lines and raw_text:
                    lines = [OCRLine(text=l.strip()) for l in raw_text.splitlines() if l.strip()]
                images.append(OCRImage(image_id=img_id, raw_text=raw_text, lines=lines))
            return OCRInput(engine="paddleocr", images=images)

        if isinstance(ocr_input, dict):
            # Dict with images or raw_text
            if "images" in ocr_input:
                return OCRInput.model_validate(ocr_input)
            elif "raw_text" in ocr_input or "text" in ocr_input:
                text = ocr_input.get("raw_text") or ocr_input.get("text", "")
                return self._standardize_ocr_input(text)

        return OCRInput(engine="unknown", images=[])

    def _combine_ocr_text(self, ocr_input: OCRInput) -> str:
        """Combine OCR text from all panels into one string for single LLM call."""
        combined_parts: list[str] = []
        for img in ocr_input.images:
            if img.raw_text.strip():
                combined_parts.append(img.raw_text.strip())
            elif img.lines:
                lines_text = "\n".join(line.text.strip() for line in img.lines if line.text.strip())
                combined_parts.append(lines_text)

        return "\n\n".join(combined_parts)

    def _iter_raw_fields(self, raw: RawLLMExtraction):
        """Iterate over all standard declaration fields in RawLLMExtraction."""
        for field_name in (
            "manufacturer_name",
            "manufacturer_address",
            "packer_name",
            "packer_address",
            "importer_name",
            "importer_address",
            "generic_name",
            "net_quantity",
            "mrp",
            "manufacturing_date",
            "packing_date",
            "best_before_date",
            "country_of_origin",
            "consumer_care_phone",
            "consumer_care_email",
            "consumer_care_address",
            "consumer_care",
        ):
            val = getattr(raw, field_name, None)
            yield field_name, val
