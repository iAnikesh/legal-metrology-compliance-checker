"""
Scan lifecycle orchestration service.

Lifecycle:
  RECEIVED → PROCESSING → QUALITY_CHECK → OCR → EXTRACTION → RULE_CHECK → COMPLETED

Failure states are recorded without deleting the product or scan.
External service calls (Vision, OCR, Extraction, Rules) are delegated
to their respective HTTP clients — this service only orchestrates.
"""
import uuid
import os
import hashlib
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

from fastapi import UploadFile, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.models.scan import Scan, ScanStatus, ComplianceStatus
from backend.app.models.review import DatasetSample, ReviewRequest, ApprovalStatus, QuarantineStatus, ReviewPriority
from backend.app.services.repository_service import ProductRepository, compute_image_hash
from backend.app.services.audit_service import AuditService


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------

def _validate_extension(filename: str) -> str:
    """Raise HTTPException if extension is not allowed, return extension."""
    ext = Path(filename).suffix.lstrip(".").lower()
    if ext not in settings.allowed_extensions_list:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"File type '.{ext}' is not allowed. Allowed: {settings.allowed_extensions_list}",
        )
    return ext


def _safe_filename(original: str, scan_id: str) -> str:
    """Generate a unique, path-traversal-safe filename."""
    ext = Path(original).suffix.lstrip(".").lower()
    return f"{scan_id}.{ext}"


def _get_upload_subdir(label: str) -> Path:
    """Return and create the upload subdirectory."""
    path = Path(settings.UPLOAD_DIR) / label
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_upload_file(
    file: UploadFile,
    scan_id: str,
) -> tuple[str, str, int, str]:
    """
    Validate, read, and save the uploaded image.

    Returns (original_path, safe_filename, file_size, image_hash)
    """
    _validate_extension(file.filename or "unknown.jpg")

    content = await file.read()
    file_size = len(content)

    if file_size > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB",
        )

    image_hash = compute_image_hash(content)
    safe_name = _safe_filename(file.filename or "image.jpg", scan_id)
    dest_dir = _get_upload_subdir("originals")
    dest_path = dest_dir / safe_name

    with open(dest_path, "wb") as f:
        f.write(content)

    # Store relative path only — never expose absolute paths in API
    relative_path = str(Path("originals") / safe_name)
    return relative_path, safe_name, file_size, image_hash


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
        scan_id = str(uuid.uuid4())

        # --- Save file ---
        try:
            original_path, safe_name, file_size, image_hash = await save_upload_file(file, scan_id)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"File storage error: {exc}",
            )

        # --- Find or create product ---
        product, created = self.product_repo.find_or_create(
            name=product_name,
            brand=brand,
            barcode=barcode,
            image_hash=image_hash,
            created_by=user_id,
        )

        # --- Create scan record ---
        scan = Scan(
            id=scan_id,
            product_id=product.id,
            user_id=user_id,
            status=ScanStatus.RECEIVED,
            original_image_path=original_path,
            file_name=safe_name,
            file_size=file_size,
            image_hash=image_hash,
            compliance_status=ComplianceStatus.PENDING,
            violation_count=0,
        )
        self.db.add(scan)
        self.db.flush()

        # --- Auto-create dataset sample ---
        sample = DatasetSample(
            id=str(uuid.uuid4()),
            scan_id=scan.id,
            product_id=product.id,
            quarantine_status=QuarantineStatus.ACTIVE,
            approval_status=ApprovalStatus.PENDING,
            provenance={
                "source": "scan_upload",
                "user_id": user_id,
                "product_created": created,
            },
        )
        self.db.add(sample)

        # --- Auto-create review request ---
        review = ReviewRequest(
            id=str(uuid.uuid4()),
            scan_id=scan.id,
            requested_by=user_id,
            priority=ReviewPriority.MEDIUM,
        )
        self.db.add(review)

        self.db.commit()
        self.db.refresh(scan)

        # Audit
        self.audit.log(
            action="scan.created",
            user_id=user_id,
            resource_type="scan",
            resource_id=scan.id,
            details={"product_id": product.id, "product_created": created},
            ip_address=ip_address,
        )
        self.db.commit()
        return scan

    def get_scan(self, scan_id: str, user_id: Optional[str] = None) -> Optional[Scan]:
        query = self.db.query(Scan).filter(Scan.id == scan_id)
        return query.first()

    def list_scans(
        self,
        user_id: Optional[str],
        page: int = 1,
        limit: int = 20,
        status_filter: Optional[ScanStatus] = None,
        product_id: Optional[str] = None,
        is_admin: bool = False,
    ):
        query = self.db.query(Scan)
        if not is_admin and user_id:
            query = query.filter(Scan.user_id == user_id)
        if status_filter:
            query = query.filter(Scan.status == status_filter)
        if product_id:
            query = query.filter(Scan.product_id == product_id)
        total = query.count()
        items = (
            query.order_by(Scan.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return items, total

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
