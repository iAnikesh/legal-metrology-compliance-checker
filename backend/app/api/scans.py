"""
Scan routes — /api/v1/scans
"""
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.user import User
from backend.app.services.scan_service import (
    ScanService,
    db_compliance_to_api,
    resolve_scan_stage,
    run_scan_pipeline_task,
)

router = APIRouter(prefix="/scans", tags=["Scans"])


class ExtractionCorrectionPayload(BaseModel):
    fields: Dict[str, str]


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _require_scan_access(scan_id: str, current_user: User, db: Session):
    service = ScanService(db)
    scan = service.get_scan(scan_id)
    if not scan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")
    if current_user.role not in (UserRole.ADMIN, UserRole.REVIEWER, UserRole.INSPECTOR) and scan.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return service, scan


get_client_ip = _get_client_ip
require_scan_access = _require_scan_access


@router.post("", status_code=status.HTTP_201_CREATED)
@router.post("/", status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_scan(
    request: Request,
    background_tasks: BackgroundTasks,
    images: List[UploadFile] = File(default=[], description="Product images (jpg/png/webp)"),
    file: Optional[UploadFile] = File(None, description="Single image fallback"),
    category: str = Form("food"),
    product_name: Optional[str] = Form(None),
    panel_type: Optional[str] = Form(None),
    panel_types: List[str] = Form(default=[]),
    barcode: Optional[str] = Form(None),
    brand: Optional[str] = Form(None),
    allow_poor_quality: bool = Form(False),
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Validate/store uploaded images and schedule Vision -> Extraction -> Rules -> Ingredients."""
    upload_list: List[UploadFile] = []
    if images:
        upload_list.extend(images)
    elif file:
        upload_list.append(file)

    resolved_panels: Optional[List[str]] = list(panel_types) if panel_types else ([panel_type] if panel_type else None)

    service = ScanService(db)
    scan, saved_images, created = await service.create_scan_from_upload(
        files=upload_list,
        user_id=current_user.id,
        category=category,
        product_name=product_name,
        panel_types=resolved_panels,
        barcode=barcode,
        brand=brand,
        ip_address=_get_client_ip(request),
        allow_poor_quality=allow_poor_quality,
    )
    background_tasks.add_task(
        run_scan_pipeline_task,
        scan_id=scan.id,
        saved_images=saved_images,
        allow_poor_quality=allow_poor_quality,
        product_created=created,
        db_bind=db.get_bind(),
    )
    return {
        "scan_id": scan.id,
        "product_id": scan.product_id or "",
        "status": scan.status.value,
        "current_stage": resolve_scan_stage(scan),
        "message": "Scan submitted successfully",
    }


@router.get("/config")
def get_scan_upload_config(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
) -> Dict[str, Any]:
    """Expose backend upload limits as the single source of truth for the frontend."""
    return {
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "max_upload_files": settings.MAX_UPLOAD_FILES,
        "allowed_extensions": settings.allowed_extensions_list,
    }


@router.get("")
@router.get("/", include_in_schema=False)
def list_scans(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    scan_status: Optional[str] = Query(None, alias="status"),
    category: Optional[str] = Query(None),
    product_id: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """List scans."""
    service = ScanService(db)
    is_admin = current_user.role in (UserRole.ADMIN, UserRole.REVIEWER, UserRole.INSPECTOR)
    items, total = service.list_scans(
        user_id=current_user.id,
        page=page,
        limit=limit,
        status_filter=scan_status,
        category_filter=category,
        product_id=product_id,
        is_admin=is_admin,
    )
    return {
        "items": [service.to_scan_list_item(s) for s in items],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.get("/{scan_id}")
def get_scan(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get full scan details."""
    service, scan = _require_scan_access(scan_id, current_user, db)
    return service.to_scan_detail_payload(scan)


@router.get("/{scan_id}/status")
def get_scan_status(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Poll scan processing status."""
    _, scan = _require_scan_access(scan_id, current_user, db)
    ext_data = scan.extracted_data or {}
    return {
        "scan_id": scan.id,
        "status": scan.status.value,
        "current_stage": resolve_scan_stage(scan),
        "compliance_status": db_compliance_to_api(scan.compliance_status),
        "violation_count": scan.violation_count,
        "quality": ext_data.get("quality"),
        "error_message": scan.error_message,
        "processing_time_ms": scan.processing_time_ms,
    }


@router.get("/{scan_id}/quality")
def get_scan_quality(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return image quality assessment results."""
    _, scan = _require_scan_access(scan_id, current_user, db)
    quality = (scan.extracted_data or {}).get("quality")
    if quality:
        return quality
    return {"overall_status": "PENDING", "images": []}


@router.get("/{scan_id}/extraction")
def get_scan_extraction(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return extracted declaration fields."""
    _, scan = _require_scan_access(scan_id, current_user, db)
    fields = (scan.extracted_data or {}).get("extracted_fields", {})
    return {"fields": fields}


@router.patch("/{scan_id}/extraction")
def update_scan_extraction(
    scan_id: str,
    payload: ExtractionCorrectionPayload,
    current_user: User = Depends(require_roles(UserRole.INSPECTOR, UserRole.REVIEWER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Save manual field corrections separately from AI predictions and re-evaluate compliance."""
    service, scan = _require_scan_access(scan_id, current_user, db)
    updated_fields = service.apply_manual_corrections(
        scan=scan,
        corrections=payload.fields,
        user_id=current_user.id,
    )
    return {"fields": updated_fields}


@router.get("/{scan_id}/compliance")
def get_scan_compliance(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return deterministic rule engine compliance results."""
    _, scan = _require_scan_access(scan_id, current_user, db)
    comp = scan.compliance_result or {}
    return {
        "scan_id": scan.id,
        "overall_status": comp.get("overall_status") or db_compliance_to_api(scan.compliance_status),
        "results": comp.get("results", []),
    }


@router.get("/{scan_id}/ingredients")
def get_scan_ingredients(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return ingredient screening results."""
    _, scan = _require_scan_access(scan_id, current_user, db)
    comp = scan.compliance_result or {}
    return {"ingredients": comp.get("ingredient_results", [])}


@router.get("/{scan_id}/images/{image_id}")
def get_scan_image(
    scan_id: str,
    image_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Serve an uploaded scan image safely for authenticated, authorized users."""
    if not image_id or "/" in image_id or "\\" in image_id or ".." in image_id or "\x00" in image_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    _, scan = _require_scan_access(scan_id, current_user, db)

    images = (scan.extracted_data or {}).get("images", [])
    match = next(
        (img for img in images if isinstance(img, dict) and img.get("image_id") == image_id),
        None,
    )
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    raw_rel = match.get("relative_path")
    if not raw_rel or not isinstance(raw_rel, str):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    norm_rel = raw_rel.replace("\\", "/")
    rel_path = Path(norm_rel)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    upload_root = Path(settings.UPLOAD_DIR).resolve()
    target_path = (upload_root / rel_path).resolve()
    is_within_root = (
        target_path.is_relative_to(upload_root)
        if hasattr(target_path, "is_relative_to")
        else str(target_path).startswith(f"{upload_root}/")
    )
    if not is_within_root or not target_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image file not found")

    return FileResponse(target_path)
