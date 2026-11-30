"""
Scan lifecycle orchestration service.

Lifecycle:
  RECEIVED -> PROCESSING -> QUALITY_CHECK -> OCR -> EXTRACTION -> RULE_CHECK -> COMPLETED

Failure states are recorded without deleting the product or scan.
Orchestrates VisionService, ExtractionService, Rule Engine, and Ingredient Screening.
"""
import io
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import settings
from backend.app.extraction.service import ExtractionService
from backend.app.ingredients.service import run_ingredient_screening
from backend.app.models.product import ProductStatusEnum
from backend.app.models.review import (
    ApprovalStatus,
    DatasetSample,
    QuarantineStatus,
    ReviewPriority,
    ReviewRequest,
)
from backend.app.models.scan import (
    ComplianceStatus,
    Ingredient,
    Scan,
    ScanStatus,
    Violation,
    ViolationSeverity,
)
from backend.app.rules.engine import overall_status as derive_overall_compliance
from backend.app.rules.engine import run_compliance_check
from backend.app.services.audit_service import AuditService
from backend.app.services.repository_service import ProductRepository, compute_image_hash
from backend.app.vision import QUALITY_ACCEPTABLE, QUALITY_POOR, QUALITY_REJECTED, VisionService, get_vision_service

logger = logging.getLogger(__name__)

_COMPLIANCE_TO_DB = {
    "PASS": ComplianceStatus.COMPLIANT,
    "FAIL": ComplianceStatus.NON_COMPLIANT,
    "NEEDS_REVIEW": ComplianceStatus.WARNING,
    "PENDING": ComplianceStatus.PENDING,
}

_DB_TO_COMPLIANCE = {
    ComplianceStatus.COMPLIANT: "PASS",
    ComplianceStatus.NON_COMPLIANT: "FAIL",
    ComplianceStatus.WARNING: "NEEDS_REVIEW",
    ComplianceStatus.PENDING: "PENDING",
    ComplianceStatus.ERROR: "FAIL",
}

_FIELD_LABELS = {
    "manufacturer_name": "Manufacturer Name",
    "manufacturer_address": "Manufacturer Address",
    "packer_name": "Packer Name",
    "packer_address": "Packer Address",
    "importer_name": "Importer Name",
    "importer_address": "Importer Address",
    "generic_name": "Generic Product Name",
    "net_quantity": "Net Quantity",
    "manufacturing_date": "Manufacturing Date",
    "packing_date": "Packing Date",
    "mrp": "MRP",
    "best_before_date": "Best-Before Date",
    "consumer_care": "Consumer Care Details",
    "country_of_origin": "Country of Origin",
    "ingredients": "Ingredients",
}


_STAGE_BY_STATUS = {
    ScanStatus.RECEIVED: "UPLOADING",
    ScanStatus.PROCESSING: "CHECKING_QUALITY",
    ScanStatus.QUALITY_CHECK: "CHECKING_QUALITY",
    ScanStatus.OCR: "OCR_PROCESSING",
    ScanStatus.EXTRACTION: "EXTRACTING",
    ScanStatus.RULE_CHECK: "CHECKING_COMPLIANCE",
    ScanStatus.COMPLETED: "COMPLETED",
    ScanStatus.FAILED: "FAILED",
    ScanStatus.FAILED_QUALITY: "FAILED_QUALITY",
    ScanStatus.FAILED_OCR: "FAILED_OCR",
    ScanStatus.FAILED_EXTRACTION: "FAILED_EXTRACTION",
}

_PIL_FORMAT_TO_EXTS = {
    "JPEG": {"jpg", "jpeg"},
    "PNG": {"png"},
    "WEBP": {"webp"},
}

_CHUNK_SIZE_BYTES = 64 * 1024


def db_compliance_to_api(status_val: Optional[ComplianceStatus | str]) -> str:
    """Convert internal ComplianceStatus enum to PASS/FAIL/NEEDS_REVIEW/PENDING."""
    if isinstance(status_val, ComplianceStatus):
        return _DB_TO_COMPLIANCE.get(status_val, "PENDING")
    if isinstance(status_val, str):
        try:
            return _DB_TO_COMPLIANCE[ComplianceStatus(status_val)]
        except ValueError:
            return status_val
    return "PENDING"


def resolve_scan_stage(scan: Scan) -> str:
    """Map database ScanStatus and stored stage metadata to a consistent UI stage key."""
    ext_stage = (scan.extracted_data or {}).get("current_stage")
    if isinstance(ext_stage, str) and ext_stage:
        return ext_stage
    if isinstance(scan.status, ScanStatus):
        return _STAGE_BY_STATUS.get(scan.status, scan.status.value)
    return str(scan.status)


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------

def _validate_extension(filename: str) -> str:
    """Raise HTTPException if extension is not allowed, return extension."""
    ext = Path(filename).suffix.lstrip(".").lower()
    if ext not in settings.allowed_extensions_list:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File type '.{ext or 'none'}' is not allowed. Allowed: {settings.allowed_extensions_list}",
        )
    return ext


