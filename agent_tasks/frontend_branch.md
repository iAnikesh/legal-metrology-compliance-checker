
# FRONTEND BRANCH — AI AGENT INSTRUCTIONS

## 1. Objective

Build the complete frontend for the AI-Powered Legal Metrology Compliance Checker.

The frontend must provide a responsive, modern web application through which users can scan packaged products, inspect extracted information, view compliance results, manage product records and download reports.

The frontend must integrate with the FastAPI backend using the API contracts defined in API_CONTRACT.md.

## 2. Technology Stack

- React
- Vite
- TypeScript
- Tailwind CSS
- React Router
- Axios
- Recharts
- Lucide React

## 3. Branch

Branch name:

frontend

All frontend development must happen in this branch.

## 4. Directory Structure

```text
frontend/
├── public/
├── src/
│   ├── assets/
│   ├── components/
│   │   ├── common/
│   │   ├── layout/
│   │   ├── forms/
│   │   └── feedback/
│   │
│   ├── pages/
│   │   ├── Login/
│   │   ├── Dashboard/
│   │   ├── Scan/
│   │   ├── Results/
│   │   ├── Products/
│   │   ├── ReviewQueue/
│   │   ├── Rules/
│   │   ├── Reports/
│   │   └── Settings/
│   │
│   ├── features/
│   │   ├── authentication/
│   │   ├── scanning/
│   │   ├── compliance/
│   │   ├── products/
│   │   ├── review/
│   │   └── dashboard/
│   │
│   ├── services/
│   │   ├── api.ts
│   │   ├── auth.service.ts
│   │   ├── scan.service.ts
│   │   ├── product.service.ts
│   │   └── report.service.ts
│   │
│   ├── hooks/
│   ├── types/
│   ├── utils/
│   ├── App.tsx
│   └── main.tsx
│
├── .env.example
├── package.json
└── vite.config.ts
```

## 5. UI Design Requirements

Build a professional enterprise-style application.

Design direction:
- Clean dashboard layout.
- Modern typography.
- Consistent spacing.
- Responsive design.
- Accessible components.
- Clear compliance status indicators.

Use:
- Green for PASS.
- Red for FAIL.
- Amber for NEEDS_REVIEW.
- Neutral grey for pending and unverified records.

Avoid unnecessary animations and visual clutter.

## 6. Authentication Module

Implement:

- Login page.
- Logout.
- JWT authentication.
- Protected routes.
- Role-based navigation.
- Unauthorized access handling.
- Session expiration handling.

Roles:

1. ADMIN
2. INSPECTOR
3. REVIEWER
4. PUBLIC

Navigation and access must depend on the authenticated user's role.

Do not implement authentication logic independently. Consume the backend authentication APIs.

## 7. Dashboard Module

Create the main dashboard.

Display:

### Summary Cards

- Total Products.
- Total Inspections.
- PASS.
- FAIL.
- NEEDS_REVIEW.
- Pending Reviews.

### Charts

Use Recharts to implement:

- Compliance distribution.
- Inspection trends.
- Most common violations.
- Product category distribution.
- Ingredient alerts.

### Recent Activity

Display:
- Recently scanned products.
- Latest inspections.
- Pending reviews.
- Recently detected violations.

All values must come from backend APIs.

Do not hardcode dashboard statistics.

Show proper empty states when no products have been scanned.

## 8. Product Scanning Module

This is one of the most important frontend features.

Create an interface for uploading or capturing product images.

### Requirements

- Upload multiple images.
- Capture photographs using mobile camera.
- Preview uploaded images.
- Remove images.
- Select product category.
- Select panel type.
- Submit scan.

Supported panels:
- Front.
- Back.
- Side.

Support mobile camera capture using HTML file input and the appropriate capture attribute.

### Image Upload

Display:
- File name.
- Image preview.
- Upload status.
- Image validation errors.
- Image quality results.

### Processing Interface

Show processing stages:

1. Uploading images.
2. Checking image quality.
3. Reading text using OCR.
4. Extracting product information.
5. Checking compliance rules.
6. Screening ingredients.
7. Generating final results.

Use actual backend processing status.

Do not simulate successful processing when the backend has failed.

## 9. Extraction Review Module

Display all extracted product declarations.

Fields:

- Manufacturer name.
- Manufacturer address.
- Packer name.
- Packer address.
- Importer name.
- Importer address.
- Generic product name.
- Net quantity.
- Manufacturing date.
- Packing date.
- MRP.
- Best-before date.
- Consumer care details.
- Country of origin.
- Ingredients.

Each field must display:

- Extracted value.
- Confidence score.
- Source text.
- Evidence reference.
- Extraction status.

Allow authorized users to correct extracted values.

Clearly distinguish:

- AI extracted value.
- Manually corrected value.
- Missing value.
- Low-confidence value.

