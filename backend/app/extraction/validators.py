"""
Validation and normalization utilities for extracted product declarations.

Provides deterministic cleaning, formatting, and schema validation for:
- Retail sale price (MRP)
- Net quantity and standard metric units
- Manufacturing and expiry dates
- Consumer care contact details (email, telephone)
- Text cleanup and whitespace normalization
"""

from __future__ import annotations

import re
from typing import Optional

# Standard unit normalizations under Legal Metrology Rules
UNIT_MAPPINGS = {
    "g": "g",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "kg": "kg",
    "kgs": "kg",
    "kilo": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "ml": "ml",
    "millilitre": "ml",
    "milliliter": "ml",
    "millilitres": "ml",
    "milliliters": "ml",
    "l": "l",
    "ltr": "l",
    "litre": "l",
    "liter": "l",
    "litres": "l",
    "liters": "l",
    "n": "N",
    "u": "U",
    "unit": "U",
    "units": "U",
    "pcs": "pieces",
    "piece": "pieces",
    "pieces": "pieces",
}

MONTH_NAMES = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
PHONE_REGEX = re.compile(r"^(\+91[\-\s]?)?([0-9]{3,5}[\-\s]?[0-9]{5,8}|1800[\-\s]?[0-9]{3}[\-\s]?[0-9]{3,4}|[0-9]{10,11})$")


def normalize_text(text: Optional[str]) -> Optional[str]:
    """Clean up whitespace and strip stray punctuation."""
    if text is None:
        return None
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned if cleaned else None


def normalize_mrp(raw: Optional[str]) -> tuple[Optional[str], bool]:
    """
    Extract and normalize MRP to a standardized decimal format 'XX.XX'.
    Returns (normalized_value, is_valid).
    """
    if not raw:
        return None, False

    text = raw.strip()
    # Remove currency words/symbols
    cleaned = re.sub(r"(?i)(mrp|rs\.?|inr|₹|\/|\-|\*|incl\.?|taxes?|only|price|sale)", " ", text)
    cleaned = cleaned.replace(",", "")
    match = re.search(r"(\d+(?:\.\d{1,2})?)", cleaned)
    if not match:
        return None, False

    num_str = match.group(1)
    try:
        val = float(num_str)
        # Format to standard 2 decimal places
        normalized = f"{val:.2f}"
        return normalized, True
    except ValueError:
        return None, False


def normalize_net_quantity(raw: Optional[str]) -> tuple[Optional[str], bool]:
    """
    Normalize net quantity into '<number> <standard_unit>'.
    e.g. '100g' -> '100 g', '1 kg' -> '1 kg', '500ml' -> '500 ml'.
    """
    if not raw:
        return None, False

    text = raw.strip()
    # Match number followed by unit
    match = re.search(
        r"(?i)(?:net\s*(?:wt\.?|weight|qty\.?|quantity)?[:\s]*)?(\d+(?:\.\d+)?)\s*([a-zA-Z]+)",
        text,
    )
    if not match:
        # Fallback: check if raw is just number
        num_match = re.search(r"(\d+(?:\.\d+)?)", text)
        if num_match:
            return num_match.group(1), False
        return None, False

    val_str, unit_str = match.group(1), match.group(2).lower()
    canonical_unit = UNIT_MAPPINGS.get(unit_str, unit_str)
    is_valid_unit = unit_str in UNIT_MAPPINGS

    try:
        val = float(val_str)
        # Display as integer if no decimal part
        formatted_val = f"{int(val)}" if val.is_integer() else f"{val}"
        return f"{formatted_val} {canonical_unit}", is_valid_unit
    except ValueError:
        return None, False


def normalize_date(raw: Optional[str]) -> tuple[Optional[str], bool]:
    """
    Normalize dates to 'MM/YYYY' or 'DD/MM/YYYY'.
    Supports DD/MM/YYYY, MM/YYYY, MM-YYYY, YYYY-MM, and named months ('Oct 2026').
    """
    if not raw:
        return None, False

    text = raw.strip()
    # Remove prefix words like MFD, PKD, EXP, USE BY, BEST BEFORE
    cleaned = re.sub(
        r"(?i)^(mfd|mfg|pkd|pkg|pack|packed|date|exp|expiry|best\s*before|use\s*by)[:\.\s\-]*",
        "",
        text,
    ).strip()

    # Pattern 1: Named month e.g. "OCT 2026", "October 2026", "15 Oct 2026"
    named_month_match = re.search(
        r"(?i)(?:(\d{1,2})[\s\-\/\.])?([a-zA-Z]{3,9})[\s\-\/\.](\d{2,4})",
        cleaned,
    )
    if named_month_match:
        day = named_month_match.group(1)
        month_str = named_month_match.group(2).lower()
        year_str = named_month_match.group(3)

        if month_str in MONTH_NAMES:
            month = MONTH_NAMES[month_str]
            year = f"20{year_str}" if len(year_str) == 2 else year_str
            if day:
                day_padded = day.zfill(2)
                return f"{day_padded}/{month}/{year}", True
            return f"{month}/{year}", True

    # Pattern 2: DD/MM/YYYY or DD-MM-YYYY
    dmy_match = re.search(r"(\b\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4}\b)", cleaned)
    if dmy_match:
        d, m, y = dmy_match.group(1).zfill(2), dmy_match.group(2).zfill(2), dmy_match.group(3)
        y = f"20{y}" if len(y) == 2 else y
        m_int = int(m)
        if 1 <= m_int <= 12:
            return f"{d}/{m}/{y}", True

    # Pattern 3: MM/YYYY or MM-YYYY
    my_match = re.search(r"(\b\d{1,2})[\/\-\.](\d{2,4}\b)", cleaned)
    if my_match:
        m, y = my_match.group(1).zfill(2), my_match.group(2)
        y = f"20{y}" if len(y) == 2 else y
        m_int = int(m)
        if 1 <= m_int <= 12:
            return f"{m}/{y}", True

    # Pattern 4: YYYY-MM
    ym_match = re.search(r"(\b\d{4})[\/\-\.](\d{1,2}\b)", cleaned)
    if ym_match:
        y, m = ym_match.group(1), ym_match.group(2).zfill(2)
        m_int = int(m)
        if 1 <= m_int <= 12:
            return f"{m}/{y}", True

    return cleaned, False


def validate_email(raw: Optional[str]) -> bool:
    """Validate email address format."""
    if not raw:
        return False
    # Check if string contains an email address
    match = re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", raw.strip())
    return bool(match)


def extract_email(raw: Optional[str]) -> Optional[str]:
    """Extract clean email address from string."""
    if not raw:
        return None
    match = re.search(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", raw.strip())
    return match.group(0) if match else None


def validate_phone(raw: Optional[str]) -> bool:
    """Validate telephone or toll-free number format."""
    if not raw:
        return False
    digits_only = re.sub(r"\D", "", raw)
    # Valid Indian phone numbers: toll free (1800XXXXXX - 10/11 digits), or 10-digit mobile/landline
    return len(digits_only) in (10, 11)


def extract_phone(raw: Optional[str]) -> Optional[str]:
    """Extract clean phone/toll-free number from string."""
    if not raw:
        return None
    # Match common Indian phone patterns
    match = re.search(
        r"(?:(?:\+91[\-\s]?)?(?:1800[\-\s]?[0-9]{3,4}[\-\s]?[0-9]{3,4}|[6-9][0-9]{9}|[0-9]{2,4}[\-\s]?[0-9]{6,8}))",
        raw.strip(),
    )
    return match.group(0) if match else None
