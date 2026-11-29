"""
Product routes — /api/v1/products
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.product import Product, ProductStatusEnum
from backend.app.models.scan import Scan
from backend.app.models.user import User
from backend.app.schemas.product import ProductResponse, ProductUpdate
from backend.app.services.product_service import ProductService
from backend.app.services.scan_service import ScanService

router = APIRouter(prefix="/products", tags=["Products"])


def _to_product_record(product: Product, db: Session) -> Dict[str, Any]:
    scans = (
        db.query(Scan)
        .filter(Scan.product_id == product.id)
        .order_by(Scan.created_at.asc())
        .all()
    )
    first_scanned = scans[0].created_at if scans else product.created_at
    last_scanned = scans[-1].created_at if scans else product.updated_at or product.created_at
    status_val = product.status.value if isinstance(product.status, ProductStatusEnum) else str(product.status)
    return {
        "id": product.id,
        "name": product.name,
        "brand": product.brand,
        "category": product.category or "food",
        "barcode": product.barcode,
        "first_scanned_at": first_scanned.isoformat() if first_scanned else "",
        "last_scanned_at": last_scanned.isoformat() if last_scanned else "",
        "scan_count": len(scans),
        "status": "UNVERIFIED" if status_val == "NEW" else status_val,
        "novelty_status": status_val,
    }


@router.get("")
@router.get("/", include_in_schema=False)
def list_products(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    prod_status: Optional[str] = Query(None, alias="status"),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """List products with optional filtering."""
    query = db.query(Product)
    if prod_status:
        if prod_status == "UNVERIFIED":
            query = query.filter(Product.status.in_([ProductStatusEnum.NEW, ProductStatusEnum.UNVERIFIED]))
        else:
            try:
                query = query.filter(Product.status == ProductStatusEnum(prod_status))
            except ValueError:
                pass
    if category:
        query = query.filter(Product.category == category)
    if search:
        term = f"%{search}%"
        query = query.filter((Product.name.ilike(term)) | (Product.brand.ilike(term)))

    total = query.count()
    items = (
        query.order_by(Product.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {
        "items": [_to_product_record(p, db) for p in items],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.get("/{product_id}")
def get_product(
    product_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get product details."""
    service = ProductService(db)
    product = service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return _to_product_record(product, db)


@router.get("/{product_id}/scans")
def get_product_scans(
    product_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List scan history for a product."""
    service = ProductService(db)
    product = service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    scans = (
        db.query(Scan)
        .filter(Scan.product_id == product_id)
        .order_by(Scan.created_at.desc())
        .all()
    )
    scan_svc = ScanService(db)
    return [scan_svc.to_scan_list_item(s) for s in scans]


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: str,
    payload: ProductUpdate,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
):
    """Update product metadata. Requires REVIEWER or ADMIN role."""
    service = ProductService(db)
    product = service.update_product(product_id, payload)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    db.commit()
    db.refresh(product)
    return product