Never overwrite the original AI prediction.

## 10. Compliance Results Module

Create a detailed compliance results page.

Display:

### Overall Status

- PASS.
- FAIL.
- NEEDS_REVIEW.

### Individual Rule Results

For each rule show:

- Declaration name.
- Rule number.
- Rule description.
- Extracted value.
- Compliance status.
- Explanation.
- Confidence.
- Rule version.
- Effective date.
- Regulatory source.

### Evidence

When a user selects a rule result, display the associated product image and highlighted evidence.

Do not calculate compliance inside frontend components.

The backend rule engine is the only authority for compliance decisions.

## 11. Evidence Viewer

Implement an image viewer with bounding-box overlays.

Color coding:

- Green: PASS.
- Red: FAIL.
- Amber: NEEDS_REVIEW.

Requirements:

- Display original image.
- Display extracted text regions.
- Highlight selected field.
- Support multiple bounding boxes.
- Support zoom and image resizing.
- Display evidence details when a box is selected.

Use coordinates returned by the backend.

Ensure coordinates remain aligned when the image is resized.

## 12. Product Repository

Create a searchable product repository.

Display:

- Product name.
- Brand.
- Category.
- Barcode.
- First scanned date.
- Last scanned date.
- Number of scans.
- Repository status.

Implement:

- Search.
- Category filtering.
- Status filtering.
- Pagination.
- Product detail page.
- Previous scan history.

Important:

Every scanned product must appear in the repository, including unverified products.

Do not hide quarantined products.

Clearly identify new and unverified designs.

## 13. Review Queue

Create a review management interface.

Display:

- New product designs.
- Low-confidence scans.
- Reader disagreements.
- Unverified product records.
- Pending dataset approvals.

Review details should include:

- Original product image.
- OCR results.
- AI extracted fields.
- Reader comparison.
- Compliance results.
- Reviewer comments.

Actions:

- Approve.
- Reject.
- Request correction.

Only show actions permitted by the authenticated user's role.

Approval must call the backend API.

## 14. Rule Management Interface

Create an admin-only rule management interface.

Display:

- Rule ID.
- Rule number.
- Description.
- Category.
- Version.
- Effective date.
- Source.
- Approval status.

Features:

- View rule.
- Create rule draft.
- Edit draft.
- View rule history.
- Submit for approval.
- View approved rules.

Do not implement rule evaluation in frontend.

## 15. Ingredient Screening Interface

Display identified ingredients.

Each ingredient should show:

- Ingredient name.
- INS number.
- Group A/B/C.
- India regulatory status.
- EU regulatory status.
- US regulatory status.
- Source.
- Last verified date.

Use clear visual distinctions for regulatory advisories.

Do not provide independent health recommendations.

## 16. Reports Interface

Provide:

- PDF download.
- DOCX download.
- Report details.
- Inspection summary.
- Download status.

Connect to:

POST /api/v1/reports/{scan_id}/pdf

POST /api/v1/reports/{scan_id}/docx

Do not generate legal reports inside frontend.

The backend owns report generation.

## 17. API Integration

Use a centralized Axios client.

Configure:

- Base URL.
- JWT authorization header.
- Request interceptors.
- Response interceptors.
- Error handling.
- Authentication expiration.

Use environment variables.

Example:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

All API routes must follow API_CONTRACT.md.

## 18. State Management

Use React hooks and Context where appropriate.

Avoid unnecessary global state.

Separate:
- Authentication state.
- User information.
- Scan state.
- Product state.
- Review state.

Use reusable components and typed API responses.

## 19. Important Restrictions

The frontend agent must NOT:

1. Implement OCR.
2. Implement image processing.
3. Implement AI extraction.
4. Implement compliance validation.
5. Create independent backend endpoints.
6. Create database models.
7. Hardcode dashboard statistics.
8. Generate fake compliance results.
9. Modify shared API contracts independently.
10. Modify backend module files.

## 20. Testing

Test:

- Login and logout.
- Role-based navigation.
- Protected routes.
- Image upload.
- Camera capture.
- Multiple image previews.
- Scan submission.
- Processing status.
- Extraction display.
- Manual corrections.
- Compliance results.
- Bounding-box overlays.
- Product repository.
- Review queue.
- PDF download.
- DOCX download.
- Mobile responsiveness.

## 21. Definition of Done

The frontend is complete when:

- All required pages are implemented.
- All major interactions work.
- APIs are integrated.
- Authentication works.
- Scanning workflow works.
- Compliance results display correctly.
- Evidence overlays work.
- Product repository works.
- Reports can be downloaded.
- No critical console errors remain.
- Frontend tests pass.
- The frontend can run independently against the backend API.

## 22. Final Deliverable

A fully functional, responsive React frontend integrated with the Legal Metrology Compliance Checker backend.
