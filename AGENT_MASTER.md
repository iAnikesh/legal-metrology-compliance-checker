
# MASTER INSTRUCTIONS FOR AI CODING AGENT

## 1. Project Objective

Build a fully functional web application named:

AI-Powered Legal Metrology Compliance Checker

The application must scan packaged food labels, extract mandatory declarations, validate those declarations against a versioned rule engine, identify ingredient concerns, and generate inspection reports.

The implementation must follow the research paper:

"Automated Checking of Legal Metrology Compliance and Risky-Ingredient Alerts on Packaged Food Labels Using Smartphone Scanning: A Framework and Design Study."

The system must also satisfy the project requirements described in the SIH 2026 topic details.

## 2. Core Development Principles

1. Build a working application, not just static UI screens.
2. Use modular architecture.
3. Keep frontend, backend, vision, extraction, rules and reporting independent.
4. Follow the API contracts defined in API_CONTRACT.md.
5. Follow the database structure in DATABASE_SCHEMA.md.
6. Never duplicate business logic between modules.
7. Never hardcode regulatory rules inside frontend components.
8. All regulatory rules must be stored as data.
9. All AI-generated fields must be validated.
10. Never automatically trust unverified product scans.
11. Never generate fake compliance accuracy metrics.
12. All important operations must be logged.

## 3. Technology Stack

Frontend:
- React
- Vite
- TypeScript
- Tailwind CSS
- Recharts
- Axios

Backend:
- Python
- FastAPI
- SQLAlchemy
- Pydantic
- SQLite
- JWT
- bcrypt

Computer Vision:
- OpenCV
- Tesseract OCR
- PaddleOCR as optional OCR adapter

AI:
- Vision-capable LLM provider interface
- Structured JSON extraction
- Deterministic mock provider for offline development

Reports:
- ReportLab
- python-docx

Deployment:
- Docker
- Docker Compose

## 4. Main Application Workflow

The application must implement the following pipeline.

1. User uploads or captures product images.
2. User selects product category.
3. Image quality module evaluates the image.
4. Poor-quality images trigger a retake warning.
5. Vision module performs OCR.
6. Extraction module converts OCR text into structured fields.
7. Validators check extracted values.
8. Rule engine checks applicable declarations.
9. Ingredient module screens the ingredient list.
10. Novelty module identifies potentially new product designs.
11. Backend saves the scan and its evidence.
12. Frontend displays results.
13. User can export PDF or DOCX reports.

## 5. Compliance Outcomes

Every applicable rule must produce one of three outcomes:

PASS:
The required declaration is found and passes the implemented validation checks.

FAIL:
The declaration is confirmed missing or violates an implemented deterministic check.

NEEDS_REVIEW:
The system cannot confidently determine compliance.

Examples:
- Low OCR confidence.
- Conflicting extraction results.
- Unclear photograph.
- Unsupported product category.
- Rule requiring manual or physical inspection.
- Insufficient evidence.

Do not convert uncertainty into PASS.

## 6. Mandatory Declarations

Implement the following declaration fields:

- Manufacturer name
- Manufacturer address
- Packer name
- Packer address
- Importer name
- Importer address
- Generic product name
- Net quantity
- Manufacturing or packing month/year
- MRP
- Consumer care details
- Best-before/use-by date
- Country of origin

The system must support fields being absent, unknown or not applicable.

Do not assume every field applies to every product.

## 7. Image Processing

Implement:
- Image upload.
- Image resizing.
- Blur detection.
- Glare estimation.
- Tilt estimation.
- OCR text extraction.
- OCR confidence.
- Word bounding boxes.

The OCR engine must be replaceable through an adapter.

PaddleOCR must remain optional. The application must work without PaddleOCR installed.

## 8. AI Extraction

AI must return structured JSON.

The extraction module must:
- Use OCR text as evidence.
- Extract only information supported by the source.
- Return null for unavailable fields.
- Include confidence scores.
- Preserve source text.
- Preserve bounding-box references when available.
- Reject unsupported or hallucinated values.

The LLM must never decide legal compliance.

The rule engine is responsible for compliance decisions.

## 9. Dataset Strategy

There is no initial dataset.

Implement an empty-start product repository.

Every scanned product must be saved automatically.

Use the following states:

- pending
- processing
- quarantine
- needs_review
- approved
- rejected

