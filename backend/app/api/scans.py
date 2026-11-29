"""
Scan routes — /api/v1/scans
"""
import math
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, Query, status
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.scan import ScanStatus
from backend.app.models.user import User
from backend.app.schemas.scan import (
    PaginatedScanResponse,
    ScanDetailResponse,
    ScanResponse,
    ScanStatusResponse,
)
from backend.app.services.scan_service import ScanService

router = APIRouter(prefix="/scans", tags=["Scans"])


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/", response_model=ScanResponse, status_code=status.HTTP_201_CREATED)
async def create_scan(
    request: Request,
    file: UploadFile = File(..., description="Product image (jpg/png/webp/heic)"),
    product_name: Optional[str] = Form(None),
    barcode: Optional[str] = Form(None),
    brand: Optional[str] = Form(None),
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Submit a new product scan."""
    service = ScanService(db)
    scan = await service.create_scan(
        file=file,
        user_id=current_user.id,
        product_name=product_name,
        barcode=barcode,
        brand=brand,
        ip_address=_get_client_ip(request),
    )
    return scan


@router.get("/", response_model=PaginatedScanResponse)
def list_scans(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    scan_status: Optional[ScanStatus] = Query(None, alias="status"),
    product_id: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """List scans. Admins see all; other users see only their own."""
    service = ScanService(db)
    is_admin = current_user.role == UserRole.ADMIN
    items, total = service.list_scans(
        user_id=current_user.id,
        page=page,
        limit=limit,
        status_filter=scan_status,
        product_id=product_id,
        is_admin=is_admin,
    )
    return PaginatedScanResponse(
        items=items,
        total=total,
        page=page,
        limit=limit,
        pages=math.ceil(total / limit) if total else 0,
    )


@router.get("/{scan_id}", response_model=ScanDetailResponse)
def get_scan(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Get full scan details."""
    service = ScanService(db)
    scan = service.get_scan(scan_id)
    if not scan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")
    # Non-admins can only see their own scans
    if current_user.role != UserRole.ADMIN and scan.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return scan


@router.get("/{scan_id}/status", response_model=ScanStatusResponse)
def get_scan_status(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Poll scan processing status."""
    service = ScanService(db)
    scan = service.get_scan(scan_id)
    if not scan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found")
    if current_user.role != UserRole.ADMIN and scan.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return scan
