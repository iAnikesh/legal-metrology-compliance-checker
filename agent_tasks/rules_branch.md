
# RULE ENGINE AND INGREDIENT SCREENING — AI AGENT INSTRUCTIONS

## Objective

Develop the regulatory rule engine and ingredient screening module.

This module is responsible for deciding whether extracted declarations satisfy configured compliance checks.

The LLM must never make the final compliance decision.

## Technology Stack

- Python
- Pydantic
- SQLAlchemy integration through shared interfaces
- JSON/YAML
- RapidFuzz

## Directory Ownership

```text
backend/app/rules/
  __init__.py
  engine.py
  evaluator.py
  applicability.py
  versioning.py
  validators.py
  rule_loader.py

backend/app/ingredients/
  __init__.py
  normalizer.py
  classifier.py
  screening.py
  service.py

data/
  rules/
  additives/
```

## 1. Rule Engine

Implement data-driven rules.

Do not hardcode legal requirements inside Python conditions.

Example rule:

```yaml
id: LM-MRP-001
rule_number: "6(1)"
description: Retail sale price must be declared.

category:
  - food

field: mrp

validation:
  type: field_present
  required: true

effective_from: "2011-04-01"
effective_to: null

source:
  name: Legal Metrology (Packaged Commodities) Rules, 2011
  url: ""

approval:
  status: pending
  approved_by: null
```

This is an implementation example, not a legally verified final rule record.

## 2. Rule Structure

Each rule must contain:

- ID.
- Rule number.
- Description.
- Applicable category.
- Conditions.
- Exceptions.
- Effective date.
- Expiry date.
- Source.
- Source URL.
- Validation method.
- Approval status.
- Version.

## 3. Rule Applicability

Before evaluating a rule:

1. Identify the product category.
2. Determine whether the rule applies.
3. Check exceptions.
4. Select the applicable approved version.
5. Evaluate the field.

Rules must support category-specific applicability.

## 4. Versioned Rules

Implement historical rule evaluation.

Example:

```text
Rule Version 1:
Effective from 2025-01-01

Rule Version 2:
Effective from 2026-02-01
```

A scan performed with an as-of date must use the correct approved version for that date.

Never overwrite historical versions.

A rule update must not silently change historical inspection results.

## 5. Compliance Outcomes

PASS:
Required field is present and satisfies the implemented validation.

FAIL:
A deterministic violation is established.

NEEDS_REVIEW:
Insufficient evidence, low confidence, ambiguity or unsupported validation.

Priority:
Uncertainty must never be converted to PASS.

## 6. Initial High-Feasibility Checks

Implement the six high-feasibility declaration checks identified in the research paper:

1. Manufacturer/packer/importer name and address.
2. Generic product name.
3. Net quantity.
4. Month and year of manufacture/packing/import.
5. Retail sale price (MRP).
6. Consumer care details.

These checks require field extraction and validation.

Do not claim that a declaration's placement, letter size or legal prominence is verified merely because its text was found.

## 7. Medium-Feasibility Checks

Add configurable checks for:

- Best-before/use-by date.
- Country of origin for imported goods.
- Principal display panel requirements.
- Letter size requirements.

Checks that cannot be reliably automated from the available evidence must return NEEDS_REVIEW.

## 8. Low-Feasibility Checks

The research paper identifies:
- Legibility and prominence.
- Price not altered after printing.

These require additional judgement or physical inspection.

Do not claim these are automatically verified.

Clearly explain why manual inspection is required.

## 9. Ingredient Screening

Normalize ingredient names using:
- Standard names.
- INS numbers.
- Synonyms.

Implement three groups.

GROUP A:
Not permitted in India according to the configured official regulatory source.

GROUP B:
Permitted in India but restricted or not permitted in at least one other configured region.

GROUP C:
No major regulatory difference identified.

Display the reason and source.

## 10. Initial Additive Examples

The research paper discusses:

Potassium bromate:
Group A example.

Titanium dioxide / INS 171:
Group B example.

These are research examples. Before production or a current legal claim, verify the applicable regulatory status and source.

## 11. Rule Time Travel

Implement an as-of date parameter.

Example:

```text
Product: Pan Masala
As-of date: 2025-12-01

Product: Pan Masala
As-of date: 2026-02-01
```

The system should select the relevant rule version and explain the difference.

The paper describes the pan masala retail-price amendment effective 1 February 2026.

Verify the Gazette notification and actual effective provision before configuring the final rule.

## 12. Explainability

Every rule result must provide:

- Rule number.
- Rule description.
- Applicable version.
- Source.
- Effective date.
- Extracted field.
- Validation result.
- Reason.
- Evidence reference.

## 13. Integration Contract

Input:
Structured extracted fields.

Output:
List of compliance results.

The module must not:
- Perform OCR.
- Extract fields using an LLM.
- Generate PDF reports.
- Modify uploaded images.
- Approve dataset samples.

## 14. Testing

Test:
- Missing MRP.
- Present MRP.
- Invalid quantity.
- Missing manufacturer address.
- Missing consumer care details.
- Unsupported categories.
- Rule exceptions.
- Historical rule versions.
- Ingredient synonym mapping.
- Group A classification.
- Group B classification.
- Low-confidence extraction.
- Unapproved rules excluded from evaluation.

## Definition of Done

The rule engine must produce explainable, reproducible compliance outcomes from structured fields and approved versioned rules.
