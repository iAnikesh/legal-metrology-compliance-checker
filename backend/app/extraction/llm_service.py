"""
Google Gemini LLM Provider integration for Legal Metrology declaration extraction.

Configured exclusively for Google Gemini with a deterministic mock provider fallback.
No OpenAI or secondary LLM SDKs are included.

Follows the single-call-per-scan rule and strictly enforces JSON validation.
"""

from __future__ import annotations

import json
import logging
import os
import re
from abc import ABC, abstractmethod
from typing import Any, Optional

from .prompts import EXTRACTION_SYSTEM_PROMPT, EXTRACTION_USER_PROMPT_TEMPLATE
from .schemas import RawExtractedItem, RawLLMExtraction

logger = logging.getLogger(__name__)

# Predefined demo scenarios for offline demonstration and testing without an API key
PREDEFINED_DEMO_SCENARIOS = {
    "biscuits": {
        "keywords": ["biscuit", "good day", "cookie", "cookies"],
        "data": {
            "manufacturer_name": {"value": "Britannia Industries Ltd", "source_text": "Manufactured by Britannia Industries Ltd"},
            "manufacturer_address": {"value": "Plot 10, Industrial Area", "source_text": "Plot 10, Industrial Area"},
            "packer_name": None,
            "packer_address": None,
            "importer_name": None,
            "importer_address": None,
            "generic_name": {"value": "Butter Cookies", "source_text": "Butter Cookies"},
            "net_quantity": {"value": "120 g", "source_text": "Net Weight: 120 g"},
            "mrp": {"value": "30.00", "source_text": "MRP Rs. 30.00 (incl of taxes)"},
            "manufacturing_date": {"value": "09/2026", "source_text": "PKD: 09/2026"},
            "packing_date": None,
            "best_before_date": {"value": "03/2027", "source_text": "Best Before 6 months from packaging"},
            "country_of_origin": {"value": "India", "source_text": "Product of India"},
            "consumer_care_phone": {"value": "1800-425-4444", "source_text": "Toll Free: 1800-425-4444"},
            "consumer_care_email": {"value": "feedback@britannia.com", "source_text": "Customer Care: feedback@britannia.com"},
            "consumer_care_address": None,
            "consumer_care": {"value": "feedback@britannia.com", "source_text": "Customer Care: feedback@britannia.com"},
            "ingredients": [
                {"value": "Wheat Flour", "source_text": "Wheat Flour"},
                {"value": "Sugar", "source_text": "Sugar"},
                {"value": "Butter", "source_text": "Butter"},
            ],
        },
    },
    "noodles": {
        "keywords": ["noodle", "noodles", "maggi"],
        "data": {
            "manufacturer_name": {"value": "Nestle India Limited", "source_text": "Manufactured by Nestle India Limited"},
            "manufacturer_address": {"value": "100/101, World Trade Centre, Barakhamba Lane, New Delhi", "source_text": "New Delhi"},
            "packer_name": None,
            "packer_address": None,
            "importer_name": None,
            "importer_address": None,
            "generic_name": {"value": "Instant Noodles", "source_text": "Instant Noodles"},
            "net_quantity": {"value": "70 g", "source_text": "Net Quantity: 70 g"},
            "mrp": {"value": "14.00", "source_text": "MRP Rs. 14.00"},
            "manufacturing_date": {"value": "08/2026", "source_text": "MFD: 08/2026"},
            "packing_date": None,
            "best_before_date": {"value": "05/2027", "source_text": "Best Before 9 Months"},
            "country_of_origin": {"value": "India", "source_text": "Made in India"},
            "consumer_care_phone": {"value": "1800-103-1947", "source_text": "Consumer Care: 1800-103-1947"},
            "consumer_care_email": {"value": "wecare@in.nestle.com", "source_text": "Email: wecare@in.nestle.com"},
            "consumer_care_address": None,
            "consumer_care": {"value": "wecare@in.nestle.com", "source_text": "Email: wecare@in.nestle.com"},
            "ingredients": [
                {"value": "Wheat Flour", "source_text": "Wheat Flour"},
                {"value": "Palm Oil", "source_text": "Palm Oil"},
                {"value": "Iodized Salt", "source_text": "Iodized Salt"},
            ],
        },
    },
}


class BaseLLMProvider(ABC):
    """Abstract base class for extraction LLM providers."""

    @abstractmethod
    def extract(self, ocr_text: str) -> tuple[dict[str, Any], str]:
        """
        Send combined OCR text to the LLM and return (parsed_json_dict, provider_name).
        """
        pass