def _validate_image_content(content: bytes, filename: str) -> None:
    """Verify bytes represent a readable, supported, non-corrupted image."""
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Uploaded file '{filename}' is empty (0 bytes).",
        )

    allowed_exts = set(settings.allowed_extensions_list)
    try:
        with Image.open(io.BytesIO(content)) as img:
            pil_format = (img.format or "").upper()
            img.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File '{filename}' is not a valid or readable image: {exc}",
        ) from exc

    matched_exts = _PIL_FORMAT_TO_EXTS.get(pil_format)
    if not matched_exts or not matched_exts.intersection(allowed_exts):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported image content format '{pil_format or 'UNKNOWN'}' in '{filename}'. "
                f"Supported formats: {settings.allowed_extensions_list}."
            ),
        )

    try:
        with Image.open(io.BytesIO(content)) as img:
            img.load()
            width, height = img.size
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Image '{filename}' has corrupted pixel data: {exc}",
        ) from exc

    if width <= 0 or height <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Image '{filename}' has invalid dimensions ({width}x{height}).",
        )


def _cleanup_paths(paths: Sequence[Path]) -> None:
    """Delete staged files safely when a batch upload or DB transaction aborts."""
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Failed to remove staged file %s during cleanup: %s", path, exc)


def _safe_filename(original: str, file_id: str) -> str:
    """Generate a unique, path-traversal-safe filename."""
    ext = Path(original).suffix.lstrip(".").lower()
    return f"{file_id}.{ext}"


def _get_upload_subdir(label: str) -> Path:
    """Return and create the upload subdirectory."""
    path = Path(settings.UPLOAD_DIR) / label
    path.mkdir(parents=True, exist_ok=True)
    return path


async def _read_bounded_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Read UploadFile in chunks without unbounded memory growth beyond max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_CHUNK_SIZE_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def save_upload_file(
    file: UploadFile,
    file_id: str,
) -> tuple[str, str, int, str, Path]:
    """Validate extension, size, and image structure before writing to disk.

    Returns (relative_path, safe_filename, file_size, image_hash, dest_path).
    """
    display_name = file.filename or "unknown.jpg"
    _validate_extension(display_name)

    content = await _read_bounded_upload(file, settings.max_upload_size_bytes)
    _validate_image_content(content, display_name)

    file_size = len(content)
    image_hash = compute_image_hash(content)
    safe_name = _safe_filename(display_name, file_id)
    dest_dir = _get_upload_subdir("originals")
    dest_path = dest_dir / safe_name

    try:
        with open(dest_path, "wb") as f:
            f.write(content)
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise

    relative_path = (Path("originals") / safe_name).as_posix()
    return relative_path, safe_name, file_size, image_hash, dest_path


# ---------------------------------------------------------------------------
# Scan service
# ---------------------------------------------------------------------------

