import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import relationship
from backend.app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class ProductStatus(str):
    NEW = "NEW"
    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


import enum


class ProductStatusEnum(str, enum.Enum):
    NEW = "NEW"
    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class Product(Base):
    __tablename__ = "products"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False, index=True)
    brand = Column(String(255), nullable=True, index=True)
    barcode = Column(String(100), unique=True, nullable=True, index=True)
    category = Column(String(100), nullable=True)
    image_hash = Column(String(64), nullable=True, index=True)
    status = Column(
        SAEnum(ProductStatusEnum, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=ProductStatusEnum.NEW,
    )
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)
    created_by = Column(String(36), ForeignKey("users.id"), nullable=True)

    # Relationships
    creator = relationship("User", back_populates="products_created")
    scans = relationship("Scan", back_populates="product")
    dataset_samples = relationship("DatasetSample", back_populates="product")

    def __repr__(self):
        return f"<Product id={self.id} name={self.name} barcode={self.barcode}>"