class MockLLMProvider(BaseLLMProvider):
    """
    Deterministic mock provider for offline development, CI/CD, and demo mode.
    First checks for predefined demo scenarios (e.g. Biscuits, Noodles).
    If not a predefined demo, uses basic regex fallback and explicitly marks
    the extraction source as 'mock' or 'regex_fallback', never pretending to be an LLM.
    """

    def extract(self, ocr_text: str) -> tuple[dict[str, Any], str]:
        logger.info("Using deterministic Mock LLM Provider for extraction.")
        ocr_lower = ocr_text.lower()

        # Check for predefined demo scenarios first
        for scenario_name, scenario in PREDEFINED_DEMO_SCENARIOS.items():
            if any(kw in ocr_lower for kw in scenario["keywords"]):
                logger.info("Matched predefined demo scenario: %s", scenario_name)
                # Return deep copy of predefined scenario data
                return json.loads(json.dumps(scenario["data"])), "mock"

        # General deterministic fallback from text lines
        result: dict[str, Any] = {
            "manufacturer_name": None,
            "manufacturer_address": None,
            "packer_name": None,
            "packer_address": None,
            "importer_name": None,
            "importer_address": None,
            "generic_name": None,
            "net_quantity": None,
            "mrp": None,
            "manufacturing_date": None,
            "packing_date": None,
            "best_before_date": None,
            "country_of_origin": None,
            "consumer_care_phone": None,
            "consumer_care_email": None,
            "consumer_care_address": None,
            "consumer_care": None,
            "ingredients": [],
        }

        lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]

        for line in lines:
            # MRP
            if re.search(r"(?i)\b(mrp|retail\s*price|rs\.?|₹)\b", line):
                val_match = re.search(r"(\d+(?:\.\d{1,2})?)", line)
                if val_match:
                    result["mrp"] = {
                        "value": val_match.group(1),
                        "source_text": line,
                    }

            # Net Quantity
            if re.search(r"(?i)\b(net\s*(?:wt\.?|weight|qty\.?|quantity)?)\b", line) or re.search(r"\b\d+\s*(?:g|gm|gms|kg|ml|l|litre|ltr|piece|pieces|unit|units|N|U)\b", line, re.I):
                qty_match = re.search(r"(\d+(?:\.\d+)?\s*(?:g|gm|gms|kg|ml|l|litre|ltr|piece|pieces|unit|units|N|U))\b", line, re.I)
                if qty_match:
                    result["net_quantity"] = {
                        "value": qty_match.group(1),
                        "source_text": line,
                    }

            # Manufacturing Date / Packing Date
            if re.search(r"(?i)\b(mfd|mfg|manufactured|pkd|packed|date\s*of\s*mfg)\b", line):
                date_match = re.search(r"(\d{1,2}[\/\-\.]\d{2,4}|\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-\/\.]\d{2,4})", line, re.I)
                if date_match:
                    result["manufacturing_date"] = {
                        "value": date_match.group(1),
                        "source_text": line,
                    }

            # Best Before / Expiry
            if re.search(r"(?i)\b(exp|expiry|best\s*before|use\s*by)\b", line):
                date_match = re.search(r"(\d{1,2}[\/\-\.]\d{2,4}|\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-\/\.]\d{2,4})", line, re.I)
                if date_match:
                    result["best_before_date"] = {
                        "value": date_match.group(1),
                        "source_text": line,
                    }

            # Manufacturer Name & Address
            if re.search(r"(?i)\b(mfg\s*by|manufactured\s*by|marketed\s*by)\b", line):
                mfr_text = re.sub(r"(?i)^(mfg\s*by|manufactured\s*by|marketed\s*by)[:\s]*", "", line).strip()
                if mfr_text:
                    parts = [p.strip() for p in mfr_text.split(",") if p.strip()]
                    name = parts[0] if parts else mfr_text
                    addr = ", ".join(parts[1:]) if len(parts) > 1 else None
                    result["manufacturer_name"] = {
                        "value": name,
                        "source_text": line,
                    }
                    if addr:
                        result["manufacturer_address"] = {
                            "value": addr,
                            "source_text": line,
                        }

            # Consumer Care Email
            email_match = re.search(r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", line)
            if email_match:
                result["consumer_care_email"] = {
                    "value": email_match.group(1),
                    "source_text": line,
                }
                result["consumer_care"] = {
                    "value": email_match.group(1),
                    "source_text": line,
                }

            # Consumer Care Phone
            phone_match = re.search(r"(\+91[\-\s]?)?(1800[\-\s]?[0-9]{3}[\-\s]?[0-9]{3,4}|[6-9][0-9]{9})", line)
            if phone_match:
                phone_val = phone_match.group(0).strip()
                result["consumer_care_phone"] = {
                    "value": phone_val,
                    "source_text": line,
                }
                if not result.get("consumer_care"):
                    result["consumer_care"] = {
                        "value": phone_val,
                        "source_text": line,
                    }

            # Country of origin
            if re.search(r"(?i)\b(country\s*of\s*origin|made\s*in|product\s*of)\b", line):
                origin_match = re.search(r"(?i)(?:country\s*of\s*origin|made\s*in|product\s*of)[:\s]*([a-zA-Z\s]+)", line)
                if origin_match:
                    result["country_of_origin"] = {
                        "value": origin_match.group(1).strip(),
                        "source_text": line,
                    }

            # Generic name
            if re.search(r"(?i)\b(product|generic\s*name|category)[:\s]*([a-zA-Z\s]+)", line):
                gen_match = re.search(r"(?i)(?:product|generic\s*name|category)[:\s]*([a-zA-Z\s]+)", line)
                if gen_match:
                    result["generic_name"] = {
                        "value": gen_match.group(1).strip(),
                        "source_text": line,
                    }

            # Ingredients
            if re.search(r"(?i)\b(ingredients?|contains?)[:\s]", line):
                ing_str = re.sub(r"(?i)^(ingredients?|contains?)[:\s]*", "", line).strip()
                items = [item.strip() for item in re.split(r"[,;]", ing_str) if item.strip()]
                for item in items:
                    result["ingredients"].append({
                        "value": item,
                        "source_text": line,
                    })

        return result, "regex_fallback"


class GeminiProvider(BaseLLMProvider):
    """Google Gemini LLM provider adapter using google-generativeai."""

    def __init__(self, api_key: str, model_name: str = "gemini-1.5-flash") -> None:
        self.api_key = api_key
        self.model_name = model_name

    def extract(self, ocr_text: str) -> tuple[dict[str, Any], str]:
        """Execute single Gemini API call with structured JSON response."""
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            model = genai.GenerativeModel(
                model_name=self.model_name,
                system_instruction=EXTRACTION_SYSTEM_PROMPT,
            )
            prompt = EXTRACTION_USER_PROMPT_TEMPLATE.format(ocr_text=ocr_text)
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"},
            )
            raw_text = response.text
            cleaned = _extract_json_string(raw_text)
            return json.loads(cleaned), "gemini"
        except Exception as exc:
            logger.error("Gemini API extraction failed: %s. Falling back to mock extractor.", exc)
            fallback = MockLLMProvider()
            res, _ = fallback.extract(ocr_text)
            return res, "mock_fallback"


