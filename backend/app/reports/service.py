"""Report orchestration service converting stored scan data into PDF and DOCX reports."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from .annotations import (
    create_annotated_image_bytes,
    get_image_dimensions,
    load_image_bytes,
)
from .docx_generator import generate_docx_report
from .pdf_generator import generate_pdf_report
from .templates.report_schema import (
    DEFAULT_APPLICATION_NAME,
    OFFICIAL_DISCLAIMER,
    BoundingBoxEvidence,
    ComplianceSummary,
    DeclarationItem,
    EvidenceImageItem,
    IngredientScreeningItem,
    ProductInfo,
    ReportData,
    ReportHeader,
    RuleResultItem,
)
from .templates.styles import normalize_compliance_outcome

logger = logging.getLogger(__name__)

# Ordered declaration display metadata (required core fields + extended Legal Metrology fields)
STANDARD_DECLARATIONS: list[tuple[str, str]] = [
    ("manufacturer_name", "Manufacturer"),
    ("manufacturer_address", "Manufacturer Address"),
    ("generic_name", "Generic Name"),
    ("net_quantity", "Net Quantity"),
    ("manufacturing_date", "Manufacturing Date"),
    ("mrp", "MRP"),
    ("consumer_care", "Consumer Care Details"),
    ("packer_name", "Packer Name"),
    ("packer_address", "Packer Address"),
    ("importer_name", "Importer Name"),
    ("importer_address", "Importer Address"),
    ("packing_date", "Packing Date"),
    ("best_before_date", "Best-Before Date"),
    ("country_of_origin", "Country of Origin"),
    ("consumer_care_phone", "Consumer Care Phone"),
    ("consumer_care_email", "Consumer Care Email"),
    ("consumer_care_address", "Consumer Care Address"),
]
_STANDARD_DECL_KEYS = {k for k, _ in STANDARD_DECLARATIONS}


def _safe_run_ingredient_screening(names: list[str]) -> list[dict[str, Any]]:
    """Call the shared ingredients service cleanly without hard-coding package prefix."""
    if not names:
        return []
    try:
        from ..ingredients.service import run_ingredient_screening
        return run_ingredient_screening(names)
    except Exception as exc:
        logger.debug("Ingredient screening lookup unavailable or failed: %s", exc)
        return []


def _format_utc_datetime(value: Any) -> str:
    if value is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return str(value)


def _extract_attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _to_float_box(raw_box: Any) -> Optional[list[float]]:
    if not raw_box or not isinstance(raw_box, (list, tuple)):
        return None
    try:
        if len(raw_box) >= 3 and isinstance(raw_box[0], (list, tuple)):
            xs = [float(pt[0]) for pt in raw_box if len(pt) >= 2]
            ys = [float(pt[1]) for pt in raw_box if len(pt) >= 2]
            if xs and ys:
                return [min(xs), min(ys), max(xs), max(ys)]
            return None
        flat = [float(v) for v in raw_box]
        if len(flat) == 4:
            return flat
        if len(flat) >= 8 and len(flat) % 2 == 0:
            xs = flat[0::2]
            ys = flat[1::2]
            return [min(xs), min(ys), max(xs), max(ys)]
    except (TypeError, ValueError, IndexError):
        return None
    return None


def _parse_declarations(extracted_data: Any) -> tuple[list[DeclarationItem], list[str]]:
    """Normalize extracted_data JSON (nested ExtractionResult, flat dict, or manual corrections)."""
    if not isinstance(extracted_data, dict) or not extracted_data:
        return [
            DeclarationItem(field_key=k, label=label, status="MISSING")
            for k, label in STANDARD_DECLARATIONS[:7]
        ], []

    manual_corrections = extracted_data.get("manual_corrections")
    if not isinstance(manual_corrections, dict):
        manual_corrections = {}

    raw_fields: dict[str, Any] = {}
    if isinstance(extracted_data.get("extracted_fields"), dict):
        raw_fields = dict(extracted_data["extracted_fields"])
    elif isinstance(extracted_data.get("fields"), dict):
        raw_fields = dict(extracted_data["fields"])
    else:
        for k, v in extracted_data.items():
            if k in {
                "ingredients",
                "raw_ocr_text",
                "extraction_source",
                "manual_corrections",
                "ingredient_results",
                "images",
                "quality",
                "ocr",
                "novelty",
                "dataset_status",
                "category",
                "product_name",
                "extracted_fields",
                "fields",
            }:
                continue
            raw_fields[k] = v

    # Extract ingredient names if stored inside extracted_data["ingredients"] or extracted_fields["ingredients"]
    raw_ingredients: list[str] = []
    ing_blob = extracted_data.get("ingredients")
    if isinstance(ing_blob, list):
        for item in ing_blob:
            if isinstance(item, str) and item.strip():
                raw_ingredients.append(item.strip())
            elif isinstance(item, dict):
                val = item.get("normalized_value") or item.get("value") or item.get("name")
                if val and str(val).strip():
                    raw_ingredients.append(str(val).strip())
    elif isinstance(ing_blob, str) and ing_blob.strip():
        raw_ingredients = [part.strip() for part in ing_blob.split(",") if part.strip()]

    if not raw_ingredients and isinstance(raw_fields.get("ingredients"), dict):
        ing_entry = raw_fields["ingredients"]
        ing_val = (
            ing_entry.get("corrected_value")
            or ing_entry.get("effective_value")
            or ing_entry.get("normalized_value")
            or ing_entry.get("value")
            or ing_entry.get("ai_value")
        )
        if isinstance(ing_val, list):
            raw_ingredients = [str(p).strip() for p in ing_val if str(p).strip()]
        elif isinstance(ing_val, str) and ing_val.strip():
            raw_ingredients = [part.strip() for part in ing_val.split(",") if part.strip()]

    # Synthesize combined consumer_care if missing but phone/email/address exist
    if not raw_fields.get("consumer_care"):
        cc_parts: list[str] = []
        for sub_key in ("consumer_care_phone", "consumer_care_email", "consumer_care_address"):
            sub_entry = raw_fields.get(sub_key)
            if isinstance(sub_entry, dict):
                sub_val = sub_entry.get("corrected_value") or sub_entry.get("normalized_value") or sub_entry.get("value") or sub_entry.get("ai_value")
            else:
                sub_val = sub_entry
            if sub_val and str(sub_val).strip():
                cc_parts.append(str(sub_val).strip())
        if cc_parts:
            raw_fields["consumer_care"] = "; ".join(cc_parts)

    items: list[DeclarationItem] = []

    def _build_item(field_key: str, label: str, entry: Any) -> DeclarationItem:
        corrected = manual_corrections.get(field_key)
        if isinstance(entry, dict):
            val = entry.get("normalized_value") if entry.get("normalized_value") is not None else entry.get("value")
            if val is None:
                val = entry.get("ai_value")
            if val is None:
                val = entry.get("effective_value")
            corrected_val = entry.get("corrected_value") or corrected
            source_text = entry.get("source_text")
            conf = entry.get("confidence")
            ev = entry.get("evidence") if isinstance(entry.get("evidence"), dict) else {}
            ev_img_id = ev.get("image_id") if ev else None
            ev_box = _to_float_box(ev.get("bounding_box")) if ev else None
            status = str(entry.get("validation_status") or entry.get("status") or ("CORRECTED" if corrected_val else ("EXTRACTED" if val else "MISSING"))).upper()
        else:
            val = str(entry) if entry is not None and str(entry).strip() != "" else None
            corrected_val = str(corrected) if corrected is not None and str(corrected).strip() != "" else None
            source_text = val
            conf = None
            ev_img_id = None
            ev_box = None
            status = "CORRECTED" if corrected_val else ("EXTRACTED" if val else "MISSING")

        if corrected_val and status not in {"CORRECTED"}:
            status = "CORRECTED"
        if val is None and corrected_val is None:
            status = "MISSING"

        return DeclarationItem(
            field_key=field_key,
            label=label,
            value=str(val) if val is not None else None,
            corrected_value=str(corrected_val) if corrected_val is not None else None,
            source_text=str(source_text) if source_text is not None else None,
            confidence=float(conf) if isinstance(conf, (int, float)) else None,
            status=status,
            evidence_image_id=str(ev_img_id) if ev_img_id else None,
            bounding_box=ev_box,
        )

    # Always include core 7 fields; include additional standard fields when present
    for idx, (key, label) in enumerate(STANDARD_DECLARATIONS):
        entry = raw_fields.get(key)
        if idx < 7 or entry is not None or key in manual_corrections:
            items.append(_build_item(key, label, entry))

    # Add any custom extra fields present in raw_fields
    for key, entry in raw_fields.items():
        if key not in _STANDARD_DECL_KEYS and entry is not None:
            pretty_label = key.replace("_", " ").strip().title()
            items.append(_build_item(key, pretty_label, entry))

    return items, raw_ingredients


def _parse_rules(
    compliance_result: Any,
    violations: Sequence[Any] | None = None,
) -> tuple[list[RuleResultItem], Optional[str]]:
    """Extract rule evaluations and stored overall status without recalculating legal verdicts."""
    raw_list: list[dict[str, Any]] = []
    stored_overall: Optional[str] = None

    if isinstance(compliance_result, dict):
        if compliance_result.get("overall_status"):
            stored_overall = normalize_compliance_outcome(str(compliance_result["overall_status"]))
        if isinstance(compliance_result.get("results"), list):
            raw_list = [r for r in compliance_result["results"] if isinstance(r, dict)]
        elif isinstance(compliance_result.get("rules"), list):
            raw_list = [r for r in compliance_result["rules"] if isinstance(r, dict)]
    elif isinstance(compliance_result, list):
        raw_list = [r for r in compliance_result if isinstance(r, dict)]

    rule_items: list[RuleResultItem] = []
    for r in raw_list:
        source_val = r.get("source") or r.get("regulatory_source")
        source_url = r.get("source_url")
        if isinstance(source_val, dict):
            source_url = source_url or source_val.get("url")
            source_name = source_val.get("name") or "Legal Metrology (Packaged Commodities) Rules, 2011"
        else:
            source_name = str(source_val) if source_val else "Legal Metrology (Packaged Commodities) Rules, 2011"

        ev = r.get("evidence") if isinstance(r.get("evidence"), dict) else {}
        ev_img_id = ev.get("image_id") if ev else None
        ev_box = _to_float_box(ev.get("bounding_box")) if ev else None

        status_raw = r.get("status") or r.get("result") or "PENDING"
        rule_items.append(
            RuleResultItem(
                rule_id=str(r.get("rule_id") or r.get("id") or "N/A"),
                rule_number=str(r.get("rule_number") or "N/A"),
                description=str(r.get("rule_description") or r.get("description") or r.get("rule_name") or ""),
                version=str(r.get("rule_version") or r.get("version") or "1.0"),
                effective_date=str(r.get("effective_from") or r.get("effective_date") or "N/A"),
                source=source_name,
                source_url=str(source_url) if source_url else None,
                field=str(r.get("field") or r.get("field_name")) if (r.get("field") or r.get("field_name")) else None,
                result=normalize_compliance_outcome(str(status_raw)),
                explanation=str(r.get("message") or r.get("explanation") or r.get("description") or ""),
                source_text=str(r.get("source_text")) if r.get("source_text") is not None else None,
                confidence=float(r["confidence"]) if isinstance(r.get("confidence"), (int, float)) else None,
                evidence_image_id=str(ev_img_id) if ev_img_id else None,
                bounding_box=ev_box,
            )
        )

    # Fallback: if no compliance_result rules exist, map Violation ORM rows cleanly
    if not rule_items and violations:
        for v in violations:
            rule_id = _extract_attr(v, "rule_id") or "N/A"
            rule_name = _extract_attr(v, "rule_name") or str(rule_id)
            desc = _extract_attr(v, "description") or ""
            field_name = _extract_attr(v, "field_name")
            field_val = _extract_attr(v, "field_value")
            rule_items.append(
                RuleResultItem(
                    rule_id=str(rule_id),
                    rule_number=str(rule_name),
                    description=str(desc),
                    version="1.0",
                    effective_date="N/A",
                    source="Legal Metrology (Packaged Commodities) Rules, 2011",
                    field=str(field_name) if field_name else None,
                    result="FAIL",
                    explanation=str(desc) or "Violation recorded during inspection.",
                    source_text=str(field_val) if field_val is not None else None,
                )
            )

    return rule_items, stored_overall


def _normalize_ingredient_entry(entry: dict[str, Any]) -> IngredientScreeningItem:
    """Normalize both ingredients/screening.py nested dicts and API_CONTRACT.md flat dicts."""
    regional = entry.get("regional_status")
    if isinstance(regional, dict):
        india_info = regional.get("india") or {}
        eu_info = regional.get("eu") or {}
        us_info = regional.get("usa") or regional.get("us") or {}
        india_status = str(india_info.get("status") or "UNKNOWN")
        eu_status = str(eu_info.get("status") or "UNKNOWN")
        us_status = str(us_info.get("status") or "UNKNOWN")
        sources = []
        dates = []
        for info in (india_info, eu_info, us_info):
            src = info.get("source")
            if src and src not in sources:
                sources.append(str(src))
            ver = info.get("verified_at")
            if ver and ver not in dates:
                dates.append(str(ver))
        source_str = "; ".join(sources) if sources else str(entry.get("source") or "-")
        verified_str = max(dates) if dates else str(entry.get("last_verified") or entry.get("verification_date") or "-")
    else:
        india_status = str(entry.get("india_status") or "UNKNOWN")
        eu_status = str(entry.get("eu_status") or "UNKNOWN")
        us_status = str(entry.get("us_status") or "UNKNOWN")
        source_str = str(entry.get("source") or "-")
        verified_str = str(entry.get("last_verified") or entry.get("verification_date") or "-")

    name = str(entry.get("standardized_name") or entry.get("name") or entry.get("raw_name") or "Unknown")
    return IngredientScreeningItem(
        name=name,
        ins_number=str(entry["ins_number"]) if entry.get("ins_number") else None,
        group=str(entry.get("group") or "-"),
        india_status=india_status.upper(),
        eu_status=eu_status.upper(),
        us_status=us_status.upper(),
        source=source_str,
        verification_date=verified_str,
        evidence_text=str(entry["evidence_text"]) if entry.get("evidence_text") else None,
    )


def _parse_ingredients(
    compliance_result: Any,
    extracted_data: Any,
    orm_ingredients: Sequence[Any] | None,
    extracted_ingredient_names: list[str],
) -> tuple[list[IngredientScreeningItem], list[str]]:
    raw_names: list[str] = list(extracted_ingredient_names)
    if orm_ingredients:
        for ing in orm_ingredients:
            name = _extract_attr(ing, "name")
            if name and str(name).strip() and str(name).strip() not in raw_names:
                raw_names.append(str(name).strip())

    raw_screened: list[dict[str, Any]] = []
    if isinstance(compliance_result, dict) and isinstance(compliance_result.get("ingredient_results"), list):
        raw_screened = [i for i in compliance_result["ingredient_results"] if isinstance(i, dict)]
    elif isinstance(extracted_data, dict) and isinstance(extracted_data.get("ingredient_results"), list):
        raw_screened = [i for i in extracted_data["ingredient_results"] if isinstance(i, dict)]
    elif raw_names:
        raw_screened = _safe_run_ingredient_screening(raw_names)

    items = [_normalize_ingredient_entry(e) for e in raw_screened]
    return items, raw_names


class ReportService:
    """Service layer generating structured compliance reports in PDF and DOCX formats."""

    def __init__(
        self,
        db: Any = None,
        upload_dir: str | Path | None = None,
        app_name: Optional[str] = None,
    ) -> None:
        self.db = db
        if upload_dir is None:
            try:
                from ..core.config import settings

                upload_dir = settings.UPLOAD_DIR
            except Exception:
                upload_dir = None
        self.upload_dir = upload_dir
        self.app_name = app_name or DEFAULT_APPLICATION_NAME

    def get_scan(self, scan_id: str) -> Any:
        if self.db is None:
            return None
        from ..models.scan import Scan
        return self.db.query(Scan).filter(Scan.id == scan_id).first()

    def build_report_data(
        self,
        scan: Any,
        report_id: Optional[str] = None,
    ) -> ReportData:
        """Assemble complete ReportData from a Scan ORM model or dict payload."""
        scan_id = str(_extract_attr(scan, "id") or _extract_attr(scan, "scan_id") or "")
        created_at = _extract_attr(scan, "created_at")
        inspection_date = _format_utc_datetime(created_at)

        extracted_data = _extract_attr(scan, "extracted_data")
        compliance_result = _extract_attr(scan, "compliance_result")
        orm_violations = _extract_attr(scan, "violations") or []
        orm_ingredients = _extract_attr(scan, "ingredients") or []
        product_obj = _extract_attr(scan, "product")

        declarations, extracted_ing_names = _parse_declarations(extracted_data)
        decl_by_key = {d.field_key: d for d in declarations}
        ext_dict = extracted_data if isinstance(extracted_data, dict) else {}

        # Product info (from Product relationship or fallback to extracted_data)
        product_name = (
            _extract_attr(product_obj, "name")
            or _extract_attr(scan, "product_name")
            or ext_dict.get("product_name")
            or (decl_by_key["generic_name"].effective_value if "generic_name" in decl_by_key else None)
            or "Unknown Product"
        )
        brand = (
            _extract_attr(product_obj, "brand")
            or _extract_attr(scan, "brand")
            or (decl_by_key["manufacturer_name"].effective_value if "manufacturer_name" in decl_by_key else None)
        )
        category = (
            _extract_attr(product_obj, "category")
            or _extract_attr(scan, "category")
            or ext_dict.get("category")
        )
        barcode = _extract_attr(product_obj, "barcode") or _extract_attr(scan, "barcode")

        product_info = ProductInfo(
            product_id=str(_extract_attr(product_obj, "id") or _extract_attr(scan, "product_id") or "") or None,
            product_name=str(product_name),
            brand=str(brand) if brand else None,
            category=str(category) if category else None,
            barcode=str(barcode) if barcode else None,
        )

        # Rule results & summary (never recomputes legal compliance logic!)
        rule_results, stored_overall = _parse_rules(compliance_result, orm_violations)
        raw_comp_status = _extract_attr(scan, "compliance_status")
        if hasattr(raw_comp_status, "value"):
            raw_comp_status = raw_comp_status.value
        norm_comp_status = normalize_compliance_outcome(raw_comp_status)

        overall_status = stored_overall or norm_comp_status
        if norm_comp_status != "PENDING" and not stored_overall:
            overall_status = norm_comp_status

        pass_count = sum(1 for r in rule_results if r.result == "PASS")
        fail_count = sum(1 for r in rule_results if r.result == "FAIL")
        needs_review_count = sum(1 for r in rule_results if r.result == "NEEDS_REVIEW")

        compliance_summary = ComplianceSummary(
            overall_status=overall_status,
            pass_count=pass_count,
            fail_count=fail_count,
            needs_review_count=needs_review_count,
            total_rules=len(rule_results),
        )

        # Collect bounding-box evidence from rules + declarations (deduplicated)
        bounding_boxes: list[BoundingBoxEvidence] = []
        seen_boxes: set[tuple[str, str, tuple[float, ...]]] = set()

        for rule in rule_results:
            if rule.bounding_box:
                key = (rule.field or rule.rule_id, str(rule.evidence_image_id or ""), tuple(rule.bounding_box))
                if key not in seen_boxes:
                    seen_boxes.add(key)
                    label = f"{rule.field} ({rule.rule_number})" if rule.field else f"Rule {rule.rule_number}"
                    bounding_boxes.append(
                        BoundingBoxEvidence(
                            label=label,
                            field=rule.field,
                            rule_id=rule.rule_id,
                            rule_number=rule.rule_number,
                            status=rule.result,
                            image_id=rule.evidence_image_id,
                            bounding_box=rule.bounding_box,
                            source_text=rule.source_text,
                            confidence=rule.confidence,
                        )
                    )

        for decl in declarations:
            if decl.bounding_box:
                key = (decl.field_key, str(decl.evidence_image_id or ""), tuple(decl.bounding_box))
                if key not in seen_boxes:
                    seen_boxes.add(key)
                    decl_status = "PASS" if decl.status in {"VALID", "EXTRACTED", "CORRECTED"} else "NEEDS_REVIEW"
                    bounding_boxes.append(
                        BoundingBoxEvidence(
                            label=decl.label,
                            field=decl.field_key,
                            status=decl_status,
                            image_id=decl.evidence_image_id,
                            bounding_box=decl.bounding_box,
                            source_text=decl.source_text,
                            confidence=decl.confidence,
                        )
                    )

        # Collect image references and generate annotated overlays
        evidence_images = self._prepare_evidence_images(
            scan=scan,
            extracted_data=extracted_data,
            bounding_boxes=bounding_boxes,
        )

        # Ingredient screening
        ingredient_screening, raw_ingredients = _parse_ingredients(
            compliance_result=compliance_result,
            extracted_data=extracted_data,
            orm_ingredients=orm_ingredients,
            extracted_ingredient_names=extracted_ing_names,
        )

        return ReportData(
            header=ReportHeader(
                application_name=self.app_name,
                report_id=report_id or str(uuid.uuid4()),
                inspection_date=inspection_date,
                scan_id=scan_id,
            ),
            product=product_info,
            declarations=declarations,
            compliance_summary=compliance_summary,
            rule_results=rule_results,
            evidence_images=evidence_images,
            bounding_box_evidence=bounding_boxes,
            ingredient_screening=ingredient_screening,
            raw_ingredients=raw_ingredients,
            disclaimer=OFFICIAL_DISCLAIMER,
        )

    def _prepare_evidence_images(
        self,
        scan: Any,
        extracted_data: Any,
        bounding_boxes: list[BoundingBoxEvidence],
    ) -> list[EvidenceImageItem]:
        image_specs: list[tuple[str, str, Optional[str], Optional[str]]] = []

        # Multi-image list inside extracted_data if present
        if isinstance(extracted_data, dict) and isinstance(extracted_data.get("images"), list):
            for idx, entry in enumerate(extracted_data["images"]):
                if isinstance(entry, dict):
                    img_id = str(entry.get("image_id") or f"img-{idx + 1}")
                    label = str(entry.get("panel_type") or entry.get("file_name") or f"Panel {idx + 1}")
                    orig_p = entry.get("image_path") or entry.get("relative_path") or entry.get("path")
                    ann_p = entry.get("annotated_image_path")
                    if orig_p or ann_p:
                        image_specs.append((img_id, label, orig_p, ann_p))

        # Primary scan image paths on Scan model
        orig_path = _extract_attr(scan, "original_image_path")
        ann_path = _extract_attr(scan, "annotated_image_path")
        file_name = _extract_attr(scan, "file_name")
        if orig_path or ann_path:
            norm_orig = str(orig_path).replace("\\", "/") if orig_path else None
            if not any(
                spec[2] and norm_orig and (spec[2] == orig_path or str(spec[2]).replace("\\", "/").endswith(norm_orig))
                for spec in image_specs
            ):
                image_specs.insert(
                    0,
                    (
                        "primary",
                        str(file_name or "Primary Panel"),
                        orig_path,
                        ann_path,
                    ),
                )

        evidence_items: list[EvidenceImageItem] = []
        for img_id, label, orig_p, ann_p in image_specs:
            orig_bytes = load_image_bytes(orig_p, upload_dir=self.upload_dir)

            # Match bounding boxes belonging to this image (or all boxes when single primary image)
            matched_boxes = [
                b
                for b in bounding_boxes
                if b.image_id is None
                or b.image_id == img_id
                or len(image_specs) == 1
            ]

            ann_bytes: Optional[bytes] = None
            if ann_p:
                ann_bytes = load_image_bytes(ann_p, upload_dir=self.upload_dir)
            if ann_bytes is None and orig_bytes is not None:
                ann_bytes = create_annotated_image_bytes(
                    orig_bytes,
                    matched_boxes,
                    upload_dir=self.upload_dir,
                )

            if orig_bytes is None and ann_bytes is None:
                continue

            width, height = get_image_dimensions(orig_bytes or ann_bytes)
            evidence_items.append(
                EvidenceImageItem(
                    image_id=img_id,
                    label=label,
                    original_path=orig_p,
                    original_bytes=orig_bytes,
                    annotated_bytes=ann_bytes,
                    width=width,
                    height=height,
                )
            )

        return evidence_items

    def generate_pdf_from_data(
        self,
        report_data: ReportData,
        output_path: str | Path | None = None,
    ) -> bytes:
        return generate_pdf_report(report_data, output_path=output_path)

    def generate_docx_from_data(
        self,
        report_data: ReportData,
        output_path: str | Path | None = None,
    ) -> bytes:
        return generate_docx_report(report_data, output_path=output_path)

    def generate_pdf(
        self,
        scan_id: str,
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> tuple[bytes, str]:
        scan = self.get_scan(scan_id)
        if scan is None:
            raise LookupError(f"Scan '{scan_id}' not found")
        report_data = self.build_report_data(scan)
        pdf_bytes = self.generate_pdf_from_data(report_data)
        self._audit_generation("report.generated_pdf", scan_id, report_data.header.report_id, user_id, ip_address)
        filename = f"legal-metrology-report-{scan_id[:8]}.pdf"
        return pdf_bytes, filename

    def generate_docx(
        self,
        scan_id: str,
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> tuple[bytes, str]:
        scan = self.get_scan(scan_id)
        if scan is None:
            raise LookupError(f"Scan '{scan_id}' not found")
        report_data = self.build_report_data(scan)
        docx_bytes = self.generate_docx_from_data(report_data)
        self._audit_generation("report.generated_docx", scan_id, report_data.header.report_id, user_id, ip_address)
        filename = f"legal-metrology-report-{scan_id[:8]}.docx"
        return docx_bytes, filename

    def _audit_generation(
        self,
        action: str,
        scan_id: str,
        report_id: str,
        user_id: Optional[str],
        ip_address: Optional[str],
    ) -> None:
        if self.db is None:
            return
        try:
            from ..services.audit_service import AuditService
            AuditService(self.db).log(
                action=action,
                user_id=user_id,
                resource_type="scan",
                resource_id=scan_id,
                details={"report_id": report_id},
                ip_address=ip_address,
            )
            self.db.commit()
        except Exception as exc:
            logger.warning("Failed to record report audit event: %s", exc)
