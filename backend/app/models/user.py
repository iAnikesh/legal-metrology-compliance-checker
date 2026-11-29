import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, DateTime, Enum as SAEnum
from sqlalchemy.orm import relationship
from backend.app.database.connection import Base
from backend.app.core.permissions import UserRole


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    role = Column(
        SAEnum(UserRole, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=UserRole.PUBLIC,
    )
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    # Relationships
    scans = relationship("Scan", back_populates="user", foreign_keys="Scan.user_id")
    products_created = relationship("Product", back_populates="creator")
    audit_logs = relationship("AuditLog", back_populates="user")
    review_requests_made = relationship(
        "ReviewRequest", back_populates="requester", foreign_keys="ReviewRequest.requested_by"
    )
    review_requests_assigned = relationship(
        "ReviewRequest", back_populates="assignee", foreign_keys="ReviewRequest.assigned_to"
    )
    dataset_samples_reviewed = relationship("DatasetSample", back_populates="reviewer")

    def __repr__(self):
        return f"<User id={self.id} email={self.email} role={self.role}>"
