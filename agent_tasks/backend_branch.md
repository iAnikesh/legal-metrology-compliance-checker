
# BACKEND MODULE — AI AGENT INSTRUCTIONS

## Objective

Build the central backend responsible for authentication, database management, API orchestration, product repository, scan lifecycle and module integration.

## Technology Stack

- Python 3.11/3.12
- FastAPI
- SQLAlchemy
- Pydantic
- SQLite
- JWT
- bcrypt
- Alembic

## Directory Ownership

```text
backend/app/
  api/
    auth.py
    scans.py
    products.py
    review.py
    dashboard.py
  core/
    config.py
    security.py
    permissions.py
  database/
    connection.py
    session.py
  models/
  schemas/
  services/
    scan_service.py
    product_service.py
    repository_service.py
    audit_service.py
  main.py
```

Shared schemas and models must follow the central contracts.

## Features

### 1. FastAPI Application

- Configure FastAPI.
- Configure CORS.
- Add API versioning.
- Add global exception handling.
- Add request validation.
- Generate OpenAPI documentation.

### 2. Authentication

Implement:
- Registration.
- Login.
- JWT creation.
- JWT verification.
- Password hashing.
- Role-based access control.

Roles:
- ADMIN
- INSPECTOR
- REVIEWER
- PUBLIC

### 3. Database

Implement SQLAlchemy models according to DATABASE_SCHEMA.md.

Use Alembic migrations.

SQLite is the initial database.

Do not introduce a separate database connection in other modules.

### 4. Product Repository

Every scan must create or identify a product record.

If a matching product exists:
- Reuse its product ID.
- Create a new scan record.
- Preserve scan history.

If no matching product exists:
- Create a new product record.
- Mark it as NEW/UNVERIFIED.

Never merge products based on name alone.

Use available barcode, brand, image hash and reviewer confirmation where appropriate.

### 5. Scan Orchestration

Implement the scan lifecycle.

```text
RECEIVED
   |
   v
PROCESSING
   |
   v
QUALITY_CHECK
   |
   v
OCR
   |
   v
EXTRACTION
   |
   v
RULE_CHECK
   |
   v
COMPLETED
```

Failure states must be recorded.

A failed OCR or extraction operation must not delete the product or scan.

### 6. File Management

- Validate file types.
- Limit upload size.
- Generate unique file names.
- Store original images.
- Store annotated images separately.
- Avoid filename collisions.
- Prevent path traversal.
- Never expose private storage paths directly.

### 7. Dataset Repository

Every scanned product must be saved automatically.

Implement:
- Product repository.
- Scan repository.
- Dataset sample records.
- Quarantine status.
- Approval status.
- Provenance.
- Reviewer history.

Do not automatically add predictions to the trusted dataset.

### 8. Review Workflow

Implement:
- Pending review listing.
- Scan details.
- Approval.
- Rejection.
- Reviewer comments.
- Audit logging.

Approval must verify that required review gates have been completed.

### 9. API Integration

Implement endpoints documented in API_CONTRACT.md.

The backend orchestrates calls to:
- Vision service.
- Extraction service.
- Rules service.
- Ingredient service.
- Report service.

Use dependency injection.

Do not import private implementation details from other modules.

### 10. Dashboard Aggregation

Provide:
- Total products.
- Total scans.
- Compliance distribution.
- Violation counts.
- Recent scans.
- Pending reviews.

Use actual database queries.

### 11. Security

- Validate all incoming data.
- Enforce roles.
- Protect uploaded files.
- Store secrets in environment variables.
- Prevent unauthorized record modification.
- Log administrative changes.

## Important Restrictions

- Do not implement OCR.
- Do not implement the rule engine.
- Do not implement AI extraction.
- Do not generate reports directly in API route files.
- Do not create duplicate SQLAlchemy models.
- Do not independently modify shared schemas.

## Testing

Test:
- Authentication.
- Authorization.
- Database operations.
- File uploads.
- Scan lifecycle.
- Product matching.
- Quarantine.
- Review approvals.
- Audit logging.
- Error handling.

## Definition of Done

The backend must provide a stable API and successfully orchestrate all processing modules.
