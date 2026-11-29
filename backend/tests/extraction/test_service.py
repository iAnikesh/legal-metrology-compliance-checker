"""
Comprehensive integration tests for ExtractionService.

Tests all scenarios specified in agent_tasks/extraction_branch.md:
- MRP extraction and normalization.
- Net quantity extraction and unit normalization.
- Manufacturing date extraction.
- Manufacturer details extraction.
- Consumer care extraction (phone and email).
- Ingredient extraction and listing.
- Missing fields handling (graceful None values).
- Hallucinated values / OCR evidence mismatch (unsupported by evidence, flagged NEEDS_REVIEW).
- Mock mode execution.
- Multi-image OCR panel combination.
"""

import unittest
from app.extraction.llm_service import BaseLLMProvider, LLMService
from app.extraction.schemas import OCRImage, OCRInput, OCRLine
from app.extraction.service import ExtractionService


class FakeLLMProvider(BaseLLMProvider):
    """Custom provider for testing edge cases like hallucinated values and missing fields."""

    def __init__(self, response_dict: dict):
        self.response_dict = response_dict

    def extract(self, ocr_text: str):
        return self.response_dict, "fake_llm"


class TestExtractionService(unittest.TestCase):

    def setUp(self):
        self.service = ExtractionService()

    def test_end_to_end_mock_extraction(self):
        ocr_input = OCRInput(
            engine="paddleocr",
            images=[
                OCRImage(
                    image_id="img-front",
                    raw_text="Good Day Butter Cookies\nNet Weight: 120 g",
                    lines=[
                        OCRLine(text="Good Day Butter Cookies", confidence=0.98, bounding_box=[10, 10, 200, 30]),
                        OCRLine(text="Net Weight: 120 g", confidence=0.95, bounding_box=[10, 40, 150, 60]),
                    ],
                ),
                OCRImage(
                    image_id="img-back",
                    raw_text=(
                        "Manufactured by Britannia Industries Ltd, Plot 10, Industrial Area\n"
                        "MRP Rs. 30.00 (incl of taxes)\n"
                        "PKD: 09/2026\n"
                        "Customer Care: feedback@britannia.com\n"
                        "Toll Free: 1800-425-4444\n"
                        "Ingredients: Wheat Flour, Sugar, Butter\n"
                    ),
                    lines=[
                        OCRLine(
                            text="Manufactured by Britannia Industries Ltd, Plot 10, Industrial Area",
                            confidence=0.96,
                            bounding_box=[20, 20, 450, 50],
                        ),
                        OCRLine(text="MRP Rs. 30.00 (incl of taxes)", confidence=0.99, bounding_box=[20, 60, 250, 85]),
                        OCRLine(text="PKD: 09/2026", confidence=0.94, bounding_box=[20, 95, 130, 115]),
                        OCRLine(text="Customer Care: feedback@britannia.com", confidence=0.97, bounding_box=[20, 125, 300, 145]),
                        OCRLine(text="Toll Free: 1800-425-4444", confidence=0.96, bounding_box=[20, 155, 200, 175]),
                        OCRLine(text="Ingredients: Wheat Flour, Sugar, Butter", confidence=0.92, bounding_box=[20, 185, 350, 205]),
                    ],
                ),
            ],
        )

        result = self.service.extract_from_ocr(ocr_input)

        # 1. Check MRP
        self.assertIn("mrp", result.fields)
        mrp_field = result.fields["mrp"]
        self.assertEqual(mrp_field.normalized_value, "30.00")
        self.assertTrue(mrp_field.is_supported_by_evidence)
        self.assertIsNotNone(mrp_field.evidence)
        self.assertEqual(mrp_field.evidence.image_id, "img-back")
        self.assertEqual(mrp_field.evidence.bounding_box, [20, 60, 250, 85])
        self.assertGreater(mrp_field.confidence, 0.9)

        # 2. Check Net Quantity
        qty_field = result.fields["net_quantity"]
        self.assertEqual(qty_field.normalized_value, "120 g")
        self.assertEqual(qty_field.evidence.image_id, "img-front")
        self.assertEqual(qty_field.evidence.bounding_box, [10, 40, 150, 60])

        # 3. Check Manufacturing Date
        mfd_field = result.fields["manufacturing_date"]
        self.assertEqual(mfd_field.normalized_value, "09/2026")
        self.assertEqual(mfd_field.evidence.image_id, "img-back")

        # 4. Check Manufacturer
        mfr_field = result.fields["manufacturer_name"]
        self.assertIn("Britannia Industries", mfr_field.normalized_value)
        self.assertEqual(mfr_field.evidence.image_id, "img-back")

        # 5. Check Consumer Care
        email_field = result.fields["consumer_care_email"]
        self.assertEqual(email_field.normalized_value, "feedback@britannia.com")
        self.assertEqual(email_field.evidence.image_id, "img-back")

        # 6. Check Ingredients
        self.assertEqual(len(result.ingredients), 3)
        ing_names = result.get_ingredient_names()
        self.assertIn("Wheat Flour", ing_names)
        self.assertIn("Sugar", ing_names)
        self.assertIn("Butter", ing_names)

        # 7. Check conversion to rule engine dict
        rule_dict = result.to_rule_engine_dict()
        self.assertEqual(rule_dict["mrp"], "30.00")
        self.assertEqual(rule_dict["net_quantity"], "120 g")
        self.assertIn("manufacturer", rule_dict)

    def test_missing_fields_gracefully_handled(self):
        """When fields are absent in OCR text, they must be returned as None with 0.0 confidence."""
        minimal_ocr = OCRInput(
            engine="paddleocr",
            images=[
                OCRImage(
                    image_id="img-only-mrp",
                    raw_text="MRP Rs. 20.00",
                    lines=[OCRLine(text="MRP Rs. 20.00", confidence=0.98, bounding_box=[0, 0, 100, 30])],
                )
            ],
        )

        result = self.service.extract_from_ocr(minimal_ocr)
        self.assertIn("mrp", result.fields)
        self.assertEqual(result.fields["mrp"].normalized_value, "20.00")

        # Manufacturer and Net quantity were not in the image
        self.assertIsNone(result.fields["manufacturer_name"].value)
        self.assertEqual(result.fields["manufacturer_name"].confidence, 0.0)
        self.assertIsNone(result.fields["net_quantity"].value)
        self.assertEqual(result.fields["net_quantity"].confidence, 0.0)

    def test_hallucinated_values_without_ocr_evidence(self):
        """
        If an LLM returns a field with a source_text that is completely absent
        from the OCR lines (hallucination or ungrounded generation), the service
        must mark is_supported_by_evidence=False, set evidence=None, and flag NEEDS_REVIEW.
        """
        hallucinating_response = {
            "mrp": {
                "value": "999.00",
                "source_text": "MRP Rs. 999.00 (invented text never on package)",
            },
            "net_quantity": None,
            "ingredients": [],
        }

        fake_provider = FakeLLMProvider(hallucinating_response)
        service = ExtractionService(llm_service=LLMService(api_key=""))
        service.llm_service.provider = fake_provider

        real_ocr = OCRInput(
            engine="paddleocr",
            images=[
                OCRImage(
                    image_id="img-1",
                    raw_text="Product of India\nIngredients: Sugar, Salt",
                    lines=[
                        OCRLine(text="Product of India", confidence=0.95, bounding_box=[0, 0, 50, 20]),
                        OCRLine(text="Ingredients: Sugar, Salt", confidence=0.90, bounding_box=[0, 25, 80, 45]),
                    ],
                )
            ],
        )

        result = service.extract_from_ocr(real_ocr)
        mrp_field = result.fields["mrp"]

        # Value was reported by the LLM
        self.assertEqual(mrp_field.value, "999.00")
        # BUT evidence matching must fail
        self.assertFalse(mrp_field.is_supported_by_evidence)
        self.assertIsNone(mrp_field.evidence)
        self.assertEqual(mrp_field.validation_status, "NEEDS_REVIEW")
        # Confidence should be penalized
        self.assertLess(mrp_field.confidence, 0.5)

    def test_invalid_json_fallback(self):
        """When LLM returns invalid JSON, system must fall back gracefully without crashing."""
        class MalformedJsonProvider(BaseLLMProvider):
            def extract(self, ocr_text: str):
                raise ValueError("Malformed JSON string from remote API")

        service = ExtractionService(llm_service=LLMService(api_key=""))
        service.llm_service.provider = MalformedJsonProvider()

        ocr_input = OCRInput(
            engine="paddleocr",
            images=[
                OCRImage(
                    image_id="img-1",
                    raw_text="MRP Rs. 25.00\nNet Weight: 50 g",
                    lines=[
                        OCRLine(text="MRP Rs. 25.00", confidence=0.95, bounding_box=[0, 0, 100, 20]),
                        OCRLine(text="Net Weight: 50 g", confidence=0.90, bounding_box=[0, 30, 80, 50]),
                    ],
                )
            ],
        )

        # Must not raise an unhandled exception
        result = service.extract_from_ocr(ocr_input)
        self.assertEqual(result.extraction_source, "mock_fallback")
        self.assertIn("mrp", result.fields)

    def test_all_declaration_fields_represented(self):
        """Verify that every single required declaration field exists in result.fields."""
        expected_fields = [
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
        ]

        ocr = OCRInput(
            engine="paddleocr",
            images=[
                OCRImage(
                    image_id="img-1",
                    raw_text="Good Day Cookies\nMRP Rs. 30.00",
                    lines=[OCRLine(text="Good Day Cookies", confidence=0.95, bounding_box=[0, 0, 10, 10])],
                )
            ],
        )

        result = self.service.extract_from_ocr(ocr)
        for field in expected_fields:
            self.assertIn(field, result.fields, f"Missing field in output: {field}")

    def test_empty_ocr_input(self):
        result = self.service.extract_from_ocr("")
        self.assertEqual(len(result.fields), 0)
        self.assertEqual(result.raw_ocr_text, "")
        self.assertEqual(result.extraction_source, "none")


if __name__ == "__main__":
    unittest.main()
