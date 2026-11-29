import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Enum as SAEnum, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from backend.app.database.connection import Base


def utcnow():
    return datetime.now(timezone.utc)


class QuarantineStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    QUARANTINED = "QUARANTINED"
    RELEASED = "RELEASED"


class ApprovalStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ReviewStatus(str, enum.Enum):
    PENDING = "PENDING"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ReviewPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class DatasetSample(Base):
    __tablename__ = "dataset_samples"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scan_id = Column(String(36), ForeignKey("scans.id"), nullable=False)
    product_id = Column(String(36), ForeignKey("products.id"), nullable=False)
    quarantine_status = Column(
        SAEnum(QuarantineStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=QuarantineStatus.ACTIVE,
    )
    approval_status = Column(
        SAEnum(ApprovalStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=ApprovalStatus.PENDING,
    )
    provenance = Column(JSON, nullable=True)
    reviewer_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    reviewer_comment = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    scan = relationship("Scan", back_populates="dataset_sample")
    product = relationship("Product", back_populates="dataset_samples")
    reviewer = relationship("User", back_populates="dataset_samples_reviewed")

    def __repr__(self):
        return f"<DatasetSample id={self.id} approval={self.approval_status}>"


class ReviewRequest(Base):
    __tablename__ = "review_requests"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scan_id = Column(String(36), ForeignKey("scans.id"), nullable=False)
    requested_by = Column(String(36), ForeignKey("users.id"), nullable=False)
    assigned_to = Column(String(36), ForeignKey("users.id"), nullable=True)
    status = Column(
        SAEnum(ReviewStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=ReviewStatus.PENDING,
    )
    priority = Column(
        SAEnum(ReviewPriority, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=ReviewPriority.MEDIUM,
    )
    notes = Column(Text, nullable=True)
    reviewer_comment = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    scan = relationship("Scan", back_populates="review_request")
    requester = relationship("User", back_populates="review_requests_made", foreign_keys=[requested_by])
    assignee = relationship("User", back_populates="review_requests_assigned", foreign_keys=[assigned_to])

    def __repr__(self):
        return f"<ReviewRequest id={self.id} status={self.status}>"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    action = Column(String(100), nullable=False)
    resource_type = Column(String(100), nullable=True)
    resource_id = Column(String(100), nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=utcnow)

    # Relationships
    user = relationship("User", back_populates="audit_logs")

    def __repr__(self):
        return f"<AuditLog id={self.id} action={self.action}>"
