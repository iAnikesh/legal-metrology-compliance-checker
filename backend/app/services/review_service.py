"""
Review workflow service.
"""
from datetime import datetime, timezone
from typing import Optional, Tuple, List

from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from backend.app.models.review import ReviewRequest, DatasetSample, ReviewStatus, ApprovalStatus
from backend.app.models.scan import Scan, ScanStatus
from backend.app.services.audit_service import AuditService


class ReviewService:
    def __init__(self, db: Session):
        self.db = db
        self.audit = AuditService(db)

    def list_pending(
        self,
        page: int = 1,
        limit: int = 20,
        assigned_to: Optional[str] = None,
    ) -> Tuple[List[ReviewRequest], int]:
        query = self.db.query(ReviewRequest).filter(
            ReviewRequest.status.in_([ReviewStatus.PENDING, ReviewStatus.IN_REVIEW])
        )
        if assigned_to:
            query = query.filter(ReviewRequest.assigned_to == assigned_to)
        total = query.count()
        items = (
            query.order_by(ReviewRequest.created_at.asc())
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return items, total

    def get_review(self, review_id: str) -> Optional[ReviewRequest]:
        return self.db.query(ReviewRequest).filter(ReviewRequest.id == review_id).first()

    def _require_review(self, review_id: str) -> ReviewRequest:
        review = self.get_review(review_id)
        if not review:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
        return review

    def _require_completable(self, review: ReviewRequest):
        """Verify required gates before approving."""
        scan: Optional[Scan] = review.scan
        if scan is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Scan linked to review not found",
            )
        # Scan must have completed at minimum EXTRACTION stage
        completable_statuses = {
            ScanStatus.RULE_CHECK,
            ScanStatus.COMPLETED,
            ScanStatus.FAILED,
        }
        if scan.status not in completable_statuses:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Scan is still in '{scan.status}' — review can only be approved after rule check is complete",
            )

    def approve(
        self,
        review_id: str,
        reviewer_id: str,
        comment: str,
        ip_address: Optional[str] = None,
    ) -> ReviewRequest:
        review = self._require_review(review_id)
        if review.status in {ReviewStatus.APPROVED, ReviewStatus.REJECTED}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Review is already {review.status}",
            )
        self._require_completable(review)

        review.status = ReviewStatus.APPROVED
        review.reviewer_comment = comment
        review.assigned_to = reviewer_id
        review.reviewed_at = datetime.now(timezone.utc)
        review.updated_at = datetime.now(timezone.utc)

        # Update dataset sample — still PENDING approval (reviewer must explicitly approve dataset)
        sample: Optional[DatasetSample] = review.scan.dataset_sample if review.scan else None
        if sample:
            sample.reviewer_id = reviewer_id
            sample.reviewer_comment = comment
            sample.reviewed_at = datetime.now(timezone.utc)
            # NOTE: We do NOT automatically set approval_status=APPROVED here.
            # Predictions must not be auto-added to the trusted dataset.

        self.db.commit()
        self.db.refresh(review)

        self.audit.log(
            action="review.approved",
            user_id=reviewer_id,
            resource_type="review_request",
            resource_id=review_id,
            details={"scan_id": review.scan_id, "comment": comment},
            ip_address=ip_address,
        )
        self.db.commit()
        return review

    def reject(
        self,
        review_id: str,
        reviewer_id: str,
        comment: str,
        reason: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> ReviewRequest:
        review = self._require_review(review_id)
        if review.status in {ReviewStatus.APPROVED, ReviewStatus.REJECTED}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Review is already {review.status}",
            )

        review.status = ReviewStatus.REJECTED
        review.reviewer_comment = comment
        review.assigned_to = reviewer_id
        review.reviewed_at = datetime.now(timezone.utc)
        review.updated_at = datetime.now(timezone.utc)

        # Quarantine dataset sample on rejection
        sample: Optional[DatasetSample] = review.scan.dataset_sample if review.scan else None
        if sample:
            from backend.app.models.review import QuarantineStatus
            sample.quarantine_status = QuarantineStatus.QUARANTINED
            sample.reviewer_id = reviewer_id
            sample.reviewer_comment = comment
            sample.reviewed_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(review)

        self.audit.log(
            action="review.rejected",
            user_id=reviewer_id,
            resource_type="review_request",
            resource_id=review_id,
            details={"scan_id": review.scan_id, "comment": comment, "reason": reason},
            ip_address=ip_address,
        )
        self.db.commit()
        return review
