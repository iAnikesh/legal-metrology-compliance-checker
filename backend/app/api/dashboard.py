"""
Dashboard routes — /api/v1/dashboard
"""
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.user import User
from backend.app.models.product import Product
from backend.app.models.scan import Scan, ScanStatus, ComplianceStatus
from backend.app.models.review import ReviewRequest, ReviewStatus
from backend.app.schemas.dashboard import (
    DashboardStatsResponse,
    ComplianceDistributionResponse,
    RecentScansResponse,
)
from backend.app.schemas.scan import ScanSummaryResponse

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStatsResponse)
def get_stats(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Aggregate dashboard statistics from actual database queries."""
    total_products = db.query(func.count(Product.id)).scalar() or 0
    total_scans = db.query(func.count(Scan.id)).scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    pending_reviews = (
        db.query(func.count(ReviewRequest.id))
        .filter(ReviewRequest.status == ReviewStatus.PENDING)
        .scalar()
        or 0
    )

    # Compliance distribution
    compliance_rows = (
        db.query(Scan.compliance_status, func.count(Scan.id))
        .group_by(Scan.compliance_status)
        .all()
    )
    compliance_distribution = {
        (row[0].value if row[0] else "PENDING"): row[1]
        for row in compliance_rows
    }

    # Violation counts by severity
    from backend.app.models.scan import Violation, ViolationSeverity
    violation_rows = (
        db.query(Violation.severity, func.count(Violation.id))
        .group_by(Violation.severity)
        .all()
    )
    violation_counts = {
        (row[0].value if row[0] else "UNKNOWN"): row[1]
        for row in violation_rows
    }

    # Scan status distribution
    status_rows = (
        db.query(Scan.status, func.count(Scan.id))
        .group_by(Scan.status)
        .all()
    )
    scan_status_distribution = {
        (row[0].value if row[0] else "UNKNOWN"): row[1]
        for row in status_rows
    }

    return DashboardStatsResponse(
        total_products=total_products,
        total_scans=total_scans,
        total_users=total_users,
        pending_reviews=pending_reviews,
        violation_counts=violation_counts,
        compliance_distribution=compliance_distribution,
        scan_status_distribution=scan_status_distribution,
    )


@router.get("/recent-scans", response_model=RecentScansResponse)
def recent_scans(
    limit: int = 10,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Get most recent scans."""
    is_admin = current_user.role == UserRole.ADMIN
    query = db.query(Scan)
    if not is_admin:
        query = query.filter(Scan.user_id == current_user.id)
    scans = query.order_by(Scan.created_at.desc()).limit(min(limit, 50)).all()
    return RecentScansResponse(
        scans=[ScanSummaryResponse.model_validate(s) for s in scans],
        total=len(scans),
    )


@router.get("/compliance-distribution", response_model=ComplianceDistributionResponse)
def compliance_distribution(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Get compliance distribution statistics."""
    rows = (
        db.query(Scan.compliance_status, func.count(Scan.id))
        .group_by(Scan.compliance_status)
        .all()
    )
    dist = {
        (row[0].value if row[0] else "PENDING"): row[1]
        for row in rows
    }
    total = sum(dist.values())
    return ComplianceDistributionResponse(distribution=dist, total=total)
