from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel
from backend.app.models.review import (
    ReviewStatus, ReviewPriority, ApprovalStatus, QuarantineStatus
)


class ReviewActionRequest(BaseModel):
    comment: str
    reason: Optional[str] = None


class ReviewRequestCreate(BaseModel):
    scan_id: str
    priority: ReviewPriority = ReviewPriority.MEDIUM
    notes: Optional[str] = None


class ReviewResponse(BaseModel):
    id: str
    scan_id: str
    requested_by: str
    assigned_to: Optional[str] = None
    status: ReviewStatus
    priority: ReviewPriority
    notes: Optional[str] = None
    reviewer_comment: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ReviewDetailResponse(ReviewResponse):
    scan_summary: Optional[dict] = None

    model_config = {"from_attributes": True}


class PaginatedReviewResponse(BaseModel):
    items: List[ReviewResponse]
    total: int
    page: int
    limit: int
    pages: int


class DatasetSampleResponse(BaseModel):
    id: str
    scan_id: str
    product_id: str
    quarantine_status: QuarantineStatus
    approval_status: ApprovalStatus
    provenance: Optional[dict] = None
    reviewer_id: Optional[str] = None
    reviewer_comment: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}
