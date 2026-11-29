"""
Review routes — /api/v1/review and /api/v1/review-queue
"""
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.product import ProductStatusEnum
from backend.app.models.review import (
    ApprovalStatus,
    DatasetSample,
    QuarantineStatus,
    ReviewRequest,
    ReviewStatus,
)
from backend.app.models.user import User
from backend.app.schemas.review import (
    PaginatedReviewResponse,
    ReviewActionRequest,
    ReviewDetailResponse,
    ReviewResponse,
)
from backend.app.services.audit_service import AuditService
from backend.app.services.review_service import ReviewService
from backend.app.services.scan_service import ScanService

router = APIRouter(prefix="/review", tags=["Review"])
queue_router = APIRouter(prefix="/review-queue", tags=["Review Queue"])


class ReviewQueueActionPayload(BaseModel):
    reviewer_comment: Optional[str] = None
    comment: Optional[str] = None


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _to_queue_item(review: ReviewRequest, db: Session) -> Dict[str, Any]:
    scan = review.scan
    scan_svc = ScanService(db)
    detail = scan_svc.to_scan_detail_payload(scan) if scan else {}
    ext_data = (scan.extracted_data or {}) if scan else {}
    ocr_lines: List[Dict[str, Any]] = []
    for img in (ext_data.get("ocr") or {}).get("images", []):
        for ln in img.get("lines", []):
            ocr_lines.append(
                {
                    "text": ln.get("text", ""),
                    "confidence": ln.get("confidence"),
                    "image_id": img.get("image_id"),
                }
            )
    overall = detail.get("overall_status") or "NEEDS_REVIEW"
    reason = (
        "New product record awaiting verification"
        if (detail.get("novelty") or {}).get("status") == "NEW"
        else f"Compliance verdict: {overall}"
    )
    return {
        "scan_id": review.scan_id,
        "product_id": detail.get("product_id"),
        "product_name": detail.get("product_name") or "Unknown Product",
        "category": detail.get("category") or "food",
        "reason": reason,
        "status": review.status.value if isinstance(review.status, ReviewStatus) else str(review.status),
        "confidence": None,
        "created_at": review.created_at.isoformat() if review.created_at else "",
        "reviewer_comment": review.reviewer_comment,
        "ocr_results": ocr_lines,
        "extracted_fields": detail.get("extracted_fields", {}),
        "compliance_results": detail.get("compliance_results", []),
        "images": detail.get("images", []),
    }


@queue_router.get("")
@queue_router.get("/", include_in_schema=False)
def list_review_queue(
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List review queue items formatted for the ReviewQueue UI."""
    reviews = (
        db.query(ReviewRequest)
        .order_by(ReviewRequest.created_at.desc())
        .all()
    )
    return [_to_queue_item(r, db) for r in reviews]


@queue_router.get("/{scan_id}")
def get_review_queue_detail(
    scan_id: str,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get review queue details for a scan."""
    review = db.query(ReviewRequest).filter(ReviewRequest.scan_id == scan_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")
    return _to_queue_item(review, db)


@queue_router.post("/{scan_id}/approve")
def approve_review_queue(
    scan_id: str,
    payload: ReviewQueueActionPayload,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Approve a scan in the review queue and promote its dataset/product status."""
    review = db.query(ReviewRequest).filter(ReviewRequest.scan_id == scan_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")

    comment = payload.reviewer_comment or payload.comment or "Approved by reviewer"
    review.status = ReviewStatus.APPROVED
    review.reviewer_comment = comment
    review.assigned_to = current_user.id
    review.reviewed_at = datetime.now(timezone.utc)

    sample = db.query(DatasetSample).filter(DatasetSample.scan_id == scan_id).first()
    if sample:
        sample.approval_status = ApprovalStatus.APPROVED
        sample.quarantine_status = QuarantineStatus.RELEASED
        sample.reviewer_id = current_user.id
        sample.reviewer_comment = comment
        sample.reviewed_at = datetime.now(timezone.utc)

    if review.scan and review.scan.product:
        review.scan.product.status = ProductStatusEnum.VERIFIED

    AuditService(db).log(
        action="review.approved",
        user_id=current_user.id,
        resource_type="scan",
        resource_id=scan_id,
        details={"comment": comment},
        ip_address=_get_client_ip(request),
    )
    db.commit()
    return {"scan_id": scan_id, "status": "APPROVED", "reviewer_comment": comment}


@queue_router.post("/{scan_id}/reject")
def reject_review_queue(
    scan_id: str,
    payload: ReviewQueueActionPayload,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Reject a scan in the review queue and keep it quarantined."""
    review = db.query(ReviewRequest).filter(ReviewRequest.scan_id == scan_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")

    comment = payload.reviewer_comment or payload.comment or "Rejected by reviewer"
    review.status = ReviewStatus.REJECTED
    review.reviewer_comment = comment
    review.assigned_to = current_user.id
    review.reviewed_at = datetime.now(timezone.utc)

    sample = db.query(DatasetSample).filter(DatasetSample.scan_id == scan_id).first()
    if sample:
        sample.approval_status = ApprovalStatus.REJECTED
        sample.quarantine_status = QuarantineStatus.QUARANTINED
        sample.reviewer_id = current_user.id
        sample.reviewer_comment = comment
        sample.reviewed_at = datetime.now(timezone.utc)

    AuditService(db).log(
        action="review.rejected",
        user_id=current_user.id,
        resource_type="scan",
        resource_id=scan_id,
        details={"comment": comment},
        ip_address=_get_client_ip(request),
    )
    db.commit()
    return {"scan_id": scan_id, "status": "REJECTED", "reviewer_comment": comment}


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
    return service.approve(
        review_id=review_id,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=_get_client_ip(request),
    )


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
    return service.reject(
        review_id=review_id,
        reviewer_id=current_user.id,
        comment=payload.comment,
        reason=payload.reason,
        ip_address=_get_client_ip(request),
    )
