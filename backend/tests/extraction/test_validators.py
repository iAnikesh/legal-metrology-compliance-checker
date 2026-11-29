"""
Unit tests for extraction validators and normalizers.
"""

import unittest
from app.extraction.validators import (
    extract_email,
    extract_phone,
    normalize_date,
    normalize_mrp,
    normalize_net_quantity,
    normalize_text,
    validate_email,
    validate_phone,
)


class TestValidators(unittest.TestCase):

    def test_normalize_mrp_standard(self):
        val, is_valid = normalize_mrp("MRP Rs. 40.00 (incl of all taxes)")
        self.assertTrue(is_valid)
        self.assertEqual(val, "40.00")

    def test_normalize_mrp_integer(self):
        val, is_valid = normalize_mrp("Rs 50")
        self.assertTrue(is_valid)
        self.assertEqual(val, "50.00")

    def test_normalize_mrp_symbol(self):
        val, is_valid = normalize_mrp("₹ 120.50/-")
        self.assertTrue(is_valid)
        self.assertEqual(val, "120.50")

    def test_normalize_mrp_invalid(self):
        val, is_valid = normalize_mrp("Free Sample Not For Sale")
        self.assertFalse(is_valid)
        self.assertIsNone(val)

    def test_normalize_net_quantity_metric_grams(self):
        val, is_valid = normalize_net_quantity("Net Wt. 100g")
        self.assertTrue(is_valid)
        self.assertEqual(val, "100 g")

    def test_normalize_net_quantity_kilograms(self):
        val, is_valid = normalize_net_quantity("1.5 kg")
        self.assertTrue(is_valid)
        self.assertEqual(val, "1.5 kg")

    def test_normalize_net_quantity_millilitres(self):
        val, is_valid = normalize_net_quantity("Net Quantity: 500 ml")
        self.assertTrue(is_valid)
        self.assertEqual(val, "500 ml")

    def test_normalize_net_quantity_litres(self):
        val, is_valid = normalize_net_quantity("1 Litre")
        self.assertTrue(is_valid)
        self.assertEqual(val, "1 l")

    def test_normalize_net_quantity_units(self):
        val, is_valid = normalize_net_quantity("10 units")
        self.assertTrue(is_valid)
        self.assertEqual(val, "10 U")

    def test_normalize_net_quantity_empty(self):
        val, is_valid = normalize_net_quantity("")
        self.assertFalse(is_valid)
        self.assertIsNone(val)

    def test_normalize_date_month_year(self):
        val, is_valid = normalize_date("PKD 10/2026")
        self.assertTrue(is_valid)
        self.assertEqual(val, "10/2026")

    def test_normalize_date_day_month_year(self):
        val, is_valid = normalize_date("MFD: 15/08/2026")
        self.assertTrue(is_valid)
        self.assertEqual(val, "15/08/2026")

    def test_normalize_date_named_month(self):
        val, is_valid = normalize_date("Packed: Oct 2026")
        self.assertTrue(is_valid)
        self.assertEqual(val, "10/2026")

    def test_normalize_date_full_named_month_with_day(self):
        val, is_valid = normalize_date("12 October 2026")
        self.assertTrue(is_valid)
        self.assertEqual(val, "12/10/2026")

    def test_validate_and_extract_email(self):
        text = "Contact: support@example.com for queries"
        self.assertTrue(validate_email(text))
        self.assertEqual(extract_email(text), "support@example.com")
        self.assertFalse(validate_email("no email here"))

    def test_validate_and_extract_phone(self):
        text = "Toll Free: 1800-123-4567"
        self.assertTrue(validate_phone(text))
        extracted = extract_phone(text)
        self.assertIsNotNone(extracted)
        self.assertIn("1800", extracted)

    def test_normalize_text_whitespace(self):
        raw = "  Britannia   Industries  \n  Limited  "
        self.assertEqual(normalize_text(raw), "Britannia Industries Limited")


if __name__ == "__main__":
    unittest.main()