class ScanService:
    def __init__(self, db: Session):
        self.db = db
        self.product_repo = ProductRepository(db)
        self.audit = AuditService(db)

    def _update_status(self, scan: Scan, new_status: ScanStatus, error: Optional[str] = None):
        scan.status = new_status
        if error:
            scan.error_message = error
        scan.updated_at = datetime.now(timezone.utc)
        self.db.flush()

    async def create_scan(
        self,
        file: UploadFile,
        user_id: str,
        product_name: Optional[str] = None,
        barcode: Optional[str] = None,
        brand: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Scan:
        return await self.process_scan_upload(
            files=[file],
            user_id=user_id,
            category="food",
            product_name=product_name,
            barcode=barcode,
            brand=brand,
            ip_address=ip_address,
        )

    async def create_scan_from_upload(
        self,
        files: Sequence[UploadFile],
        user_id: str,
        category: str = "food",
        product_name: Optional[str] = None,
        panel_types: Optional[Sequence[str]] = None,
        barcode: Optional[str] = None,
        brand: Optional[str] = None,
        ip_address: Optional[str] = None,
        allow_poor_quality: bool = False,
    ) -> tuple[Scan, list[dict[str, Any]], bool]:
        """Validate/store uploads and persist initial Scan + quarantined Product records safely."""
        if not files:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="At least one product image must be provided",
            )
        if len(files) > settings.MAX_UPLOAD_FILES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Maximum {settings.MAX_UPLOAD_FILES} images allowed per scan upload.",
            )

        scan_id = str(uuid.uuid4())
        saved_images: list[dict[str, Any]] = []
        written_paths: list[Path] = []

        try:
            for idx, upload in enumerate(files):
                image_id = str(uuid.uuid4())
                panel = (
                    panel_types[idx]
                    if panel_types and idx < len(panel_types)
                    else ("front" if idx == 0 else "back")
                )
                rel_path, safe_name, file_size, image_hash, dest_path = await save_upload_file(upload, image_id)
                written_paths.append(dest_path)

                saved_images.append(
                    {
                        "image_id": image_id,
                        "url": f"/api/v1/scans/{scan_id}/images/{image_id}",
                        "file_name": upload.filename or safe_name,
                        "safe_name": safe_name,
                        "panel_type": panel,
                        "relative_path": rel_path,
                        "image_path": str(dest_path.resolve()),
                        "file_size": file_size,
                        "image_hash": image_hash,
                    }
                )

            primary = saved_images[0]
            all_hashes = [img["image_hash"] for img in saved_images]
            product, created = self.product_repo.find_or_create(
                name=product_name,
                brand=brand,
                barcode=barcode,
                image_hash=primary["image_hash"],
                created_by=user_id,
                extra_image_hashes=all_hashes,
            )
            if not product.category:
                product.category = category
                self.db.flush()

            initial_data = {
                "category": category,
                "product_name": product.name,
                "current_stage": "CHECKING_QUALITY",
                "allow_poor_quality": bool(allow_poor_quality),
                "images": self._public_images_list(saved_images),
                "novelty": {"status": "NEW" if created else "KNOWN", "confidence": None},
                "dataset_status": "QUARANTINE",
            }

            scan = Scan(
                id=scan_id,
                product_id=product.id,
                user_id=user_id,
                status=ScanStatus.PROCESSING,
                original_image_path=primary["relative_path"],
                file_name=primary["safe_name"],
                file_size=primary["file_size"],
                image_hash=primary["image_hash"],
                extracted_data=initial_data,
                compliance_status=ComplianceStatus.PENDING,
                violation_count=0,
            )
            self.db.add(scan)
            self.db.flush()

            sample = DatasetSample(
                id=str(uuid.uuid4()),
                scan_id=scan.id,
                product_id=product.id,
                quarantine_status=QuarantineStatus.QUARANTINED,
                approval_status=ApprovalStatus.PENDING,
                provenance={
                    "source": "scan_upload",
                    "user_id": user_id,
                    "product_created": created,
                    "category": category,
                },
            )
            self.db.add(sample)

            review = ReviewRequest(
                id=str(uuid.uuid4()),
                scan_id=scan.id,
                requested_by=user_id,
                priority=ReviewPriority.MEDIUM,
            )
            self.db.add(review)
            self.db.commit()

            self.audit.log(
                action="scan.created",
                user_id=user_id,
                resource_type="scan",
                resource_id=scan.id,
                details={
                    "product_id": product.id,
                    "product_created": created,
                    "image_count": len(saved_images),
                },
                ip_address=ip_address,
            )
            self.db.commit()
            return scan, saved_images, created
        except HTTPException:
            self.db.rollback()
            _cleanup_paths(written_paths)
            raise
        except Exception as exc:
            logger.exception("Scan upload initialization failed: %s", exc)
            self.db.rollback()
            _cleanup_paths(written_paths)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to initialize scan upload: {exc}",
            ) from exc

    async def process_scan_upload(
        self,
        files: Sequence[UploadFile],
        user_id: str,
        category: str = "food",
        product_name: Optional[str] = None,
        panel_types: Optional[Sequence[str]] = None,
        barcode: Optional[str] = None,
        brand: Optional[str] = None,
        ip_address: Optional[str] = None,
        allow_poor_quality: bool = False,
    ) -> Scan:
        """Store uploaded images, create repository records, and run the pipeline synchronously."""
        scan, saved_images, created = await self.create_scan_from_upload(
            files=files,
            user_id=user_id,
            category=category,
            product_name=product_name,
            panel_types=panel_types,
            barcode=barcode,
            brand=brand,
            ip_address=ip_address,
            allow_poor_quality=allow_poor_quality,
        )
        return self.execute_scan_pipeline(
            scan_id=scan.id,
            saved_images=saved_images,
            allow_poor_quality=allow_poor_quality,
            product_created=created,
        )

    @staticmethod
    def _public_images_list(saved_images: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "image_id": img["image_id"],
                "url": img["url"],
                "panel_type": img.get("panel_type", "front"),
                "file_name": img.get("file_name"),
                "relative_path": img["relative_path"],
                "width": img.get("width"),
                "height": img.get("height"),
            }
            for img in saved_images
        ]

    def _commit_stage(
        self,
        scan: Scan,
        new_status: ScanStatus,
        stage_name: str,
        extracted_updates: Optional[dict[str, Any]] = None,
        error_message: Optional[str] = None,
    ) -> None:
        data = dict(scan.extracted_data or {})
        if extracted_updates:
            data.update(extracted_updates)
        data["current_stage"] = stage_name
        scan.extracted_data = data
        scan.status = new_status
        if error_message is not None:
            scan.error_message = error_message
        scan.updated_at = datetime.now(timezone.utc)
        self.db.commit()

    def execute_scan_pipeline(
        self,
        scan_id: str,
        saved_images: Sequence[dict[str, Any]],
        allow_poor_quality: bool = False,
        product_created: Optional[bool] = None,
    ) -> Scan:
        """Run Vision -> Quality Gating -> OCR -> Extraction -> Rules -> Ingredients safely."""
        started_at = time.monotonic()
        scan = self.get_scan(scan_id)
        if not scan:
            raise LookupError(f"Scan '{scan_id}' not found")

        image_list = [dict(img) for img in saved_images]
        ext_data = dict(scan.extracted_data or {})
        category = ext_data.get("category") or (scan.product.category if scan.product else None) or "food"
        is_created = (
            product_created
            if product_created is not None
            else (ext_data.get("novelty", {}).get("status") == "NEW")
        )

        try:
            # 1. Image Quality Assessment
            self._commit_stage(scan, ScanStatus.QUALITY_CHECK, "CHECKING_QUALITY")
            vision_service = get_vision_service()
            vision_input = [
                {"image_id": img["image_id"], "image_path": img["image_path"]}
                for img in image_list
            ]
            quality_payload = vision_service.assess_batch(vision_input)

            quality_by_id = {q["image_id"]: q for q in quality_payload.get("images", [])}
            for img in image_list:
                q_item = quality_by_id.get(img["image_id"], {})
                img["width"] = q_item.get("width")
                img["height"] = q_item.get("height")
                img["url"] = img.get("url") or f"/api/v1/scans/{scan.id}/images/{img['image_id']}"

            eligible_count = sum(
                1
                for q in quality_payload.get("images", [])
                if q.get("quality_status") == QUALITY_ACCEPTABLE
                or (allow_poor_quality and q.get("quality_status") == QUALITY_POOR)
            )

            if eligible_count == 0:
                ocr_payload = vision_service.run_ocr_for_quality(
                    vision_input,
                    quality_payload,
                    allow_poor=allow_poor_quality,
                )
                poor_warnings = [
                    q.get("warning_message")
                    for q in quality_payload.get("images", [])
                    if q.get("quality_status") == QUALITY_POOR and q.get("warning_message")
                ]
                rejected_reasons = [
                    q.get("warning_message")
                    for q in quality_payload.get("images", [])
                    if q.get("quality_status") == QUALITY_REJECTED and q.get("warning_message")
                ]
                if rejected_reasons and not poor_warnings:
                    err_msg = rejected_reasons[0]
                elif poor_warnings:
                    err_msg = (
                        f"{poor_warnings[0]} Submit with quality override enabled to run OCR anyway."
                    )
                else:
                    err_msg = "All uploaded images failed quality assessment before OCR."

                scan.compliance_result = {
                    "overall_status": "NEEDS_REVIEW",
                    "results": [],
                    "ingredient_results": [],
                }
                scan.compliance_status = ComplianceStatus.WARNING
                scan.violation_count = 0
                scan.processing_time_ms = int((time.monotonic() - started_at) * 1000)
                self._commit_stage(
                    scan,
                    ScanStatus.FAILED_QUALITY,
                    "FAILED_QUALITY",
                    extracted_updates={
                        "images": self._public_images_list(image_list),
                        "quality": quality_payload,
                        "ocr": ocr_payload,
                    },
                    error_message=err_msg,
                )
                return scan

            # 2. OCR Processing (strictly gated on acceptable/overridden images)
            self._commit_stage(
                scan,
                ScanStatus.OCR,
                "OCR_PROCESSING",
                extracted_updates={
                    "images": self._public_images_list(image_list),
                    "quality": quality_payload,
                },
            )
            ocr_payload = vision_service.run_ocr_for_quality(
                vision_input,
                quality_payload,
                allow_poor=allow_poor_quality,
            )
            valid_ocr_payload = VisionService.filter_valid_ocr_results(ocr_payload)

            combined_ocr = "\n\n".join(
                img_ocr.get("raw_text", "")
                for img_ocr in valid_ocr_payload.get("images", [])
                if img_ocr.get("raw_text")
            )
            scan.raw_ocr_text = combined_ocr

            if not valid_ocr_payload.get("images"):
                err_msg = ocr_payload.get("error") or "OCR processing failed on all eligible images."
                scan.compliance_result = {
                    "overall_status": "FAIL",
                    "results": [],
                    "ingredient_results": [],
                }
                scan.compliance_status = ComplianceStatus.ERROR
                scan.violation_count = 0
                scan.processing_time_ms = int((time.monotonic() - started_at) * 1000)
                self._commit_stage(
                    scan,
                    ScanStatus.FAILED_OCR,
                    "FAILED_OCR",
                    extracted_updates={"ocr": ocr_payload},
                    error_message=err_msg,
                )
                return scan

            # 3. Declaration Extraction (strictly from valid OCR results)
            self._commit_stage(
                scan,
                ScanStatus.EXTRACTION,
                "EXTRACTING",
                extracted_updates={"ocr": ocr_payload},
            )
            try:
                extraction_service = ExtractionService()
                extraction_res = extraction_service.extract_from_ocr(valid_ocr_payload)
                extracted_fields_map = self._build_extracted_fields_map(extraction_res)
            except Exception as exc:
                logger.exception("Extraction stage failed for scan %s: %s", scan.id, exc)
                scan.compliance_result = {
                    "overall_status": "FAIL",
                    "results": [],
                    "ingredient_results": [],
                }
                scan.compliance_status = ComplianceStatus.ERROR
                scan.violation_count = 0
                scan.processing_time_ms = int((time.monotonic() - started_at) * 1000)
                self._commit_stage(
                    scan,
                    ScanStatus.FAILED_EXTRACTION,
                    "FAILED_EXTRACTION",
                    error_message=f"Declaration extraction failed: {exc}",
                )
                return scan

            # Fill unknown product name only for unverified NEW products without modifying verified items
            product = scan.product
            if product and product.status == ProductStatusEnum.NEW and product.name == "Unknown Product":
                generic = extracted_fields_map.get("generic_name", {}).get("effective_value")
                if generic:
                    product.name = generic.strip()
                    self.db.flush()

            # 4. Compliance Rule Evaluation
            self._commit_stage(
                scan,
                ScanStatus.RULE_CHECK,
                "CHECKING_COMPLIANCE",
                extracted_updates={
                    "product_name": product.name if product else ext_data.get("product_name"),
                    "extracted_fields": extracted_fields_map,
                    "extraction_source": extraction_res.extraction_source,
                },
            )

            rule_fields = extraction_res.to_rule_engine_dict()
            ingredient_names = extraction_res.get_ingredient_names()
            overall_verdict, enriched_rules = self._evaluate_rules(
                scan=scan,
                rule_fields=rule_fields,
                extracted_fields_map=extracted_fields_map,
                category=category,
            )

            # Never emit a false PASS when extraction had no OCR text/source
            if (not combined_ocr.strip() or extraction_res.extraction_source == "none") and overall_verdict == "PASS":
                overall_verdict = "NEEDS_REVIEW"

            # 5. Ingredient Screening
            self._commit_stage(scan, ScanStatus.RULE_CHECK, "SCREENING_INGREDIENTS")
            screened_ingredients = self._screen_ingredients(scan=scan, ingredient_names=ingredient_names)

            # 6. Finalize COMPLETED Scan
            scan.compliance_result = {
                "overall_status": overall_verdict,
                "results": enriched_rules,
                "ingredient_results": screened_ingredients,
            }
            scan.compliance_status = _COMPLIANCE_TO_DB.get(overall_verdict, ComplianceStatus.WARNING)
            scan.violation_count = sum(1 for r in enriched_rules if r["status"] == "FAIL")
            scan.processing_time_ms = int((time.monotonic() - started_at) * 1000)
            self._commit_stage(
                scan,
                ScanStatus.COMPLETED,
                "COMPLETED",
                extracted_updates={
                    "category": category,
                    "product_name": product.name if product else ext_data.get("product_name"),
                    "images": self._public_images_list(image_list),
                    "quality": quality_payload,
                    "ocr": ocr_payload,
                    "extracted_fields": extracted_fields_map,
                    "extraction_source": extraction_res.extraction_source,
                    "novelty": {"status": "NEW" if is_created else "KNOWN", "confidence": None},
                    "dataset_status": "QUARANTINE",
                },
            )
            self.db.refresh(scan)
        except Exception as exc:
            logger.exception("Scan %s pipeline failed: %s", scan_id, exc)
            self.db.rollback()
            scan = self.get_scan(scan_id)
            if scan is None:
                raise
            safe_data = dict(scan.extracted_data or {})
            if not safe_data.get("images"):
                safe_data["images"] = self._public_images_list(image_list)
            safe_data.setdefault("category", category)
            safe_data.setdefault("novelty", {"status": "NEW" if is_created else "KNOWN", "confidence": None})
            safe_data.setdefault("dataset_status", "QUARANTINE")
            safe_data["current_stage"] = "FAILED"
            scan.extracted_data = safe_data
            scan.compliance_result = scan.compliance_result or {
                "overall_status": "FAIL",
                "results": [],
                "ingredient_results": [],
            }
            if scan.compliance_status in (None, ComplianceStatus.PENDING, ComplianceStatus.COMPLIANT):
                scan.compliance_status = ComplianceStatus.ERROR
            scan.processing_time_ms = int((time.monotonic() - started_at) * 1000)
            self.fail_scan(scan, str(exc))

        return scan

    def _build_extracted_fields_map(self, extraction_res: Any) -> dict[str, dict[str, Any]]:
        """Normalize ExtractionResult into UI/API field dictionaries."""
        fields_map: dict[str, dict[str, Any]] = {}
        for key, label in _FIELD_LABELS.items():
            if key == "ingredients":
                names = extraction_res.get_ingredient_names()
                ing_items = extraction_res.ingredients
                first_ev = ing_items[0].evidence.model_dump() if ing_items and ing_items[0].evidence else None
                first_src = ing_items[0].source_text if ing_items else None
                avg_conf = (
                    round(sum(i.confidence for i in ing_items) / len(ing_items), 3)
                    if ing_items
                    else None
                )
                joined = ", ".join(names) if names else None
                fields_map[key] = {
                    "field_name": key,
                    "label": label,
                    "ai_value": joined,
                    "corrected_value": None,
                    "effective_value": joined,
                    "confidence": avg_conf,
                    "source_text": first_src,
                    "evidence": first_ev,
                    "status": "EXTRACTED" if joined else "MISSING",
                }
                continue

            ext_field = extraction_res.fields.get(key)
            if not ext_field or (ext_field.value is None and ext_field.normalized_value is None):
                fields_map[key] = {
                    "field_name": key,
                    "label": label,
                    "ai_value": None,
                    "corrected_value": None,
                    "effective_value": None,
                    "confidence": None,
                    "source_text": None,
                    "evidence": None,
                    "status": "MISSING",
                }
            else:
                effective = ext_field.normalized_value or ext_field.value
                status_str = (
                    "LOW_CONFIDENCE"
                    if ext_field.validation_status == "NEEDS_REVIEW" or ext_field.confidence < 0.7
                    else "EXTRACTED"
                )
                fields_map[key] = {
                    "field_name": key,
                    "label": label,
                    "ai_value": effective,
                    "corrected_value": None,
                    "effective_value": effective,
                    "confidence": ext_field.confidence,
                    "source_text": ext_field.source_text,
                    "evidence": ext_field.evidence.model_dump() if ext_field.evidence else None,
                    "status": status_str,
                }

        # Populate combined consumer_care if phone/email were extracted separately
        if fields_map["consumer_care"]["effective_value"] is None:
            parts: list[str] = []
            best_src = None
            best_ev = None
            confs: list[float] = []
            for sub_key in ("consumer_care_phone", "consumer_care_email", "consumer_care_address"):
                sub = extraction_res.fields.get(sub_key)
                if sub and (sub.normalized_value or sub.value):
                    parts.append(sub.normalized_value or sub.value)
                    best_src = best_src or sub.source_text
                    best_ev = best_ev or (sub.evidence.model_dump() if sub.evidence else None)
                    confs.append(sub.confidence)
            if parts:
                joined_cc = "; ".join(parts)
                fields_map["consumer_care"] = {
                    "field_name": "consumer_care",
                    "label": _FIELD_LABELS["consumer_care"],
                    "ai_value": joined_cc,
                    "corrected_value": None,
                    "effective_value": joined_cc,
                    "confidence": round(min(confs), 3) if confs else None,
                    "source_text": best_src,
                    "evidence": best_ev,
                    "status": "EXTRACTED",
                }
        return fields_map

    def _evaluate_rules(
        self,
        scan: Scan,
        rule_fields: dict[str, Any],
        extracted_fields_map: dict[str, dict[str, Any]],
        category: str,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Run deterministic rule engine checks and persist Violation rows."""
        raw_results = run_compliance_check(rule_fields, category=category)
        overall_verdict = derive_overall_compliance(raw_results) if raw_results else "NEEDS_REVIEW"

        self.db.query(Violation).filter(Violation.scan_id == scan.id).delete()

        enriched_rules: list[dict[str, Any]] = []
        for res in raw_results:
            field_name = res.get("field", "")
            field_entry = extracted_fields_map.get(field_name, {})
            ev = field_entry.get("evidence")
            ev_box = None
            if ev and ev.get("image_id") and ev.get("bounding_box"):
                bbox = [int(round(float(v))) for v in ev["bounding_box"][:4]]
                if len(bbox) == 4:
                    ev_box = {"image_id": ev["image_id"], "bounding_box": bbox}

            enriched = {
                "rule_id": res["rule_id"],
                "rule_number": res["rule_number"],
                "rule_description": res.get("rule_description"),
                "field": field_name,
                "extracted_value": field_entry.get("effective_value"),
                "status": res["status"],
                "message": res["message"],
                "confidence": field_entry.get("confidence") if field_entry.get("confidence") is not None else res.get("confidence"),
                "source_text": field_entry.get("source_text") or res.get("source_text"),
                "evidence": ev_box,
                "rule_version": res.get("rule_version", "1.0"),
                "effective_date": res.get("effective_from"),
                "regulatory_source": res.get("source"),
            }
            enriched_rules.append(enriched)

            if res["status"] == "FAIL":
                self.db.add(
                    Violation(
                        id=str(uuid.uuid4()),
                        scan_id=scan.id,
                        rule_id=res["rule_id"],
                        rule_name=res.get("rule_description") or res["rule_id"],
                        severity=ViolationSeverity.HIGH,
                        description=res["message"],
                        field_name=field_name,
                        field_value=field_entry.get("effective_value"),
                    )
                )

        return overall_verdict, enriched_rules

    def _screen_ingredients(
        self,
        scan: Scan,
        ingredient_names: list[str],
    ) -> list[dict[str, Any]]:
        """Run additive regulatory screening and persist Ingredient rows."""
        self.db.query(Ingredient).filter(Ingredient.scan_id == scan.id).delete()

        screened_raw = run_ingredient_screening(ingredient_names)
        screened_by_raw = {item["raw_name"].lower(): item for item in screened_raw}
        ingredient_results: list[dict[str, Any]] = []

        for idx, ing_name in enumerate(ingredient_names):
            self.db.add(
                Ingredient(
                    id=str(uuid.uuid4()),
                    scan_id=scan.id,
                    name=ing_name,
                    position=idx + 1,
                )
            )
            match = screened_by_raw.get(ing_name.lower())
            if match:
                reg = match.get("regional_status", {})
                india = reg.get("india", {})
                eu = reg.get("eu", {})
                usa = reg.get("usa", {})
                ingredient_results.append(
                    {
                        "name": match.get("standardized_name") or ing_name,
                        "ins_number": match.get("ins_number"),
                        "group": match.get("group", "C"),
                        "india_status": india.get("status", "REQUIRES_VERIFICATION"),
                        "eu_status": eu.get("status", "REQUIRES_VERIFICATION"),
                        "us_status": usa.get("status", "REQUIRES_VERIFICATION"),
                        "source": india.get("source") or eu.get("source") or "Configured additive database",
                        "last_verified": india.get("verified_at") or datetime.now(timezone.utc).date().isoformat(),
                    }
                )
            else:
                ingredient_results.append(
                    {
                        "name": ing_name,
                        "ins_number": None,
                        "group": "C",
                        "india_status": "NO_RESTRICTION_LISTED",
                        "eu_status": "NO_RESTRICTION_LISTED",
                        "us_status": "NO_RESTRICTION_LISTED",
                        "source": "Configured additive database (no restricted additive match)",
                        "last_verified": datetime.now(timezone.utc).date().isoformat(),
                    }
                )

        return ingredient_results

    def _evaluate_compliance_and_ingredients(
        self,
        scan: Scan,
        rule_fields: dict[str, Any],
        extracted_fields_map: dict[str, dict[str, Any]],
        ingredient_names: list[str],
        category: str,
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
        """Run deterministic rule engine and ingredient screening and persist Violation/Ingredient rows."""
        overall_verdict, enriched_rules = self._evaluate_rules(
            scan=scan,
            rule_fields=rule_fields,
            extracted_fields_map=extracted_fields_map,
            category=category,
        )
        ingredient_results = self._screen_ingredients(scan=scan, ingredient_names=ingredient_names)
        return overall_verdict, enriched_rules, ingredient_results

    def apply_manual_corrections(
        self,
        scan: Scan,
        corrections: dict[str, str],
        user_id: str,
    ) -> dict[str, dict[str, Any]]:
        """Persist human corrections separately from ai_value and re-evaluate compliance."""
        data = dict(scan.extracted_data or {})
        fields_map = dict(data.get("extracted_fields") or {})
        category = data.get("category", "food")

        for field_name, new_val in corrections.items():
            cleaned = new_val.strip() if isinstance(new_val, str) else new_val
            entry = dict(
                fields_map.get(field_name)
                or {
                    "field_name": field_name,
                    "label": _FIELD_LABELS.get(field_name, field_name),
                    "ai_value": None,
                    "corrected_value": None,
                    "effective_value": None,
                    "confidence": None,
                    "source_text": None,
                    "evidence": None,
                    "status": "MISSING",
                }
            )
            ai_val = entry.get("ai_value")
            if cleaned and cleaned != ai_val:
                entry["corrected_value"] = cleaned
                entry["effective_value"] = cleaned
                entry["status"] = "CORRECTED"
            elif cleaned:
                entry["effective_value"] = cleaned
                if entry.get("status") == "MISSING":
                    entry["status"] = "CORRECTED"
            fields_map[field_name] = entry

        rule_fields: dict[str, Any] = {}
        for key, entry in fields_map.items():
            val = entry.get("effective_value")
            rule_fields[key] = val
            rule_fields[f"{key}_confidence"] = entry.get("confidence") if entry.get("confidence") is not None else (1.0 if val else None)

        if fields_map.get("manufacturer_name", {}).get("effective_value"):
            m_name = fields_map["manufacturer_name"]["effective_value"]
            m_addr = fields_map.get("manufacturer_address", {}).get("effective_value")
            rule_fields["manufacturer"] = f"{m_name}, {m_addr}" if m_addr else m_name

        ing_raw = fields_map.get("ingredients", {}).get("effective_value") or ""
        ing_names = [p.strip() for p in ing_raw.split(",") if p.strip()]

        overall_verdict, enriched_rules, screened_ingredients = self._evaluate_compliance_and_ingredients(
            scan=scan,
            rule_fields=rule_fields,
            extracted_fields_map=fields_map,
            ingredient_names=ing_names,
            category=category,
        )

        data["extracted_fields"] = fields_map
        scan.extracted_data = data
        scan.compliance_result = {
            "overall_status": overall_verdict,
            "results": enriched_rules,
            "ingredient_results": screened_ingredients,
        }
        scan.compliance_status = _COMPLIANCE_TO_DB.get(overall_verdict, ComplianceStatus.WARNING)
        scan.violation_count = sum(1 for r in enriched_rules if r["status"] == "FAIL")
        scan.updated_at = datetime.now(timezone.utc)
        self.db.commit()

        self.audit.log(
            action="scan.extraction_corrected",
            user_id=user_id,
            resource_type="scan",
            resource_id=scan.id,
            details={"corrected_fields": list(corrections.keys())},
        )
        self.db.commit()
        return fields_map

    @staticmethod
    def _resolve_dataset_status(scan: Scan, ext_data: dict[str, Any]) -> str:
        sample = scan.dataset_sample
        if sample:
            if (
                sample.approval_status == ApprovalStatus.APPROVED
                and sample.quarantine_status == QuarantineStatus.RELEASED
            ):
                return "VERIFIED"
            if sample.quarantine_status in (QuarantineStatus.QUARANTINED, QuarantineStatus.ACTIVE):
                return "QUARANTINE"
        return ext_data.get("dataset_status", "QUARANTINE")

    def to_scan_detail_payload(self, scan: Scan) -> dict[str, Any]:
        """Build the API_CONTRACT / ScanDetail response payload."""
        ext_data = scan.extracted_data or {}
        comp_data = scan.compliance_result or {}
        product = scan.product
        dataset_status = self._resolve_dataset_status(scan, ext_data)

        overall_status = comp_data.get("overall_status") or db_compliance_to_api(scan.compliance_status)
        if scan.status in (ScanStatus.FAILED, ScanStatus.FAILED_OCR, ScanStatus.FAILED_EXTRACTION) and overall_status == "PASS":
            overall_status = "FAIL"
        elif scan.status == ScanStatus.FAILED_QUALITY and overall_status == "PASS":
            overall_status = "NEEDS_REVIEW"

        images = [
            {
                "image_id": img["image_id"],
                "url": img.get("url") or f"/api/v1/scans/{scan.id}/images/{img['image_id']}",
                "panel_type": img.get("panel_type", "front"),
                "file_name": img.get("file_name"),
                "width": img.get("width"),
                "height": img.get("height"),
            }
            for img in ext_data.get("images", [])
        ]

        return {
            "scan_id": scan.id,
            "product_id": scan.product_id or "",
            "product_name": (product.name if product else None) or ext_data.get("product_name"),
            "category": (product.category if product else None) or ext_data.get("category", "food"),
            "status": scan.status.value if isinstance(scan.status, ScanStatus) else str(scan.status),
            "current_stage": resolve_scan_stage(scan),
            "error_message": scan.error_message,
            "processing_time_ms": scan.processing_time_ms,
            "created_at": scan.created_at.isoformat() if scan.created_at else None,
            "images": images,
            "quality": ext_data.get("quality"),
            "extracted_fields": ext_data.get("extracted_fields", {}),
            "compliance_results": comp_data.get("results", []),
            "overall_status": overall_status,
            "ingredient_results": comp_data.get("ingredient_results", []),
            "novelty": ext_data.get("novelty", {"status": "NEW", "confidence": None}),
            "dataset_status": dataset_status,
        }

    def to_scan_list_item(self, scan: Scan) -> dict[str, Any]:
        ext_data = scan.extracted_data or {}
        comp_data = scan.compliance_result or {}
        product = scan.product
        return {
            "scan_id": scan.id,
            "product_id": scan.product_id or "",
            "product_name": (product.name if product else None) or ext_data.get("product_name") or "Unknown Product",
            "category": (product.category if product else None) or ext_data.get("category", "food"),
            "status": scan.status.value if isinstance(scan.status, ScanStatus) else str(scan.status),
            "current_stage": resolve_scan_stage(scan),
            "overall_status": comp_data.get("overall_status") or db_compliance_to_api(scan.compliance_status),
            "dataset_status": self._resolve_dataset_status(scan, ext_data),
            "created_at": scan.created_at.isoformat() if scan.created_at else "",
        }

    def get_scan(self, scan_id: str, user_id: Optional[str] = None) -> Optional[Scan]:
        return self.db.query(Scan).filter(Scan.id == scan_id).first()

    def list_scans(
        self,
        user_id: Optional[str],
        page: int = 1,
        limit: int = 20,
        status_filter: Optional[str] = None,
        category_filter: Optional[str] = None,
        product_id: Optional[str] = None,
        is_admin: bool = False,
    ):
        query = self.db.query(Scan)
        if not is_admin and user_id:
            query = query.filter(Scan.user_id == user_id)
        if status_filter:
            try:
                query = query.filter(Scan.status == ScanStatus(status_filter))
            except ValueError:
                mapped = _COMPLIANCE_TO_DB.get(status_filter)
                if mapped:
                    query = query.filter(Scan.compliance_status == mapped)
        if product_id:
            query = query.filter(Scan.product_id == product_id)
        items_all = query.order_by(Scan.created_at.desc()).all()
        if category_filter:
            items_all = [
                s
                for s in items_all
                if ((s.product.category if s.product else None) or (s.extracted_data or {}).get("category")) == category_filter
            ]
        total = len(items_all)
        start = (page - 1) * limit
        return items_all[start : start + limit], total

    def advance_to_processing(self, scan: Scan):
        self._update_status(scan, ScanStatus.PROCESSING)
        self.db.commit()

    def record_quality_check(self, scan: Scan, passed: bool, error: Optional[str] = None):
        if passed:
            self._update_status(scan, ScanStatus.QUALITY_CHECK)
        else:
            self._update_status(scan, ScanStatus.FAILED_QUALITY, error or "Quality check failed")
        self.db.commit()

    def record_ocr_result(self, scan: Scan, ocr_text: Optional[str], error: Optional[str] = None):
        if error:
            self._update_status(scan, ScanStatus.FAILED_OCR, error)
        else:
            scan.raw_ocr_text = ocr_text
            self._update_status(scan, ScanStatus.OCR)
        self.db.commit()

    def record_extraction_result(self, scan: Scan, extracted_data: Optional[dict], error: Optional[str] = None):
        if error:
            self._update_status(scan, ScanStatus.FAILED_EXTRACTION, error)
        else:
            scan.extracted_data = extracted_data
            self._update_status(scan, ScanStatus.EXTRACTION)
        self.db.commit()

    def record_rule_check(
        self,
        scan: Scan,
        compliance_result: Optional[dict],
        compliance_status: ComplianceStatus,
        violation_count: int = 0,
        error: Optional[str] = None,
    ):
        scan.compliance_result = compliance_result
        scan.compliance_status = compliance_status
        scan.violation_count = violation_count
        if error:
            self._update_status(scan, ScanStatus.FAILED, error)
        else:
            self._update_status(scan, ScanStatus.RULE_CHECK)
        self.db.commit()

    def complete_scan(self, scan: Scan, processing_time_ms: Optional[int] = None):
        scan.processing_time_ms = processing_time_ms
        self._update_status(scan, ScanStatus.COMPLETED)
        self.db.commit()

    def fail_scan(self, scan: Scan, error: str):
        """Record a scan failure without deleting the scan or product."""
        self._update_status(scan, ScanStatus.FAILED, error)
        self.db.commit()


def run_scan_pipeline_task(
    scan_id: str,
    saved_images: Sequence[dict[str, Any]],
    allow_poor_quality: bool = False,
    product_created: Optional[bool] = None,
    db_bind: Any = None,
) -> None:
    """Execute scan pipeline in a dedicated database session (for FastAPI BackgroundTasks)."""
    from backend.app.database.session import SessionLocal

    if db_bind is not None:
        session_factory = sessionmaker(autocommit=False, autoflush=False, bind=db_bind)
    else:
        session_factory = SessionLocal

    db = session_factory()
    try:
        ScanService(db).execute_scan_pipeline(
            scan_id=scan_id,
            saved_images=saved_images,
            allow_poor_quality=allow_poor_quality,
            product_created=product_created,
        )
    finally:
        db.close()
