
# DATABASE SCHEMA

## 1. Database

Initial database: SQLite.

ORM: SQLAlchemy.

The schema must remain compatible with PostgreSQL.

## 2. Main Tables

### users

| Field | Type |
|---|---|
| id | UUID |
| name | String |
| email | String, unique |
| password_hash | String |
| role | Enum |
| is_active | Boolean |
| created_at | DateTime |

### products

| Field | Type |
|---|---|
| id | UUID |
| product_name | String |
| brand_name | String |
| category | String |
| barcode | String, nullable |
| first_seen_at | DateTime |
| last_scanned_at | DateTime |
| repository_status | Enum |

### scans

| Field | Type |
|---|---|
| id | UUID |
| product_id | UUID, FK |
| user_id | UUID, FK |
| status | Enum |
| dataset_status | Enum |
| overall_compliance | Enum |
| created_at | DateTime |
| completed_at | DateTime, nullable |

### scan_images

| Field | Type |
|---|---|
| id | UUID |
| scan_id | UUID, FK |
| image_path | String |
| panel_type | String |
| image_hash | String |
| created_at | DateTime |

### quality_results

| Field | Type |
|---|---|
| id | UUID |
| image_id | UUID, FK |
| blur_score | Float |
| glare_score | Float |
| tilt_angle | Float |
| quality_status | Enum |

### ocr_results

| Field | Type |
|---|---|
| id | UUID |
| scan_id | UUID, FK |
| engine | String |
| raw_text | Text |
| confidence | Float |
| word_boxes_json | JSON |
| created_at | DateTime |

### extracted_fields

| Field | Type |
|---|---|
| id | UUID |
| scan_id | UUID, FK |
| field_name | String |
| extracted_value | Text |
| normalized_value | Text |
| confidence | Float |
| source_text | Text |
| evidence_json | JSON |
| extraction_source | String |
| is_manually_corrected | Boolean |

### compliance_results

| Field | Type |
|---|---|
| id | UUID |
| scan_id | UUID, FK |
| rule_id | UUID, FK |
| status | Enum |
| message | Text |
| confidence | Float |
| evidence_json | JSON |
| evaluated_at | DateTime |

### rules

| Field | Type |
|---|---|
| id | UUID |
| rule_code | String |
| rule_number | String |
| category | String |
| description | Text |
| validation_type | String |

### rule_versions

| Field | Type |
|---|---|
| id | UUID |
| rule_id | UUID, FK |
| version | String |
| rule_config | JSON |
| effective_from | Date |
| effective_to | Date, nullable |
| source | Text |
| source_url | String |
| approval_status | Enum |
| approved_by | UUID, nullable |
| approved_at | DateTime, nullable |

### ingredients

| Field | Type |
|---|---|
| id | UUID |
| standardized_name | String |
| ins_number | String, nullable |
| synonyms | JSON |

### ingredient_regulatory_status

| Field | Type |
|---|---|
| id | UUID |
| ingredient_id | UUID, FK |
| region | String |
| status | String |
| source | Text |
| source_url | String |
| effective_from | Date, nullable |
| verified_at | Date |

### ingredient_scan_results

| Field | Type |
|---|---|
| id | UUID |
| scan_id | UUID, FK |
| ingredient_id | UUID, FK |
| group | Enum |
| evidence_text | Text |

### dataset_samples

| Field | Type |
|---|---|
| id | UUID |
| scan_id | UUID, FK |
| status | Enum |
| provenance | String |
| reviewer_id | UUID, nullable |
| approved_at | DateTime, nullable |

### audit_logs

| Field | Type |
|---|---|
| id | UUID |
| user_id | UUID, nullable |
| action | String |
| entity_type | String |
| entity_id | UUID |
| details | JSON |
| created_at | DateTime |

## 3. Important Relationships

```mermaid
erDiagram
    USERS ||--o{ SCANS : creates
    PRODUCTS ||--o{ SCANS : contains
    SCANS ||--o{ SCAN_IMAGES : contains
    SCANS ||--o{ OCR_RESULTS : produces
    SCANS ||--o{ EXTRACTED_FIELDS : contains
    SCANS ||--o{ COMPLIANCE_RESULTS : produces
    RULES ||--o{ RULE_VERSIONS : has
    SCANS ||--o{ INGREDIENT_SCAN_RESULTS : detects
    INGREDIENTS ||--o{ INGREDIENT_SCAN_RESULTS : matches
    SCANS ||--o| DATASET_SAMPLES : may_become
    USERS ||--o{ AUDIT_LOGS : performs
```

## 4. Database Rules

1. Use UUID primary keys.
2. Add foreign key constraints.
3. Add indexes for frequently searched fields.
4. Store image paths, not image binaries.
5. Preserve historical rule versions.
6. Preserve original AI predictions.
7. Store human corrections separately.
8. Record all approval and rejection actions.
9. Do not delete historical inspection records during ordinary updates.
10. Use SQLAlchemy migrations for schema changes.

## 5. Dataset Lifecycle

Every scan must create a product repository record and a scan record.

The scan can be saved even if OCR or extraction fails.

The dataset sample is created or updated only through the controlled review workflow.

A repository record does not automatically become an approved dataset sample.
