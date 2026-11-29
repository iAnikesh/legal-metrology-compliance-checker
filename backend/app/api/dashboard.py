"""
Dashboard routes — /api/v1/dashboard
"""
from collections import Counter, defaultdict
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.product import Product
from backend.app.models.review import ReviewRequest, ReviewStatus
from backend.app.models.scan import ComplianceStatus, Scan, Violation
from backend.app.models.user import User
from backend.app.schemas.dashboard import (
    DashboardStatsResponse,
)
from backend.app.services.scan_service import ScanService, db_compliance_to_api

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_summary(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return frontend DashboardSummary metrics aggregated from the database."""
    total_products = db.query(func.count(Product.id)).scalar() or 0
    scans = db.query(Scan).all()
    total_inspections = len(scans)
    pending_reviews = (
        db.query(func.count(ReviewRequest.id))
        .filter(ReviewRequest.status == ReviewStatus.PENDING)
        .scalar()
        or 0
    )

    pass_count = 0
    fail_count = 0
    needs_review_count = 0
    category_counts: Counter[str] = Counter()
    trends: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"pass": 0, "fail": 0, "needs_review": 0}
    )
    ingredient_alerts_counter: Counter[tuple[str, str]] = Counter()

    for scan in scans:
        comp = scan.compliance_result or {}
        overall = comp.get("overall_status") or db_compliance_to_api(scan.compliance_status)
        if overall == "PASS":
            pass_count += 1
        elif overall == "FAIL":
            fail_count += 1
        elif overall == "NEEDS_REVIEW":
            needs_review_count += 1

        ext = scan.extracted_data or {}
        cat = (scan.product.category if scan.product else None) or ext.get("category") or "food"
        category_counts[cat] += 1

        if scan.created_at:
            day = scan.created_at.strftime("%Y-%m-%d")
            if overall == "PASS":
                trends[day]["pass"] += 1
            elif overall == "FAIL":
                trends[day]["fail"] += 1
            elif overall == "NEEDS_REVIEW":
                trends[day]["needs_review"] += 1

        for ing in comp.get("ingredient_results", []):
            grp = ing.get("group", "C")
            if grp in ("A", "B"):
                ingredient_alerts_counter[(ing.get("name", "Unknown"), f"Group {grp}")] += 1

    return {
        "total_products": total_products,
        "total_inspections": total_inspections,
        "pass_count": pass_count,
        "fail_count": fail_count,
        "needs_review_count": needs_review_count,
        "pending_reviews": pending_reviews,
        "category_distribution": [
            {"category": cat, "count": cnt} for cat, cnt in category_counts.most_common()
        ],
        "inspection_trends": [
            {"date": day, **counts} for day, counts in sorted(trends.items())
        ],
        "ingredient_alerts": [
            {"name": name, "count": cnt, "status": status_label}
            for (name, status_label), cnt in ingredient_alerts_counter.most_common(10)
        ],
    }


@router.get("/stats", response_model=DashboardStatsResponse)
def get_stats(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Aggregate legacy dashboard statistics from actual database queries."""
    total_products = db.query(func.count(Product.id)).scalar() or 0
    total_scans = db.query(func.count(Scan.id)).scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    pending_reviews = (
        db.query(func.count(ReviewRequest.id))
        .filter(ReviewRequest.status == ReviewStatus.PENDING)
        .scalar()
        or 0
    )

    compliance_rows = (
        db.query(Scan.compliance_status, func.count(Scan.id))
        .group_by(Scan.compliance_status)
        .all()
    )
    compliance_distribution = {
        (row[0].value if row[0] else "PENDING"): row[1]
        for row in compliance_rows
    }

    violation_rows = (
        db.query(Violation.severity, func.count(Violation.id))
        .group_by(Violation.severity)
        .all()
    )
    violation_counts = {
        (row[0].value if row[0] else "UNKNOWN"): row[1]
        for row in violation_rows
    }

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


@router.get("/recent-scans")
def recent_scans(
    limit: int = 10,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Get most recent scans in ScanListItem format."""
    is_admin = current_user.role in (UserRole.ADMIN, UserRole.REVIEWER, UserRole.INSPECTOR)
    query = db.query(Scan)
    if not is_admin:
        query = query.filter(Scan.user_id == current_user.id)
    scans = query.order_by(Scan.created_at.desc()).limit(min(limit, 50)).all()
    service = ScanService(db)
    return [service.to_scan_list_item(s) for s in scans]


@router.get("/compliance-distribution")
def compliance_distribution(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Get compliance distribution statistics."""
    scans = db.query(Scan).all()
    counts: Counter[str] = Counter()
    for scan in scans:
        comp = scan.compliance_result or {}
        overall = comp.get("overall_status") or db_compliance_to_api(scan.compliance_status)
        counts[overall] += 1
    return [{"status": status_name, "count": cnt} for status_name, cnt in counts.items()]


@router.get("/top-violations")
def top_violations(
    limit: int = 10,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Get most frequent compliance rule failures."""
    rows = (
        db.query(
            Violation.rule_id,
            Violation.rule_name,
            func.count(Violation.id).label("cnt"),
        )
        .group_by(Violation.rule_id, Violation.rule_name)
        .order_by(func.count(Violation.id).desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "rule_id": row[0] or "UNKNOWN",
            "description": row[1] or row[0] or "Compliance violation",
            "count": row[2],
        }
        for row in rows
    ]
