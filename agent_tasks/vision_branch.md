
# VISION BRANCH — MVP INSTRUCTIONS

## Objective

Build a lightweight image-to-text processing module using PaddleOCR.

The objective is to extract readable text from packaged product images and return structured OCR output to the extraction module.

Do not build a complex computer vision system.

## Technology Stack

- Python
- PaddleOCR
- OpenCV
- Pillow

Use the existing working PaddleOCR installation.

Do not install additional OCR engines.

## Directory Structure

backend/app/vision/
    __init__.py
    ocr_service.py
    quality_service.py
    service.py

## 1. Image Input

Accept product images from the backend.

Supported formats:
- JPG
- JPEG
- PNG
- WEBP

Support multiple images:
- Front panel
- Back panel
- Side panel

Keep original images unchanged.

## 2. Basic Image Quality Check

Use OpenCV for a basic blur check.

Implement:
- Image readability check.
- Basic blur detection.
- Invalid image detection.

Use Laplacian variance for blur estimation.

Return:
- blur_score
- quality_status
- warning_message

Do not implement:
- Advanced glare detection.
- Perspective correction.
- Complex image enhancement.
- Image embeddings.
- Image classification.

If an image is unreadable, return a warning.

## 3. PaddleOCR Integration

PaddleOCR is the only OCR engine for the MVP.

Use the already installed PaddleOCR package.

Implement a single reusable OCR service.

Responsibilities:
- Load PaddleOCR.
- Process uploaded images.
- Extract detected text.
- Extract bounding boxes.
- Extract recognition confidence.
- Process multiple images.

Avoid loading the OCR model repeatedly for every request. Initialize it once through the application lifecycle where practical.

## 4. Standard OCR Output

Return the following structure:

{
  "engine": "paddleocr",
  "images": [
    {
      "image_id": "uuid",
      "raw_text": "MRP Rs. 40\nNet Weight 100 g",
      "lines": [
        {
          "text": "MRP Rs. 40",
          "confidence": 0.95,
          "bounding_box": [10, 20, 200, 60]
        }
      ]
    }
  ]
}

Normalize confidence values to 0–1.

Bounding boxes must reference the original image coordinates.

## 5. Service Interface

Expose:

class VisionService:

    def assess_quality(self, image_path):
        pass

    def extract_text(self, image_paths):
        pass

The output must be compatible with the shared API schemas.

## 6. Integration

The backend provides uploaded image paths.

The vision module returns:
- Image quality information.
- OCR text.
- Bounding boxes.
- OCR confidence.

The extraction module consumes this output.

The vision module must NOT:
- Call an LLM.
- Extract legal declarations.
- Decide compliance.
- Save products to the database.
- Generate reports.

## 7. Error Handling

Handle:
- Invalid images.
- Empty images.
- OCR failure.
- Unsupported formats.
- Low-quality images.
- PaddleOCR initialization failure.

Never crash the entire application because one image fails.

Preserve scan information even when OCR fails.

## 8. Testing

Test:
- Clear product image.
- Blurry image.
- Multiple images.
- Empty image.
- Invalid image.
- OCR text extraction.
- Bounding-box output.

## Definition of Done

The module must accept product images and return OCR text, confidence and bounding boxes using PaddleOCR.
