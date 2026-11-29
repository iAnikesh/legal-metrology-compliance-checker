
# USER FLOW DIAGRAM (UFD)

## 1. Main User Flow

```mermaid
flowchart TD
    A([Start]) --> B[Open Application]
    B --> C{Authenticated?}

    C -->|No| D[Login / Register]
    D --> C

    C -->|Yes| E[Dashboard]
    E --> F[Select New Scan]

    F --> G[Upload / Capture Images]
    G --> H[Select Product Category]
    H --> I[Image Quality Assessment]

    I --> J{Image Acceptable?}

    J -->|No| K[Show Retake Warning]
    K --> G

    J -->|Yes| L[OCR Processing]
    L --> M[AI Field Extraction]
    M --> N[Field Validation]
    N --> O[Rule Engine]
    O --> P[Ingredient Screening]
    P --> Q[Novelty Detection]

    Q --> R[Save Scan and Product]
    R --> S[Display Results]

    S --> T{Manual Review Needed?}

    T -->|Yes| U[Review Queue]
    U --> V[Reviewer Decision]
    V --> W[Update Dataset Status]

    T -->|No| X[Generate Report]
    W --> X

    X --> Y[PDF / DOCX Download]
    Y --> Z([End])
```

## 2. User Roles

### ADMIN
- Manage users.
- Manage rules.
- Approve rule versions.
- View all inspections.
- Manage application settings.

### INSPECTOR
- Scan products.
- View compliance results.
- View product repository.
- Generate reports.

### REVIEWER
- View flagged scans.
- Correct extracted fields.
- Review new product designs.
- Approve or reject dataset samples.

### PUBLIC
- Submit product scans if public scanning is enabled.
- View permitted scan results.
- Cannot access administration.

## 3. Product Scanning Flow

```mermaid
flowchart TD
    A[Upload Product Image] --> B[Validate Image]
    B --> C[Assess Quality]
    C --> D{Good Quality?}
    D -->|No| E[Request Retake]
    E --> A
    D -->|Yes| F[OCR]
    F --> G[Extract Fields]
    G --> H[Review Extracted Data]
    H --> I[Run Compliance Checks]
    I --> J[Display Results]
    J --> K[Save Product and Scan]
    K --> L[Report Generation]
```

## 4. Dataset Review Flow

```mermaid
flowchart TD
    A[New Product Scan] --> B[Repository Record]
    B --> C[Quarantine]
    C --> D[Reader Agreement Check]
    D --> E[Noise Validation]
    E --> F[Human Review]
    F --> G{Approved?}
    G -->|Yes| H[Curated Dataset]
    G -->|No| I[Rejected / Pending Correction]
    H --> J[Available for Future Model Development]
```

Important:
A product can be stored in the repository without being approved for the curated dataset.

## 5. Rule Management Flow

```mermaid
flowchart TD
    A[Admin Creates Rule Draft]
    A --> B[Add Source and Effective Date]
    B --> C[Rule Validation]
    C --> D[Authorized Approval]
    D --> E{Approved?}
    E -->|No| F[Return for Correction]
    F --> A
    E -->|Yes| G[Publish New Rule Version]
    G --> H[Rule Engine Uses Applicable Version]
```