Every scan must have:
- Product ID
- Scan ID
- Original image reference
- OCR output
- Extracted fields
- Confidence information
- Rule results
- Product category
- Created timestamp
- Dataset status
- Provenance

A scan can exist in the product repository without being part of the trusted dataset.

### Dataset Safety Gates

Before adding a sample to the curated dataset:

1. Compare independent readers on key fields.
2. Run label-noise validation.
3. Require human verification when necessary.
4. Record reviewer and approval time.
5. Preserve the original prediction and correction history.

Never train on unverified predictions.

Actual model retraining is outside the initial demo scope.

## 10. Rule Engine

Store rules as JSON or YAML.

Each rule must contain:

- Rule ID
- Rule number
- Description
- Applicable categories
- Conditions
- Effective date
- Expiry date, if applicable
- Exceptions
- Source
- Source URL
- Approval status
- Approved by
- Version

Support historical rule evaluation.

The system must select the applicable approved rule version based on the scan's as-of date.

## 11. Ingredient Screening

Implement additive normalization using:
- Ingredient names
- INS numbers
- Synonyms

Classify additives:

GROUP A:
Not permitted in India according to the configured verified regulatory source.

GROUP B:
Permitted in India but restricted or not permitted in another configured region.

GROUP C:
No major regulatory variation identified in the configured sources.

Each record must include:
- Standardized name
- INS number
- India status
- EU status
- US status
- Regulatory source
- Last verified date

Never infer a regulatory status without a source.

## 12. Frontend Requirements

Create:
- Login page
- Dashboard
- Scan page
- Image preview
- Extraction review form
- Compliance results page
- Product repository
- Product details
- Review queue
- Rule management page
- Report download interface
- User management interface

All pages must consume real backend APIs.

Do not use hardcoded fake dashboard values after backend integration.

## 13. Reports

Generate:
- PDF report
- DOCX report

Include:
- Product details
- Scan ID
- Extracted declarations
- Compliance outcomes
- Rule numbers
- Rule versions
- Evidence images
- Bounding-box annotations
- Ingredient advisories
- Confidence warnings
- Report generation timestamp
- Legal disclaimer

## 14. Authentication

Implement:
- JWT authentication
- Password hashing
- Protected endpoints
- Role-based access

Roles:
- ADMIN
- INSPECTOR
- REVIEWER
- PUBLIC

Public users must not access administrative operations.

## 15. Error Handling

Every module must return consistent errors.

Never crash the complete application because:
- OCR fails.
- AI provider is unavailable.
- An image is unreadable.
- A rule is missing.
- A report cannot be generated.

Return an understandable error and preserve the scan record.

## 16. Integration Rules

Before implementing any module:

1. Read ARCHITECTURE.md.
2. Read API_CONTRACT.md.
3. Read DATABASE_SCHEMA.md.
4. Read CONTRIBUTING.md.
5. Read the relevant branch instruction file.

Do not independently change shared contracts.

Do not create duplicate database models.

Do not create separate authentication systems.

Do not create another API response format.

Do not change files owned by another workstream without agreement.

## 17. Testing Requirements

Implement:
- Unit tests
- API tests
- Integration tests
- Frontend tests
- OCR tests
- Rule engine tests
- Report generation tests
- Dataset lifecycle tests

Important scenarios:

1. Valid label produces PASS where all applicable implemented checks pass.
2. Missing MRP produces FAIL.
3. Unreadable MRP produces NEEDS_REVIEW.
4. Blurry image triggers quality warning.
5. Unknown product design enters quarantine.
6. New scan is saved automatically.
7. Unapproved scan cannot enter curated dataset.
8. Rule time-travel selects the correct approved version.
9. OCR failure does not crash the application.
10. PDF and DOCX can be generated.

## 18. Definition of Done

A module is complete only when:

- Its functionality works.
- It follows the shared interfaces.
- It has tests.
- It handles errors.
- It has no hardcoded secrets.
- It does not break existing modules.
- Its branch can be merged into main.
- Its README or documentation is updated where necessary.

## 19. Final Goal

The final application must demonstrate a complete end-to-end workflow:

Capture -> Quality Check -> OCR -> Extraction -> Rule Validation -> Ingredient Screening -> Dataset Storage -> Human Review -> Report Generation.

Prioritize a reliable working demo over unnecessary complexity.
