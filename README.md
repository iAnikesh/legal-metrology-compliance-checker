# AI-Powered Legal Metrology Compliance Checker

An end-to-end web application that scans packaged product labels, assesses image quality, runs OCR and AI declaration extraction, checks deterministic compliance against the **Legal Metrology (Packaged Commodities) Rules, 2011**, screens food additives across **India, EU, and USA**, and generates downloadable **PDF and DOCX** inspection reports.

## Key Implemented Features

### Scanning, Vision & Extraction Pipeline
- **Multi-Image Label Upload (`POST /api/v1/scans`)**: Supports uploading up to `10` label images per scan (`jpg`, `jpeg`, `png`, `webp`, `10 MB` max per file by default), synchronized dynamically with frontend validation via `GET /api/v1/scans/config`.
- **Content & Size Validation**: Enforces streaming upload size limits on the server (`413`), verifies actual decoded image integrity with Pillow (`422`), and automatically cleans up partially saved files on validation failure.
- **Image Quality Gating (`ACCEPTABLE` / `POOR` / `REJECTED`)**:
  - Uses OpenCV Laplacian-variance blur detection and pixel-variance/dimension checks (`VISION_BLUR_THRESHOLD`, default `100.0`).
  - `ACCEPTABLE` images proceed directly to OCR.
  - `POOR` images surface warnings and are skipped unless the user explicitly enables `allow_poor_quality=true`.
  - `REJECTED` images never run OCR; mixed-quality batches still process valid panels while preserving rejected-image metadata.
- **PaddleOCR Text & Bounding-Box Detection**: Initializes a singleton PaddleOCR (`en`) engine during FastAPI lifespan startup and extracts text lines, confidence scores, and natural-pixel bounding boxes (`[x1, y1, x2, y2]`) without mutating uploaded images.
- **AI Declaration Extraction & Offline Fallback**:
  - Combines multi-panel OCR text into a single structured extraction pass supporting **Google Gemini** (`GEMINI_API_KEY`, default `gemini-1.5-flash`) with an offline deterministic **mock/regex fallback provider** (`MockLLMProvider`) when no API key is configured.
  - Extracts and normalizes 15 declaration fields (`manufacturer_name`, `manufacturer_address`, `packer_name`, `packer_address`, `importer_name`, `importer_address`, `generic_name`, `net_quantity`, `manufacturing_date`, `packing_date`, `mrp`, `best_before_date`, `consumer_care`, `country_of_origin`, `ingredients`) and links values back to OCR bounding boxes.
- **Live Stage Synchronization**: Polls `/api/v1/scans/{scan_id}/status` with synchronized pipeline stages (`UPLOADING` -> `CHECKING_QUALITY` -> `OCR_PROCESSING` -> `EXTRACTING` -> `CHECKING_COMPLIANCE` -> `SCREENING_INGREDIENTS` -> `COMPLETED`) and preserves scan records on terminal failures (`FAILED`, `FAILED_QUALITY`, `FAILED_OCR`, `FAILED_EXTRACTION`).

### Compliance, Review & Reporting
- **Deterministic YAML Rule Engine (`data/rules/*.yaml`)**: Evaluates 13 versioned rule files with effective-date selection (`effective_from` / `effective_to`), category applicability filtering, and approval status (`approved` / `pending`), returning `PASS`, `FAIL`, or `NEEDS_REVIEW` without letting an LLM decide compliance verdicts. Admins can also create pending rule drafts (`POST /api/v1/rules`), update metadata (`PUT /api/v1/rules/{rule_id}`), and approve rules (`POST /api/v1/rules/{rule_id}/approve`) with audit logging.
- **Safety Against False Passes**: Failed OCR or failed extraction cannot produce a false `PASS` compliance outcome.
- **Multi-Region Ingredient Screening (`data/additives/additives.json`)**: Matches extracted ingredients, synonyms, and INS numbers against India, EU, and USA regulatory statuses (`Group A`, `Group B`, `Group C`).
- **Evidence Viewer & Manual Corrections**: Interactive zoomable label viewer (`AuthenticatedImage` + `EvidenceViewer`) with color-coded bounding-box overlays, plus separate manual declaration editing (`PATCH /api/v1/scans/{scan_id}/extraction`) that preserves original AI predictions and re-runs compliance evaluation.
- **Product Repository & Quarantine Lifecycle**: Deduplicates products across scans (barcode, SHA-256 image hash, or normalized brand + name) and isolates newly scanned records as `NEW` / `UNVERIFIED` with `QUARANTINED` dataset samples until approved by a human reviewer.
- **Review Queue Workflow (`/review-queue`)**: Enables `REVIEWER` and `ADMIN` roles to approve (`VERIFIED` + `RELEASED`) or reject (`REJECTED` + `QUARANTINED`) scans with review comments and audit logs.
- **PDF & DOCX Reports (`POST /api/v1/reports/{scan_id}/pdf`, `/docx`)**: Generates downloadable ReportLab PDF and `python-docx` inspection reports with declarations, rule results, additive screening, annotated label images, and disclaimers.

