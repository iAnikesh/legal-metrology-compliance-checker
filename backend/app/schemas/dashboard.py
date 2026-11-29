from typing import Dict, List, Any
from pydantic import BaseModel
from backend.app.schemas.scan import ScanSummaryResponse


class DashboardStatsResponse(BaseModel):
    total_products: int
    total_scans: int
    total_users: int
    pending_reviews: int
    violation_counts: Dict[str, int]
    compliance_distribution: Dict[str, int]
    scan_status_distribution: Dict[str, int]


class ComplianceDistributionResponse(BaseModel):
    distribution: Dict[str, int]
    total: int


class RecentScansResponse(BaseModel):
    scans: List[ScanSummaryResponse]
    total: int
