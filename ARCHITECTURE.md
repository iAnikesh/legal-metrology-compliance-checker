
# SYSTEM ARCHITECTURE

## 1. Architecture Overview

The application follows a modular client-server architecture.

Frontend:
React + Vite + TypeScript

Backend:
FastAPI

Database:
SQLite through SQLAlchemy

Processing:
OpenCV + OCR + AI Extraction + Rule Engine

Reporting:
ReportLab + python-docx

## 2. High-Level Architecture

```mermaid
flowchart TB
    U[User / Inspector]
    FE[React Frontend]
    API[FastAPI Backend]
    AUTH[Authentication]
    DB[(SQLite Database)]

    IMG[Image Processing]
    OCR[OCR Engine]
    EXT[AI Extraction]
    RULE[Rule Engine]
    ING[Ingredient Screening]
    NOV[Novelty Detection]
    REP[Report Generator]
    REV[Human Review]

    U --> FE
    FE --> API

    API --> AUTH
    API --> IMG
    IMG --> OCR
    OCR --> EXT
    EXT --> RULE
    RULE --> ING
    ING --> NOV

    API --> DB
    IMG --> DB
    OCR --> DB
    EXT --> DB
    RULE --> DB
    ING --> DB
    NOV --> REV
    REV --> DB

    API --> REP
    REP --> FE
```

## 3. Modular Responsibilities

### Frontend
- Capture images.
- Display processing status.
- Show extracted fields.
- Display compliance outcomes.
- Manage product repository.
- Display dashboard.

### Backend
- API orchestration.
- Authentication.
- Database operations.
- File management.
- Scan lifecycle.
- Module integration.

### Vision
- Image quality.
- Image preprocessing.
- OCR.
- Bounding boxes.
- OCR confidence.

### Extraction
- Structured field extraction.
- AI provider integration.
- Field normalization.
- Confidence validation.
- Reader disagreement detection.

### Rules
- Versioned rule storage.
- Rule applicability.
- Rule evaluation.
- Ingredient screening.
- Regulatory provenance.

### Reports and Dashboard
- PDF generation.
- DOCX generation.
- Analytics.
- Inspection history.
- Review queue interface support.

## 4. Design Principles

- Modular services.
- Single database layer.
- Shared API schemas.
- Independent processing modules.
- No duplicated business logic.
- Evidence-based decisions.
- Versioned regulatory data.
- Safe dataset ingestion.

## 5. Processing Strategy

The backend orchestrates the pipeline.

Modules must not call each other through direct database manipulation.

Use defined service interfaces.

Example:

```python
quality_result = quality_service.check(images)

ocr_result = vision_service.extract_text(images)

fields = extraction_service.extract(ocr_result)

results = rules_service.evaluate(fields)

ingredient_results = ingredient_service.check(fields)

scan = repository_service.save_scan(
    images=images,
    fields=fields,
    results=results
)
```

The code above is illustrative. Implement the actual interfaces in the corresponding modules.

## 6. Storage Architecture

Store:
- Product metadata in database.
- Scan metadata in database.
- Extracted fields in database.
- Rule versions in database.
- Ingredient records in database.
- Original images in file storage.
- Annotated images in file storage.
- Quarantined images in file storage.

Do not store large image binaries directly inside SQLite.

## 7. Dataset Architecture

Separate:

Product Repository:
Contains every product scanned by the application.

Curated Dataset:
Contains only reviewed and approved samples.

```mermaid
flowchart TD
    A[New Scan]
    B[Save to Repository]
    C[Quarantine]
    D[Independent Reader Comparison]
    E[Noise Validation]
    F[Human Review]
    G{Approved?}
    H[Curated Dataset]
    I[Rejected / Remain Quarantined]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
    G -->|Yes| H
    G -->|No| I
```

## 8. Novelty Detection

For the first demo, implement a basic similarity-based mechanism.

The system can use image hashes or image embeddings to compare scans.

If no trusted reference images exist, mark the design as:

NEW / UNVERIFIED

Do not claim that a real trained novelty classifier exists.

## 9. Future Architecture

Future research extensions:
- LayoutLMv3.
- Donut.
- Fine-tuned document understanding.
- Continual learning.
- Replay-based retraining.
- No-regression validation.
- Regional language support.
- FSSAI label validation.
- E-commerce listing checks.
