
# EXTRACTION BRANCH — MVP INSTRUCTIONS

## Objective

Build a simple AI-based extraction module that converts PaddleOCR text into structured product information.

Use one LLM API call per scan.

Do not implement multiple AI models or complicated document understanding pipelines.

## Technology Stack

- Python
- Pydantic
- Existing LLM provider SDK
- Python regex
- JSON

## Directory Structure

backend/app/extraction/
    __init__.py
    schemas.py
    prompts.py
    llm_service.py
    validators.py
    service.py

## 1. Input

Receive OCR output from the vision module.

Example:

{
  "images": [
    {
      "image_id": "image-123",
      "raw_text": "Manufactured by ABC Foods\nMRP Rs. 40\nNet Weight 100 g"
    }
  ]
}

Combine the OCR text from all uploaded panels into one extraction request.

Keep the original text and image references.

## 2. LLM Extraction

Make one LLM API call using the combined OCR text.

The LLM must extract:

### Manufacturer
- Manufacturer name.
- Manufacturer address.

### Packer
- Packer name.
- Packer address.

### Importer
- Importer name.
- Importer address.

### Product
- Generic product name.
- Net quantity.
- Manufacturing date.
- Packing date.
- MRP.
- Best-before/use-by date.
- Country of origin.

### Consumer Care
- Phone number.
- Email.
- Address.

### Ingredients
- Ingredient list.
- Individual ingredient names.

Do not ask the LLM to determine legal compliance.

## 3. Extraction Prompt

The prompt must follow these rules:

1. Extract only information present in OCR text.
2. Never invent missing information.
3. Return null for missing fields.
4. Preserve the original source text.
5. Distinguish MRP from selling price.
6. Distinguish manufacturing date from expiry date.
7. Extract quantity with its unit.
8. Return valid JSON only.
9. Do not provide legal conclusions.
10. Do not assume that an absent field is definitely a violation.

## 4. Expected JSON Response

{
  "manufacturer_name": {
    "value": "ABC Foods",
    "source_text": "Manufactured by ABC Foods"
  },
  "manufacturer_address": {
    "value": null,
    "source_text": null
  },
  "generic_name": {
    "value": "Biscuits",
    "source_text": "Premium Biscuits"
  },
  "net_quantity": {
    "value": "100 g",
    "source_text": "Net Weight 100 g"
  },
  "mrp": {
    "value": "40.00",
    "source_text": "MRP Rs. 40"
  },
  "manufacturing_date": {
    "value": "10/2026",
    "source_text": "PKD 10/2026"
  },
  "consumer_care": {
    "value": "support@example.com",
    "source_text": "Email: support@example.com"
  },
  "ingredients": [
    {
      "value": "Wheat Flour",
      "source_text": "Ingredients: Wheat Flour"
    }
  ]
}

The response must use a fixed Pydantic schema.

## 5. LLM Provider

Create one provider interface.

The provider must support the configured LLM API.

Keep model name and API configuration in environment variables.

Example:

LLM_PROVIDER=your_provider
LLM_MODEL=your_model
LLM_API_KEY=

Do not hardcode API credentials.

Do not add multiple provider SDKs.

## 6. Fallback Mode

Provide a deterministic mock mode.

When no API key is configured:
- Use mock extraction for predefined demo scenarios.
- Clearly identify mock results.
- Do not pretend that mock results came from an LLM.

A simple regex fallback may be used for basic MRP, quantity and date extraction, but it must not be treated as equivalent to AI extraction.

## 7. Validation

After receiving the LLM response:

- Validate JSON structure.
- Validate required schema.
- Normalize values.
- Validate dates.
- Validate quantity format.
- Validate email.
- Validate phone numbers.

Preserve the original OCR text.

Preserve the LLM's original extracted values.

## 8. Evidence Matching

Use source_text returned by the LLM to locate the corresponding OCR line.

If a match is found:
- Attach image ID.
- Attach OCR bounding box.

If a match cannot be found:
- Mark the field as unsupported by available evidence.
- Flag it for NEEDS_REVIEW.

Do not invent bounding-box coordinates.

## 9. Confidence

Do not trust an LLM's self-reported confidence as proof of correctness.

For the MVP:
- Use OCR confidence as one signal.
- Check source-text matching.
- Apply deterministic format validation.
- Flag uncertain values for review.

Avoid implementing complex confidence calibration.

## 10. Integration

Input:
Standardized OCR output from the vision module.

Output:
Structured extracted fields with source text and evidence references.

The extraction module must NOT:
- Perform OCR.
- Perform image processing.
- Decide legal compliance.
- Save directly to the database.
- Approve dataset records.
- Generate reports.

## 11. Testing

Test:
- MRP extraction.
- Net quantity extraction.
- Manufacturing date extraction.
- Manufacturer details.
- Consumer care extraction.
- Ingredient extraction.
- Missing fields.
- Invalid JSON.
- Hallucinated values.
- OCR evidence mismatch.
- Mock mode.

## Definition of Done

The extraction module must convert OCR text into structured product declarations using a single LLM call and return validated JSON with source evidence.
