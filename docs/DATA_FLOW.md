
# DATA FLOW DIAGRAM (DFD)

## 1. Level 0 — Context Diagram

```mermaid
flowchart LR
    U[User / Inspector]
    A[Legal Metrology Compliance System]
    R[Reviewer]
    ADM[Administrator]
    LLM[External AI Provider]

    U -->|Product Images and Scan Request| A
    A -->|Compliance Results and Reports| U

    A -->|Flagged Scans| R
    R -->|Corrections and Approval| A

    ADM -->|Rules and User Management| A
    A -->|Rule and Audit Information| ADM

    A -->|OCR Text and Image Context| LLM
    LLM -->|Structured Extraction| A
```

## 2. Level 1 — Main Data Flow

```mermaid
flowchart TD
    U[User]
    P1((1.0 Authentication))
    P2((2.0 Image Processing))
    P3((3.0 OCR and Extraction))
    P4((4.0 Compliance Validation))
    P5((5.0 Ingredient Screening))
    P6((6.0 Report Generation))
    P7((7.0 Dataset Management))
    P8((8.0 Dashboard))
    P9((9.0 Rule Management))

    D1[(D1 Users)]
    D2[(D2 Product Repository)]
    D3[(D3 Rule Store)]
    D4[(D4 Ingredient Database)]
    D5[(D5 Curated Dataset)]
    D6[(D6 Inspection Records)]

    U -->|Credentials| P1
    P1 <--> D1

    U -->|Product Images| P2
    P2 -->|Quality Checked Images| P3
    P3 -->|Extracted Fields and Evidence| P4

    P4 <--> D3
    P4 -->|Compliance Results| P5

    P5 <--> D4
    P5 -->|Final Results| P6
    P6 -->|PDF / DOCX| U

    P2 --> D2
    P3 --> D6
    P4 --> D6
    P5 --> D6

    D2 --> P7
    D6 --> P7
    P7 -->|Approved Samples| D5

    D6 --> P8
    P8 -->|Analytics| U

    U -->|Rule Draft / Approval| P9
    P9 --> D3
```

## 3. Level 2 — Scanning Process

```mermaid
flowchart TD
    A[Uploaded Images]
    B((2.1 Validate Image))
    C((2.2 Quality Assessment))
    D((2.3 Preprocessing))
    E((2.4 OCR))
    F((2.5 Field Extraction))
    G((2.6 Evidence Matching))
    H[(Scan Storage)]
    I[Structured Field Output]

    A --> B
    B --> C
    C -->|Poor Quality| A
    C -->|Acceptable| D
    D --> E
    E --> F
    F --> G
    G --> I
    I --> H
```

## 4. Level 2 — Compliance Process

```mermaid
flowchart TD
    A[Extracted Fields]
    B((3.1 Identify Applicable Rules))
    C[(Versioned Rule Store)]
    D((3.2 Validate Field Presence))
    E((3.3 Validate Format))
    F((3.4 Validate Confidence))
    G((3.5 Assign Outcome))
    H[PASS]
    I[FAIL]
    J[NEEDS_REVIEW]

    A --> B
    C --> B
    B --> D
    D --> E
    E --> F
    F --> G
    G --> H
    G --> I
    G --> J
```

## 5. Level 2 — Dataset Ingestion

```mermaid
flowchart TD
    A[New Scan]
    B[(Product Repository)]
    C[(Quarantine)]
    D((Two Reader Agreement))
    E((Noise Validation))
    F((Human Review))
    G{Approved?}
    H[(Curated Dataset)]
    I[(Rejected / Pending Records)]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
    G -->|Yes| H
    G -->|No| I
```

## 6. Data Stores

D1: User Database

D2: Product Repository

D3: Versioned Legal Metrology Rule Store

D4: Ingredient Regulatory Database

D5: Curated and Approved Dataset

D6: Inspection and Scan History

The quarantine area is part of the dataset management lifecycle and must remain separate from the curated dataset.
