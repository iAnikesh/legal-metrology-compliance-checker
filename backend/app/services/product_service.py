"""
Product CRUD service.
"""
from typing import Optional, Tuple, List
from sqlalchemy.orm import Session
from backend.app.models.product import Product, ProductStatusEnum
from backend.app.schemas.product import ProductUpdate
from backend.app.services.repository_service import ProductRepository


class ProductService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ProductRepository(db)

    def get_product(self, product_id: str) -> Optional[Product]:
        return self.repo.get_by_id(product_id)

    def list_products(
        self,
        page: int = 1,
        limit: int = 20,
        status: Optional[ProductStatusEnum] = None,
        search: Optional[str] = None,
    ) -> Tuple[List[Product], int]:
        return self.repo.list_products(page=page, limit=limit, status=status, search=search)

    def update_product(self, product_id: str, updates: ProductUpdate) -> Optional[Product]:
        product = self.repo.get_by_id(product_id)
        if not product:
            return None
        return self.repo.update(product, updates)

    def get_scan_count(self, product_id: str) -> int:
        from backend.app.models.scan import Scan
        return self.db.query(Scan).filter(Scan.product_id == product_id).count()
