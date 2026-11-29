from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel
from backend.app.models.product import ProductStatusEnum


class ProductBase(BaseModel):
    name: str
    brand: Optional[str] = None
    barcode: Optional[str] = None
    category: Optional[str] = None


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    status: Optional[ProductStatusEnum] = None


class ProductResponse(ProductBase):
    id: str
    status: ProductStatusEnum
    image_hash: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    created_by: Optional[str] = None

    model_config = {"from_attributes": True}


class ProductDetailResponse(ProductResponse):
    scan_count: int = 0

    model_config = {"from_attributes": True}


class PaginatedProductResponse(BaseModel):
    items: List[ProductResponse]
    total: int
    page: int
    limit: int
    pages: int
