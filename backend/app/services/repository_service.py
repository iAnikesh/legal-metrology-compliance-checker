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
from typing import Optional, Sequence
import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session
from backend.app.models.product import Product, ProductStatusEnum
from backend.app.schemas.product import ProductCreate, ProductUpdate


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
        clean = (barcode or "").strip()
        if not clean:
            return None
        return self.db.query(Product).filter(Product.barcode == clean).first()

    def find_by_image_hash(self, image_hash: str) -> Optional[Product]:
        clean = (image_hash or "").strip()
        if not clean:
            return None
        return (
            self.db.query(Product)
            .filter(Product.image_hash == clean)
            .first()
        )

    def find_by_brand_and_name(self, brand: str, name: str) -> Optional[Product]:
        clean_brand = (brand or "").strip().lower()
        clean_name = (name or "").strip().lower()
        if not clean_brand or not clean_name:
            return None
        return (
            self.db.query(Product)
            .filter(
                func.lower(func.trim(Product.brand)) == clean_brand,
                func.lower(func.trim(Product.name)) == clean_name,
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
        extra_image_hashes: Optional[Sequence[str]] = None,
    ) -> tuple[Product, bool]:
        """
        Locate an existing product or create a new one.

        Returns (product, created) where created=True if a new record was inserted.
        """
        clean_name = name.strip() if isinstance(name, str) and name.strip() else None
        clean_brand = brand.strip() if isinstance(brand, str) and brand.strip() else None
        clean_barcode = barcode.strip() if isinstance(barcode, str) and barcode.strip() else None

        # 1. Barcode match — highest confidence
        if clean_barcode:
            product = self.find_by_barcode(clean_barcode)
            if product:
                return product, False

        # 2. Image hash match across uploaded panels
        hashes_to_check: list[str] = []
        if image_hash:
            hashes_to_check.append(image_hash)
        for h in extra_image_hashes or ():
            if h and h not in hashes_to_check:
                hashes_to_check.append(h)

        for candidate_hash in hashes_to_check:
            product = self.find_by_image_hash(candidate_hash)
            if product:
                return product, False

        # 3. Brand + name exact match (case-insensitive)
        if clean_brand and clean_name:
            product = self.find_by_brand_and_name(clean_brand, clean_name)
            if product:
                return product, False

        # 4. Create new (always starts as NEW / unverified)
        product = Product(
            id=str(uuid.uuid4()),
            name=clean_name or "Unknown Product",
            brand=clean_brand,
            barcode=clean_barcode,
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
