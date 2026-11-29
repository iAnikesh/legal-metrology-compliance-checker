
## AI AND COMPUTER VISION — MVP ARCHITECTURE

The initial demo must use a lightweight OCR + LLM architecture.

### Vision

- PaddleOCR is the only OCR engine.
- OpenCV is used only for basic blur detection.
- Extract text, confidence and bounding boxes.
- Support multiple product images.
- Do not implement advanced computer vision.

### LLM Extraction

- Use one LLM API call per scan.
- Send combined OCR text, not all original images.
- Extract mandatory product declarations into JSON.
- Validate output using Pydantic.
- Preserve source text for every extracted field.
- Use OCR bounding boxes for evidence matching.
- Use mock mode when no LLM API key is configured.

### Compliance

- Use a deterministic Python rule engine.
- The LLM must never decide PASS or FAIL.
- Missing or uncertain evidence must be handled safely.

### Explicitly Excluded From MVP

- LayoutLMv3.
- Donut.
- Model training.
- Multiple independent AI readers.
- CLIP embeddings.
- Vector databases.
- Continual learning.
- Active learning automation.
- Advanced image enhancement.
- Barcode detection.

These are potential future research extensions.

### Performance Objective

Minimize:
- External API calls.
- Number of dependencies.
- Processing time.
- Memory consumption.
- Development complexity.

The application must work without a trained dataset.
