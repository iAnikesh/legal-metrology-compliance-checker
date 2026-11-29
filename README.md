
# AI-Powered Legal Metrology Compliance Checker

An AI-powered web application that scans packaged product labels, extracts mandatory declarations, checks compliance against the Legal Metrology (Packaged Commodities) Rules, 2011, and identifies potentially restricted food additives.

## Project Overview

The system uses computer vision, OCR, AI-based information extraction and a rule-based validation engine to automate preliminary inspection of packaged product labels.

The application is designed initially for packaged food products, with an extensible architecture for other packaged commodity categories.

### Key Features

- Upload or capture product label images.
- Image quality assessment: blur, glare and tilt detection.
- OCR-based text recognition.
- AI-powered extraction of mandatory declarations.
- Rule-based compliance checking.
- Three compliance outcomes: PASS, FAIL and NEEDS_REVIEW.
- Ingredient screening across India, EU and USA.
- Evidence-based results with image bounding boxes.
- Automatic product repository creation from scanned products.
- New product/design detection and review queue.
- PDF and DOCX report generation.
- User authentication and role-based access.
- Inspection history and analytics dashboard.
- Versioned regulatory rules with effective dates.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, TypeScript |
| Styling | Tailwind CSS |
| Charts | Recharts |
| Backend | Python, FastAPI |
| Database | SQLite, SQLAlchemy |
| Future database | PostgreSQL |
| Image processing | OpenCV |
| OCR | Tesseract, optional PaddleOCR |
| AI extraction | Vision-capable LLM through provider adapter |
| Validation | Python rule engine |
| Reports | ReportLab, python-docx |
| Authentication | JWT, bcrypt |
| Deployment | Docker, Docker Compose |

## Repository Structure

```text
frontend/
backend/
  app/
    api/
    core/
    models/
    schemas/
    services/
    vision/
    extraction/
    rules/
    reports/
    database/
    main.py
  tests/

data/
  rules/
  additives/
  product_images/
  quarantine/
  approved/

docs/
agent_tasks/
```

## Getting Started

### Prerequisites

- Python 3.11 or 3.12 recommended.
- Node.js LTS.
- Git.
- Docker Desktop (optional).

### Backend Setup

```bash
git clone <repository-url>
cd legal-metrology-compliance-checker

cd backend

python -m venv venv

# Windows
venv\Scripts\activate

# Linux/macOS
source venv/bin/activate

pip install -r requirements.txt

uvicorn app.main:app --reload
```

Backend documentation:

http://localhost:8000/docs

### Frontend Setup

```bash
cd frontend

npm install
npm run dev
```

Frontend:

http://localhost:5173

## Environment Variables

Create a `.env` file in the backend directory.

```env
DATABASE_URL=sqlite:///./compliance.db

JWT_SECRET_KEY=change-this-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

AI_PROVIDER=mock
AI_API_KEY=

OCR_ENGINE=tesseract

MAX_UPLOAD_SIZE_MB=15
```

Never commit `.env` files or API keys.

## Dataset Strategy

The project starts without an existing product dataset.

Every successful scan automatically creates a product record in the repository.

New records are initially stored as unverified data. They are not automatically trusted as training samples.

The product lifecycle is:

```text
Product Scanned
      |
      v
Product Record Created
      |
      v
Quarantine / Pending Review
      |
      v
AI and OCR Validation
      |
      v
Human Review
      |
      v
Approved Product Dataset
```

The product repository and the trusted training dataset are separate concepts.

## Compliance Disclaimer

This application is a decision-support prototype. It does not provide legal advice or replace inspection by authorized authorities.

Regulatory rules and additive statuses must be verified against official sources. Every result should display the applicable source, effective date and rule version.

## Development

Read these documents before implementing features:

- `AGENT_MASTER.md`
- `ARCHITECTURE.md`
- `API_CONTRACT.md`
- `DATABASE_SCHEMA.md`
- `CONTRIBUTING.md`

Workstream instructions are available in `agent_tasks/`.

## License

To be decided by the project maintainers.
