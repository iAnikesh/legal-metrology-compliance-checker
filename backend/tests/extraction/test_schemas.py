"""
Unit tests for extraction schemas and data structures.
"""

import unittest
from app.extraction.schemas import (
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


class TestSchemas(unittest.TestCase):

    def test_raw_llm_extraction_validation(self):
        data = {
            "mrp": {"value": "40.00", "source_text": "MRP Rs. 40"},
            "net_quantity": {"value": "100 g", "source_text": "Net Wt 100g"},
            "ingredients": [{"value": "Wheat Flour", "source_text": "Ingredients: Wheat Flour"}],
        }
        model = RawLLMExtraction.model_validate(data)
        self.assertEqual(model.mrp.value, "40.00")
        self.assertEqual(model.net_quantity.value, "100 g")
        self.assertEqual(len(model.ingredients), 1)

    def test_extraction_result_to_rule_engine_dict(self):
        fields = {
            "mrp": ExtractedField(
                field_name="mrp",
                value="40.00",
                normalized_value="40.00",
                source_text="MRP Rs. 40",
                confidence=0.95,
                evidence=Evidence(image_id="img-1", bounding_box=[10, 20, 100, 40], ocr_confidence=0.95),
            ),
            "net_quantity": ExtractedField(
                field_name="net_quantity",
                value="100 g",
                normalized_value="100 g",
                source_text="100 g",
                confidence=0.90,
            ),
            "manufacturer_name": ExtractedField(
                field_name="manufacturer_name",
                value="ABC Foods",
                normalized_value="ABC Foods",
                confidence=0.92,
            ),
            "manufacturer_address": ExtractedField(
                field_name="manufacturer_address",
                value="Industrial Area, Delhi",
                normalized_value="Industrial Area, Delhi",
                confidence=0.88,
            ),
        }
        ingredients = [
            IngredientItem(value="Wheat Flour", normalized_value="Wheat Flour"),
            IngredientItem(value="Sugar", normalized_value="Sugar"),
        ]

        result = ExtractionResult(
            fields=fields,
            ingredients=ingredients,
            raw_ocr_text="sample text",
            extraction_source="mock",
        )

        engine_dict = result.to_rule_engine_dict()
        self.assertEqual(engine_dict["mrp"], "40.00")
        self.assertEqual(engine_dict["mrp_confidence"], 0.95)
        self.assertEqual(engine_dict["net_quantity"], "100 g")
        self.assertIn("ABC Foods", engine_dict["manufacturer"])
        self.assertEqual(result.get_ingredient_names(), ["Wheat Flour", "Sugar"])

    def test_ocr_input_parsing(self):
        ocr = OCRInput(
            engine="paddleocr",
            images=[
                OCRImage(
                    image_id="img-001",
                    raw_text="Line 1\nLine 2",
                    lines=[
                        OCRLine(text="Line 1", confidence=0.95, bounding_box=[0, 0, 10, 10]),
                        OCRLine(text="Line 2", confidence=0.90, bounding_box=[0, 15, 10, 25]),
                    ],
                )
            ],
        )
        self.assertEqual(len(ocr.images), 1)
        self.assertEqual(len(ocr.images[0].lines), 2)


if __name__ == "__main__":
    unittest.main()