def _extract_json_string(raw: str) -> str:
    """Strip markdown code fence if LLM wrapped JSON in ```json ... ```."""
    stripped = raw.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped)
        stripped = re.sub(r"```$", "", stripped)
    return stripped.strip()


class LLMService:
    """
    Central LLM extraction service that configures and invokes Google Gemini
    or drops into deterministic mock mode when no API key is provided.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        # Check environment variables for Gemini API key
        self.api_key = (
            api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("LLM_API_KEY")
            or os.getenv("AI_API_KEY")
            or ""
        )

        # Check environment variables for Gemini Model name
        self.model = (
            model
            or os.getenv("GEMINI_MODEL")
            or os.getenv("LLM_MODEL")
            or "gemini-1.5-flash"
        )

        self.provider = self._init_provider()

    def _init_provider(self) -> BaseLLMProvider:
        if self.api_key:
            logger.info("Initializing Google Gemini provider with model %s.", self.model)
            return GeminiProvider(api_key=self.api_key, model_name=self.model)
        else:
            logger.info("No Gemini API key configured. Initializing MockLLMProvider.")
            return MockLLMProvider()

    def extract_declarations(self, ocr_text: str) -> tuple[RawLLMExtraction, str]:
        """
        Execute single Gemini API call (or mock extraction) and parse into RawLLMExtraction schema.
        """
        try:
            raw_dict, source_name = self.provider.extract(ocr_text)
        except Exception as exc:
            logger.warning("Provider extraction failed: %s. Falling back to mock.", exc)
            fallback = MockLLMProvider()
            raw_dict, _ = fallback.extract(ocr_text)
            source_name = "mock_fallback"

        try:
            parsed = RawLLMExtraction.model_validate(raw_dict)
            return parsed, source_name
        except Exception as exc:
            logger.warning("Failed to validate raw LLM extraction against schema: %s. Falling back.", exc)
            fallback = MockLLMProvider()
            fallback_dict, _ = fallback.extract(ocr_text)
            return RawLLMExtraction.model_validate(fallback_dict), "mock_fallback"
