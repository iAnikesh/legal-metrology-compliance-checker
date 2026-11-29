
# API CONTRACT

Base URL:

http://localhost:8000/api/v1

All APIs return JSON unless downloading a report or uploading a file.

## 1. Authentication

### POST /auth/register

Request:

{
  "name": "Demo User",
  "email": "demo@example.com",
  "password": "password123"
}

### POST /auth/login

Request:

{
  "email": "demo@example.com",
  "password": "password123"
}

Response:

{
  "access_token": "jwt-token",
  "token_type": "bearer",
  "user": {
    "id": "uuid",
    "name": "Demo User",
    "role": "INSPECTOR"
  }
}

## 2. Product Scanning

### POST /scans

Content-Type: multipart/form-data

Fields:
- images: multiple image files
- category: food
- product_name: optional
- panel_type: optional

Response:

{
  "scan_id": "uuid",
  "product_id": "uuid",
  "status": "PROCESSING",
  "message": "Scan submitted successfully"
}

### GET /scans/{scan_id}

Response:

{
  "scan_id": "uuid",
  "product_id": "uuid",
  "status": "COMPLETED",
  "quality": {},
  "extracted_fields": {},
  "compliance_results": [],
  "ingredient_results": [],
  "novelty": {
    "status": "NEW",
    "confidence": null
  },
  "dataset_status": "QUARANTINE"
}

### GET /scans

Query parameters:
- page
- limit
- status
- category
- date_from
- date_to

## 3. Image Quality

### GET /scans/{scan_id}/quality

Response:

{
  "overall_status": "ACCEPTABLE",
  "images": [
    {
      "image_id": "uuid",
      "blur_score": 120.5,
      "glare_score": 0.08,
      "tilt_angle": 2.1,
      "quality_status": "ACCEPTABLE"
    }
  ]
}

Thresholds must be configurable and documented. Do not treat example values as universal thresholds.

## 4. Extraction

### GET /scans/{scan_id}/extraction

### PATCH /scans/{scan_id}/extraction

Request:

{
  "fields": {
    "manufacturer_name": "Example Foods",
    "manufacturer_address": "Example Address",
    "generic_name": "Biscuits",
    "net_quantity": "100 g",
    "manufacturing_date": "10/2026",
    "mrp": "40.00",
    "consumer_care": "support@example.com"
  }
}

Manual corrections must be stored separately from original AI predictions.

## 5. Compliance

### GET /scans/{scan_id}/compliance

Response:

{
  "scan_id": "uuid",
  "overall_status": "NEEDS_REVIEW",
  "results": [
    {
      "rule_id": "LM-MRP-001",
      "rule_number": "6(1)",
      "field": "mrp",
      "status": "PASS",
      "message": "MRP declaration detected",
      "confidence": 0.95,
      "source_text": "MRP Rs. 40",
      "evidence": {
        "image_id": "uuid",
        "bounding_box": [10, 20, 200, 60]
      },
      "rule_version": "1.0"
    }
  ]
}

Overall status must be calculated from applicable rule results. Do not use an AI-generated overall verdict.

## 6. Ingredients

### GET /scans/{scan_id}/ingredients

Response:

{
  "ingredients": [
    {
      "name": "Titanium Dioxide",
      "ins_number": "INS 171",
      "group": "B",
      "india_status": "PERMITTED",
      "eu_status": "NOT_PERMITTED",
      "us_status": "REQUIRES_VERIFICATION",
      "source": "Configured regulatory source",
      "last_verified": "2026-11-29"
    }
  ]
}

The example is a response-format illustration, not a substitute for verifying current regulatory status.

## 7. Product Repository

### GET /products

Query:
- search
- category
- status
- page
- limit

### GET /products/{product_id}

### GET /products/{product_id}/scans

Every product must be searchable.

## 8. Review Queue

### GET /review-queue

### GET /review-queue/{scan_id}

### POST /review-queue/{scan_id}/approve

### POST /review-queue/{scan_id}/reject

Request:

{
  "reviewer_comment": "Verified manually"
}

Only authorized reviewers can approve records.

Approval must create an audit event.

## 9. Rule Management

### GET /rules

### GET /rules/{rule_id}

### POST /rules

### PUT /rules/{rule_id}

### POST /rules/{rule_id}/approve

Rule changes must be versioned.

Never silently overwrite historical versions.

## 10. Reports

### POST /reports/{scan_id}/pdf

Returns PDF file.

### POST /reports/{scan_id}/docx

Returns DOCX file.

## 11. Dashboard

### GET /dashboard/summary

### GET /dashboard/compliance-distribution

### GET /dashboard/top-violations

### GET /dashboard/recent-scans

## 12. Standard Error Response

{
  "error": {
    "code": "OCR_PROCESSING_FAILED",
    "message": "Unable to extract text from the image",
    "details": {}
  }
}

## 13. Integration Requirements

- All IDs must use UUID strings.
- All timestamps must use ISO 8601 UTC.
- All status values must use documented uppercase enums.
- All API routes must be under /api/v1.
- Use Pydantic schemas.
- Use consistent error responses.
- Do not return SQLAlchemy models directly.
- Generate OpenAPI documentation through FastAPI.