### Security, Auth & Analytics
- **JWT Authentication & RBAC**: `bcrypt` password hashing, `HS256` JWT tokens, audit logging, and strict ownership/role checks across scan details, reports, and image retrieval (`GET /api/v1/scans/{scan_id}/images/{image_id}` uses strict scan-image ID binding and `Path.is_relative_to()` traversal protection).
- **CORS Hardening**: Environment-aware CORS via `ENVIRONMENT`, `ALLOWED_ORIGINS`, and `FRONTEND_URL` (ignoring wildcard `*` when credentials are enabled).
- **Analytics Dashboard (`/dashboard`)**: Recharts visualizations and API metrics for compliance distribution, top rule violations, category breakdowns, inspection trends, ingredient alerts, and recent scans.

---

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite 5, Tailwind CSS, React Router, Axios, Recharts, Lucide Icons |
| Backend | Python (3.11+ / verified on 3.13), FastAPI, Uvicorn, Pydantic Settings |
| Database | SQLite (`backend/foodscan.db` with WAL mode), SQLAlchemy 2.0, Alembic |
| Computer Vision & OCR | OpenCV (`opencv-python-headless`), Pillow, PaddlePaddle, PaddleOCR |
| AI Extraction | Google Gemini API (optional `GEMINI_API_KEY`) + built-in deterministic fallback |
| Validation & Screening | Deterministic YAML Rule Engine + JSON Additives Database |
| Reports | ReportLab (PDF), `python-docx` (DOCX) |
| Authentication | `python-jose` (JWT), `bcrypt` |

---

## Repository Structure

```text
frontend/
  src/
    components/       # Layout, ErrorBanner, StatusBadge, AuthenticatedImage
    context/          # AuthContext (login/register/session state)
    features/         # ProtectedRoute, EvidenceViewer
    pages/            # Dashboard, Scan, Results, Products, ReviewQueue, Rules, Reports, Settings, Login
    services/         # Axios API client & typed service modules
backend/
  app/
    api/              # FastAPI routers (auth, scans, products, review, review-queue, dashboard, rules, reports)
    core/             # Settings, JWT security helpers, RBAC role dependencies
    database/         # SQLAlchemy engine (WAL + foreign keys) & session management
    vision/           # Quality gating (OpenCV/Pillow) & PaddleOCR service
    extraction/       # Gemini + Mock/Regex fallback extraction & evidence linking
    rules/            # YAML rule loader, versioning, applicability & deterministic evaluator
    ingredients/      # Multi-region additive screening & classifier
    reports/          # Annotated images, PDF & DOCX report generators
    services/         # Scan orchestration, product dedup/quarantine, review & audit services
    models/           # SQLAlchemy ORM models
    schemas/          # Pydantic request/response schemas
    main.py           # FastAPI app factory, lifespan DB init, admin seeding, CORS & exception handlers
  alembic/            # Alembic migration scripts
  tests/              # 108 pytest tests across vision, extraction, rules, ingredients, scans & reports
  run.py              # Standalone backend launcher (handles PYTHONPATH and backend/ CWD automatically)
data/
  rules/              # 13 versioned Legal Metrology YAML rule definitions
  additives/          # Additive regulatory lookup dataset (additives.json)
docs/                 # Architecture, data flow, deployment & testing docs
```

---

## Getting Started

### Prerequisites
- **Python 3.11+** (verified with Python `3.13.18`)
- **Node.js LTS** (with `npm`)
- **Git**

> **Important:** Start **both** the backend (`http://localhost:8000`) and frontend (`http://localhost:5173`). The Vite frontend proxies `/api/*` requests to `http://127.0.0.1:8000` — if the backend is not running, frontend API calls will fail with `Request failed with status code 500`.

### 1. Backend Setup & Run

```bash
git clone <repository-url>
cd legal-metrology-compliance-checker/backend

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# Install Python dependencies
pip install -r requirements.txt

# Optional: customize backend/.env (defaults work out of the box)
cp .env.example .env

# Start FastAPI server on http://localhost:8000
python run.py
```

Alternatively, from the repository root:

```bash
backend/venv/bin/python backend/run.py
# Or using uvicorn directly:
cd backend && PYTHONPATH=.. ./venv/bin/uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

- On startup, FastAPI automatically creates/verifies SQLite tables in `backend/foodscan.db`, seeds the default administrator user (`admin@foodscan.com` / `changeme123`), and warms up PaddleOCR (the first run downloads/caches `PP-OCRv6_medium_det` and `PP-OCRv6_medium_rec` under `~/.paddlex`).
- Backend health check: `http://localhost:8000/health`
- Interactive API docs (Swagger): `http://localhost:8000/docs`

### 2. Frontend Setup & Run

Open a new terminal window:

```bash
cd legal-metrology-compliance-checker/frontend

npm install

# Optional: customize frontend/.env
cp .env.example .env

# Start Vite dev server on http://localhost:5173
npm run dev
```

To test the built production frontend bundle locally with `/api` proxying on port `4173`:

```bash
cd frontend
npm run build
npm run preview
```

Open **`http://localhost:5173`** in your browser and sign in with:
- **Email:** `admin@foodscan.com`
- **Password:** `changeme123`

