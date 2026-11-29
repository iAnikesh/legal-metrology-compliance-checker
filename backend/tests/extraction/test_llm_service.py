"""
Unit tests for LLMService and Gemini / Mock providers.
"""

import unittest
from app.extraction.llm_service import LLMService, MockLLMProvider, _extract_json_string


class TestLLMService(unittest.TestCase):

    def test_mock_llm_provider_predefined_scenario(self):
        # Matches predefined "biscuits" demo scenario
        sample_ocr = (
            "Britannia Good Day Butter Cookies\n"
            "Net Weight: 120 g\n"
            "MRP Rs. 30.00 (incl of taxes)\n"
            "PKD: 09/2026\n"
            "Toll Free: 1800-425-4444\n"
            "Customer Care: feedback@britannia.com\n"
            "Ingredients: Wheat Flour, Sugar, Butter\n"
        )
        provider = MockLLMProvider()
        result, source = provider.extract(sample_ocr)
        self.assertEqual(source, "mock")
        self.assertEqual(result["mrp"]["value"], "30.00")
        self.assertEqual(result["net_quantity"]["value"], "120 g")
        self.assertEqual(result["consumer_care_email"]["value"], "feedback@britannia.com")
        self.assertEqual(len(result["ingredients"]), 3)

    def test_mock_llm_provider_regex_fallback(self):
        # Non-predefined generic text
        generic_ocr = (
            "Generic Brand Packaged Snack\n"
            "MRP Rs. 45.00\n"
            "Net Wt 50 g\n"
            "Email: care@generic.com\n"
        )
        provider = MockLLMProvider()
        result, source = provider.extract(generic_ocr)
        self.assertEqual(source, "regex_fallback")
        self.assertEqual(result["mrp"]["value"], "45.00")
        self.assertEqual(result["net_quantity"]["value"], "50 g")
        self.assertEqual(result["consumer_care_email"]["value"], "care@generic.com")

    def test_extract_json_string_markdown_fence(self):
        raw = '```json\n{"mrp": {"value": "20.00"}}\n```'
        cleaned = _extract_json_string(raw)
        self.assertEqual(cleaned, '{"mrp": {"value": "20.00"}}')

    def test_llm_service_default_mock_when_no_api_key(self):
        service = LLMService(api_key="")
        sample_text = "Good Day Cookies\nMRP Rs. 30.00"
        extraction, source = service.extract_declarations(sample_text)
        self.assertEqual(source, "mock")
        self.assertEqual(extraction.mrp.value, "30.00")


if __name__ == "__main__":
    unittest.main()
