
# TESTING STRATEGY

## 1. Testing Objective

Verify that the application works from image upload through compliance evaluation and report generation.

## 2. Initial Demo Test Cases

| Test ID | Scenario | Expected Result |
|---|---|---|
| TC01 | Clear valid product image | OCR succeeds |
| TC02 | Blurry image | Retake warning |
| TC03 | Missing MRP | FAIL |
| TC04 | MRP detected correctly | PASS for MRP check |
| TC05 | Low-confidence extraction | NEEDS_REVIEW |
| TC06 | Missing manufacturer address | FAIL if absence is established |
| TC07 | Conflicting readers | NEEDS_REVIEW |
| TC08 | New product design | NEW / UNVERIFIED |
| TC09 | New product scan | Automatically saved |
| TC10 | Unapproved scan | Cannot enter curated dataset |
| TC11 | Reviewer approval | Dataset status updated |
| TC12 | Historical rule date | Correct rule version selected |
| TC13 | OCR failure | Scan record preserved |
| TC14 | PDF generation | PDF successfully downloaded |
| TC15 | DOCX generation | DOCX successfully downloaded |

## 3. Evaluation Metrics

Measure:

### OCR
- Character Error Rate.
- Word Error Rate.
- Text coverage.

### Extraction
- Precision.
- Recall.
- F1-score.

### Compliance
- Rule verdict accuracy.
- False-pass rate.
- False-fail rate.

### Dataset
- Approval rate.
- Incorrect-label rate.
- Reviewer disagreement.

### Performance
- Processing time.
- Average scan time.
- Report generation time.

## 4. Important Research Principle

The research paper has not reported actual field-trial results.

Do not present research literature scores as results achieved by this application.

Use actual test images and manually verified ground truth when reporting application performance.

## 5. Testing Dataset

Initially use:
- Synthetic product labels.
- Team-created sample labels.
- Consented photographs of actual packages.

Mark synthetic records clearly.

Do not claim that synthetic labels represent real-world OCR performance.
