import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, DateTime, Enum as SAEnum, ForeignKey,
    Text, Integer, JSON, Boolean
)
from sqlalchemy.orm import relationship
from backend.app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class ScanStatus(str, enum.Enum):
    RECEIVED = "RECEIVED"
    PROCESSING = "PROCESSING"
    QUALITY_CHECK = "QUALITY_CHECK"
    OCR = "OCR"
    EXTRACTION = "EXTRACTION"
    RULE_CHECK = "RULE_CHECK"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    FAILED_OCR = "FAILED_OCR"
    FAILED_EXTRACTION = "FAILED_EXTRACTION"
    FAILED_QUALITY = "FAILED_QUALITY"


class ComplianceStatus(str, enum.Enum):
    PENDING = "PENDING"
    COMPLIANT = "COMPLIANT"
    NON_COMPLIANT = "NON_COMPLIANT"
    WARNING = "WARNING"
    ERROR = "ERROR"


class ViolationSeverity(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Scan(Base):
    __tablename__ = "scans"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    product_id = Column(String(36), ForeignKey("products.id"), nullable=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    status = Column(
        SAEnum(ScanStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=ScanStatus.RECEIVED,
    )
    original_image_path = Column(String(512), nullable=True)
    annotated_image_path = Column(String(512), nullable=True)
    file_name = Column(String(255), nullable=True)
    file_size = Column(Integer, nullable=True)
    image_hash = Column(String(64), nullable=True, index=True)
    raw_ocr_text = Column(Text, nullable=True)
    extracted_data = Column(JSON, nullable=True)
    compliance_result = Column(JSON, nullable=True)
    compliance_status = Column(
        SAEnum(ComplianceStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=True,
        default=ComplianceStatus.PENDING,
    )
    violation_count = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    processing_time_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    product = relationship("Product", back_populates="scans")
    user = relationship("User", back_populates="scans", foreign_keys=[user_id])
    ingredients = relationship("Ingredient", back_populates="scan", cascade="all, delete-orphan")
    violations = relationship("Violation", back_populates="scan", cascade="all, delete-orphan")
    dataset_sample = relationship("DatasetSample", back_populates="scan", uselist=False)
    review_request = relationship("ReviewRequest", back_populates="scan", uselist=False)

    def __repr__(self):
        return f"<Scan id={self.id} status={self.status}>"


class Ingredient(Base):
    __tablename__ = "ingredients"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scan_id = Column(String(36), ForeignKey("scans.id"), nullable=False)
    name = Column(String(255), nullable=False)
    quantity = Column(String(100), nullable=True)
    unit = Column(String(50), nullable=True)
    is_allergen = Column(Boolean, default=False)
    allergen_type = Column(String(100), nullable=True)
    position = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    scan = relationship("Scan", back_populates="ingredients")

    def __repr__(self):
        return f"<Ingredient id={self.id} name={self.name}>"


class Violation(Base):
    __tablename__ = "violations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scan_id = Column(String(36), ForeignKey("scans.id"), nullable=False)
    rule_id = Column(String(100), nullable=True)
    rule_name = Column(String(255), nullable=True)
    severity = Column(
        SAEnum(ViolationSeverity, values_callable=lambda x: [e.value for e in x]),
        nullable=True,
    )
    description = Column(Text, nullable=True)
    field_name = Column(String(100), nullable=True)
    field_value = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    scan = relationship("Scan", back_populates="violations")

    def __repr__(self):
        return f"<Violation id={self.id} rule={self.rule_name} severity={self.severity}>"
