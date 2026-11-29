"""
Product repository service.

Matching strategy (priority order):
1. Barcode match — most reliable
2. Image hash match — visual identity
3. Brand + name exact match — textual identity
4. No match → create new product

Never merge based on name alone without brand or barcode confirmation.
"""
import hashlib
from typing import Optional
from sqlalchemy.orm import Session
from backend.app.models.product import Product, ProductStatusEnum
from backend.app.schemas.product import ProductCreate, ProductUpdate
import uuid


def compute_image_hash(image_bytes: bytes) -> str:
    """Compute SHA-256 hash of image bytes."""
    return hashlib.sha256(image_bytes).hexdigest()


class ProductRepository:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # Core matching
    # ------------------------------------------------------------------

    def find_by_barcode(self, barcode: str) -> Optional[Product]:
        if not barcode:
            return None
        return self.db.query(Product).filter(Product.barcode == barcode).first()

    def find_by_image_hash(self, image_hash: str) -> Optional[Product]:
        if not image_hash:
            return None
        return (
            self.db.query(Product)
            .filter(Product.image_hash == image_hash)
            .first()
        )

    def find_by_brand_and_name(self, brand: str, name: str) -> Optional[Product]:
        if not brand or not name:
            return None
        return (
            self.db.query(Product)
            .filter(
                Product.brand == brand.strip(),
                Product.name == name.strip(),
            )
            .first()
        )

    def find_or_create(
        self,
        name: Optional[str],
        brand: Optional[str],
        barcode: Optional[str],
        image_hash: Optional[str],
        created_by: Optional[str] = None,
    ) -> tuple[Product, bool]:
        """
        Locate an existing product or create a new one.

        Returns (product, created) where created=True if a new record was inserted.
        """
        # 1. Barcode match — highest confidence
        if barcode:
            product = self.find_by_barcode(barcode)
            if product:
                return product, False

        # 2. Image hash match
        if image_hash:
            product = self.find_by_image_hash(image_hash)
            if product:
                return product, False

        # 3. Brand + name exact match
        if brand and name:
            product = self.find_by_brand_and_name(brand, name)
            if product:
                return product, False

        # 4. Create new
        product = Product(
            id=str(uuid.uuid4()),
            name=name or "Unknown Product",
            brand=brand,
            barcode=barcode,
            image_hash=image_hash,
            status=ProductStatusEnum.NEW,
            created_by=created_by,
        )
        self.db.add(product)
        self.db.flush()  # get the ID without committing
        return product, True

    # ------------------------------------------------------------------
    # CRUD helpers
    # ------------------------------------------------------------------

    def get_by_id(self, product_id: str) -> Optional[Product]:
        return self.db.query(Product).filter(Product.id == product_id).first()

    def list_products(
        self,
        page: int = 1,
        limit: int = 20,
        status: Optional[ProductStatusEnum] = None,
        search: Optional[str] = None,
    ):
        query = self.db.query(Product)
        if status:
            query = query.filter(Product.status == status)
        if search:
            term = f"%{search}%"
            query = query.filter(
                (Product.name.ilike(term)) | (Product.brand.ilike(term))
            )
        total = query.count()
        items = query.order_by(Product.created_at.desc()).offset((page - 1) * limit).limit(limit).all()
        return items, total

    def update(self, product: Product, updates: ProductUpdate) -> Product:
        for field, value in updates.model_dump(exclude_unset=True).items():
            setattr(product, field, value)
        self.db.flush()
        return product
