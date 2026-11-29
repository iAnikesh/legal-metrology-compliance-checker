"""
Scan lifecycle orchestration service.

Lifecycle:
  RECEIVED -> PROCESSING -> QUALITY_CHECK -> OCR -> EXTRACTION -> RULE_CHECK -> COMPLETED

Failure states are recorded without deleting the product or scan.
Orchestrates VisionService, ExtractionService, Rule Engine, and Ingredient Screening.
"""
import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.extraction.service import ExtractionService
from backend.app.ingredients.service import run_ingredient_screening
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
from backend.app.vision import get_vision_service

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


def _safe_filename(original: str, file_id: str) -> str:
    """Generate a unique, path-traversal-safe filename."""
    ext = Path(original).suffix.lstrip(".").lower()
    return f"{file_id}.{ext}"


def _get_upload_subdir(label: str) -> Path:
    """Return and create the upload subdirectory."""
    path = Path(settings.UPLOAD_DIR) / label
    path.mkdir(parents=True, exist_ok=True)
    return path


async def save_upload_file(
    file: UploadFile,
    file_id: str,
) -> tuple[str, str, int, str]:
    """Validate, read, and save an uploaded image.

    Returns (relative_path, safe_filename, file_size, image_hash).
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
    safe_name = _safe_filename(file.filename or "image.jpg", file_id)
    dest_dir = _get_upload_subdir("originals")
    dest_path = dest_dir / safe_name

    with open(dest_path, "wb") as f:
        f.write(content)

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
        return await self.process_scan_upload(
            files=[file],
            user_id=user_id,
            category="food",
            product_name=product_name,
            barcode=barcode,
            brand=brand,
            ip_address=ip_address,
        )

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
    ) -> Scan:
        """Store uploaded images, create repository records, and run Vision -> Extraction -> Rules -> Ingredients."""
        if not files:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="At least one product image must be provided",
            )

        started_at = time.monotonic()
        scan_id = str(uuid.uuid4())
        saved_images: list[dict[str, Any]] = []

        for idx, upload in enumerate(files):
            image_id = str(uuid.uuid4())
            panel = (
                panel_types[idx]
                if panel_types and idx < len(panel_types)
                else ("front" if idx == 0 else "back")
            )
            try:
                rel_path, safe_name, file_size, image_hash = await save_upload_file(upload, image_id)
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"File storage error: {exc}",
                )

            abs_path = str((Path(settings.UPLOAD_DIR) / rel_path).resolve())
            saved_images.append(
                {
                    "image_id": image_id,
                    "file_name": upload.filename or safe_name,
                    "safe_name": safe_name,
                    "panel_type": panel,
                    "relative_path": rel_path,
                    "image_path": abs_path,
                    "file_size": file_size,
                    "image_hash": image_hash,
                }
            )

        primary = saved_images[0]
        product, created = self.product_repo.find_or_create(
            name=product_name,
            brand=brand,
            barcode=barcode,
            image_hash=primary["image_hash"],
            created_by=user_id,
        )
        if not product.category:
            product.category = category
            self.db.flush()

        scan = Scan(
            id=scan_id,
            product_id=product.id,
            user_id=user_id,
            status=ScanStatus.RECEIVED,
            original_image_path=primary["relative_path"],
            file_name=primary["safe_name"],
            file_size=primary["file_size"],
            image_hash=primary["image_hash"],
            compliance_status=ComplianceStatus.PENDING,
            violation_count=0,
        )
        self.db.add(scan)
        self.db.flush()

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
            details={"product_id": product.id, "product_created": created, "image_count": len(saved_images)},
            ip_address=ip_address,
        )
        self.db.commit()

        # Execute Vision -> Extraction -> Rules -> Ingredients pipeline without deleting scan on error
        try:
            self.advance_to_processing(scan)

            vision_service = get_vision_service()
            vision_input = [
                {"image_id": img["image_id"], "image_path": img["image_path"]}
                for img in saved_images
            ]
            vision_output = vision_service.process_images(vision_input)
            quality_payload = vision_output["quality"]
            ocr_payload = vision_output["ocr"]

            quality_by_id = {q["image_id"]: q for q in quality_payload.get("images", [])}
            for img in saved_images:
                q_item = quality_by_id.get(img["image_id"], {})
                img["width"] = q_item.get("width")
                img["height"] = q_item.get("height")
                img["url"] = f"/api/v1/scans/{scan.id}/images/{img['image_id']}"

            combined_ocr = "\n\n".join(
                img_ocr.get("raw_text", "")
                for img_ocr in ocr_payload.get("images", [])
                if img_ocr.get("raw_text")
            )
            scan.raw_ocr_text = combined_ocr
            scan.extracted_data = {
                "category": category,
                "product_name": product.name,
                "images": [
                    {
                        "image_id": img["image_id"],
                        "url": img["url"],
                        "panel_type": img["panel_type"],
                        "file_name": img["file_name"],
                        "relative_path": img["relative_path"],
                        "width": img.get("width"),
                        "height": img.get("height"),
                    }
                    for img in saved_images
                ],
                "quality": quality_payload,
                "ocr": ocr_payload,
                "novelty": {"status": "NEW" if created else "KNOWN", "confidence": None},
                "dataset_status": "QUARANTINE",
            }
            self._update_status(scan, ScanStatus.OCR)

            # Extraction
            extraction_service = ExtractionService()
            extraction_res = extraction_service.extract_from_ocr(ocr_payload)
            extracted_fields_map = self._build_extracted_fields_map(extraction_res)

            # Update product name from generic_name if initially unnamed
            if not product_name and product.name == "Unknown Product":
                generic = extracted_fields_map.get("generic_name", {}).get("effective_value")
                if generic:
                    product.name = generic
                    self.db.flush()

            self._update_status(scan, ScanStatus.EXTRACTION)

            # Rules & Ingredients
            rule_fields = extraction_res.to_rule_engine_dict()
            ingredient_names = extraction_res.get_ingredient_names()
            overall_verdict, enriched_rules, screened_ingredients = self._evaluate_compliance_and_ingredients(
                scan=scan,
                rule_fields=rule_fields,
                extracted_fields_map=extracted_fields_map,
                ingredient_names=ingredient_names,
                category=category,
            )

            scan.extracted_data = {
                "category": category,
                "product_name": product.name,
                "images": [
                    {
                        "image_id": img["image_id"],
                        "url": img["url"],
                        "panel_type": img["panel_type"],
                        "file_name": img["file_name"],
                        "relative_path": img["relative_path"],
                        "width": img.get("width"),
                        "height": img.get("height"),
                    }
                    for img in saved_images
                ],
                "quality": quality_payload,
                "ocr": ocr_payload,
                "extracted_fields": extracted_fields_map,
                "extraction_source": extraction_res.extraction_source,
                "novelty": {
                    "status": "NEW" if created else "KNOWN",
                    "confidence": None,
                },
                "dataset_status": "QUARANTINE",
            }
            scan.compliance_result = {
                "overall_status": overall_verdict,
                "results": enriched_rules,
                "ingredient_results": screened_ingredients,
            }
            scan.compliance_status = _COMPLIANCE_TO_DB.get(overall_verdict, ComplianceStatus.WARNING)
            scan.violation_count = sum(1 for r in enriched_rules if r["status"] == "FAIL")
            scan.processing_time_ms = int((time.monotonic() - started_at) * 1000)
            self._update_status(scan, ScanStatus.COMPLETED)
            self.db.commit()
            self.db.refresh(scan)
        except Exception as exc:
            logger.exception("Scan %s pipeline failed: %s", scan.id, exc)
            scan.extracted_data = scan.extracted_data or {
                "category": category,
                "product_name": product.name,
                "images": [
                    {
                        "image_id": img["image_id"],
                        "url": f"/api/v1/scans/{scan.id}/images/{img['image_id']}",
                        "panel_type": img["panel_type"],
                        "file_name": img["file_name"],
                        "relative_path": img["relative_path"],
                    }
                    for img in saved_images
                ],
                "novelty": {"status": "NEW" if created else "KNOWN", "confidence": None},
                "dataset_status": "QUARANTINE",
            }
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

    def _evaluate_compliance_and_ingredients(
        self,
        scan: Scan,
        rule_fields: dict[str, Any],
        extracted_fields_map: dict[str, dict[str, Any]],
        ingredient_names: list[str],
        category: str,
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
        """Run deterministic rule engine and ingredient screening and persist Violation/Ingredient rows."""
        raw_results = run_compliance_check(rule_fields, category=category)
        overall_verdict = derive_overall_compliance(raw_results) if raw_results else "NEEDS_REVIEW"

        # Refresh Violation rows for this scan
        self.db.query(Violation).filter(Violation.scan_id == scan.id).delete()
        self.db.query(Ingredient).filter(Ingredient.scan_id == scan.id).delete()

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

    def to_scan_detail_payload(self, scan: Scan) -> dict[str, Any]:
        """Build the API_CONTRACT / ScanDetail response payload."""
        ext_data = scan.extracted_data or {}
        comp_data = scan.compliance_result or {}
        product = scan.product
        sample = scan.dataset_sample
        dataset_status = "QUARANTINE"
        if sample:
            if sample.approval_status == ApprovalStatus.APPROVED:
                dataset_status = "VERIFIED"
            elif sample.quarantine_status == QuarantineStatus.QUARANTINED:
                dataset_status = "QUARANTINE"
            else:
                dataset_status = ext_data.get("dataset_status", "QUARANTINE")

        overall_status = comp_data.get("overall_status") or db_compliance_to_api(scan.compliance_status)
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
            "error_message": scan.error_message,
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
            "overall_status": comp_data.get("overall_status") or db_compliance_to_api(scan.compliance_status),
            "dataset_status": ext_data.get("dataset_status", "QUARANTINE"),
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