You can also create a standard `PUBLIC` account via the **Register** toggle on `/login`.

---

## Environment Variables

### Backend (`backend/.env` — see `backend/.env.example`)

```env
ENVIRONMENT=development
DEBUG=false
SECRET_KEY=your-secret-key-change-in-production-must-be-32-chars-minimum

DATABASE_URL=sqlite:///./foodscan.db
UPLOAD_DIR=uploads
MAX_UPLOAD_SIZE_MB=10
MAX_UPLOAD_FILES=10
ALLOWED_EXTENSIONS=jpg,jpeg,png,webp

# CORS (comma-separated origins; '*' is ignored when credentials are enabled)
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173,http://localhost:3000,http://localhost:8080
# In production, set ENVIRONMENT=production and FRONTEND_URL=https://app.example.com

# Default Admin Bootstrap
ADMIN_EMAIL=admin@foodscan.com
ADMIN_PASSWORD=changeme123

# Optional AI Extraction (uses offline deterministic mock/regex fallback when unset)
# GEMINI_API_KEY=
# GEMINI_MODEL=gemini-1.5-flash

# Optional Vision / OCR Tuning
# VISION_BLUR_THRESHOLD=100.0
# VISION_OCR_LANG=en
```

### Frontend (`frontend/.env` — see `frontend/.env.example`)

```env
# Default uses Vite proxy (/api -> http://127.0.0.1:8000) or same-origin reverse proxy in production
VITE_API_BASE_URL=/api/v1

# Optional: target URL used by Vite dev/preview proxy
# VITE_API_PROXY_TARGET=http://127.0.0.1:8000
```

Never commit `.env` files, secrets, or API keys.

---

## Roles & Access Control

The backend enforces a role hierarchy (`PUBLIC < INSPECTOR < REVIEWER < ADMIN`):

| Role | Capabilities |
|---|---|
| `PUBLIC` | Register/sign in, scan products, view dashboard, browse product repository, view/download reports & images for **own** scans |
| `INSPECTOR` | All `PUBLIC` permissions + view all scans, access `/reports`, submit manual extraction field corrections (`PATCH /api/v1/scans/{scan_id}/extraction`) |
| `REVIEWER` | All `INSPECTOR` permissions + approve/reject scans in `/review-queue` (promoting `NEW`/`UNVERIFIED` products to `VERIFIED` and releasing quarantined dataset samples), update products (`PUT /api/v1/products/{product_id}`) |
| `ADMIN` | Full access including `/rules` UI, creating/updating/approving YAML rules (`/api/v1/rules`), and system administration |

---

## Running Tests & Verification

### Backend (`pytest`)

Run the full 108-test backend suite from the repository root:

```bash
backend/venv/bin/pytest backend/tests -c backend/pytest.ini -v
```

Or from inside `backend/`:

```bash
cd backend && ./venv/bin/pytest tests -c pytest.ini -v
```

Sub-suites included:
- `backend/tests/vision/` — blur/quality gating & real PaddleOCR extraction + image ID mapping
- `backend/tests/extraction/` — declaration schemas, validators & Gemini/fallback extraction
- `backend/tests/rules/` — YAML loading, effective-date versioning, applicability, deterministic evaluation & admin rules API (`test_rules_api.py`)
- `backend/tests/ingredients/` — additive synonym matching & Group A/B/C classification
- `backend/tests/scans/` — upload validation, cleanup, image access security, CORS/RBAC, pipeline reliability & quarantine
- `backend/tests/reports/` — PDF/DOCX report generation, evidence rendering & API authorization

### Frontend (`TypeScript` & `Vite Build`)

```bash
cd frontend
./node_modules/.bin/tsc --noEmit
npm run build
```

---

## Dataset Quarantine Lifecycle

Every uploaded scan starts isolated from approved training datasets:

```text
Product Scanned
      |
      v
Product Created / Deduplicated (NEW / UNVERIFIED) + DatasetSample (QUARANTINED)
      |
      v
Vision Quality Gate -> PaddleOCR -> Structured Extraction -> Rule Engine -> Additive Screening
      |
      v
Human Reviewer Decision (/review-queue)
      |---> Approve -> Product VERIFIED & Sample RELEASED
      |---> Reject  -> Product stays unverified & Sample stays QUARANTINED
```

## Compliance Disclaimer

This application is a decision-support prototype and does not provide legal advice or replace inspection by authorized authorities. Regulatory rules (`data/rules/*.yaml`) and additive statuses (`data/additives/additives.json`) must be verified against official gazetted sources before enforcement action.

## Architecture & Development Docs

- [`AGENT_MASTER.md`](AGENT_MASTER.md)
- [`ARCHITECTURE.md`](ARCHITECTURE.md)
- [`API_CONTRACT.md`](API_CONTRACT.md)
- [`DATABASE_SCHEMA.md`](DATABASE_SCHEMA.md)
- [`CONTRIBUTING.md`](CONTRIBUTING.md)
- [`docs/DATA_FLOW.md`](docs/DATA_FLOW.md)
- [`docs/USER_FLOW.md`](docs/USER_FLOW.md)
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)
- [`docs/TESTING.md`](docs/TESTING.md)
