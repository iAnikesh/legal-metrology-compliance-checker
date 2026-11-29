"""
Review routes — /api/v1/review
"""
import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.user import User
from backend.app.schemas.review import (
    PaginatedReviewResponse,
    ReviewActionRequest,
    ReviewDetailResponse,
    ReviewResponse,
)
from backend.app.services.review_service import ReviewService

router = APIRouter(prefix="/review", tags=["Review"])


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.get("/pending", response_model=PaginatedReviewResponse)
def list_pending(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
):
    """List pending review requests. Requires REVIEWER or ADMIN."""
    service = ReviewService(db)
    is_admin = current_user.role == UserRole.ADMIN
    assigned_to = None if is_admin else current_user.id
    items, total = service.list_pending(page=page, limit=limit, assigned_to=assigned_to)
    return PaginatedReviewResponse(
        items=items,
        total=total,
        page=page,
        limit=limit,
        pages=math.ceil(total / limit) if total else 0,
    )


@router.get("/{review_id}", response_model=ReviewDetailResponse)
def get_review(
    review_id: str,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
):
    """Get review details. Requires REVIEWER or ADMIN."""
    service = ReviewService(db)
    review = service.get_review(review_id)
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")

    response = ReviewDetailResponse.model_validate(review)
    if review.scan:
        response.scan_summary = {
            "id": review.scan.id,
            "status": review.scan.status,
            "compliance_status": review.scan.compliance_status,
            "violation_count": review.scan.violation_count,
            "file_name": review.scan.file_name,
        }
    return response


@router.post("/{review_id}/approve", response_model=ReviewResponse)
def approve_review(
    review_id: str,
    payload: ReviewActionRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
):
    """Approve a review. Requires REVIEWER or ADMIN."""
    service = ReviewService(db)
    review = service.approve(
        review_id=review_id,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=_get_client_ip(request),
    )
    return review


@router.post("/{review_id}/reject", response_model=ReviewResponse)
def reject_review(
    review_id: str,
    payload: ReviewActionRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
):
    """Reject a review. Requires REVIEWER or ADMIN."""
    service = ReviewService(db)
    review = service.reject(
        review_id=review_id,
        reviewer_id=current_user.id,
        comment=payload.comment,
        reason=payload.reason,
        ip_address=_get_client_ip(request),
    )
    return review
