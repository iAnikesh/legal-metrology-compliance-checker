"""
Product routes — /api/v1/products
"""
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.product import ProductStatusEnum
from backend.app.models.user import User
from backend.app.schemas.product import (
    PaginatedProductResponse,
    ProductDetailResponse,
    ProductResponse,
    ProductUpdate,
)
from backend.app.services.product_service import ProductService

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/", response_model=PaginatedProductResponse)
def list_products(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    prod_status: Optional[ProductStatusEnum] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """List products with optional filtering."""
    service = ProductService(db)
    items, total = service.list_products(page=page, limit=limit, status=prod_status, search=search)
    return PaginatedProductResponse(
        items=items,
        total=total,
        page=page,
        limit=limit,
        pages=math.ceil(total / limit) if total else 0,
    )


@router.get("/{product_id}", response_model=ProductDetailResponse)
def get_product(
    product_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Get product details."""
    service = ProductService(db)
    product = service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    scan_count = service.get_scan_count(product_id)
    # Merge scan_count into response
    response = ProductDetailResponse.model_validate(product)
    response.scan_count = scan_count
    return response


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
