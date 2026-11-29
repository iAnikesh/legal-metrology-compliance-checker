from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel
from backend.app.models.scan import ScanStatus, ComplianceStatus, ViolationSeverity


# ---------------------------------------------------------------------------
# Ingredient schemas
# ---------------------------------------------------------------------------

class IngredientBase(BaseModel):
    name: str
    quantity: Optional[str] = None
    unit: Optional[str] = None
    is_allergen: bool = False
    allergen_type: Optional[str] = None
    position: Optional[int] = None


class IngredientResponse(IngredientBase):
    id: str
    scan_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Violation schemas
# ---------------------------------------------------------------------------

class ViolationBase(BaseModel):
    rule_id: Optional[str] = None
    rule_name: Optional[str] = None
    severity: Optional[ViolationSeverity] = None
    description: Optional[str] = None
    field_name: Optional[str] = None
    field_value: Optional[str] = None


class ViolationResponse(ViolationBase):
    id: str
    scan_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Scan schemas
# ---------------------------------------------------------------------------

class ScanCreate(BaseModel):
    product_name: Optional[str] = None
    barcode: Optional[str] = None
    brand: Optional[str] = None


class ScanResponse(BaseModel):
    id: str
    product_id: Optional[str] = None
    user_id: str
    status: ScanStatus
    file_name: Optional[str] = None
    file_size: Optional[int] = None
    compliance_status: Optional[ComplianceStatus] = None
    violation_count: int = 0
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ScanStatusResponse(BaseModel):
    id: str
    status: ScanStatus
    compliance_status: Optional[ComplianceStatus] = None
    violation_count: int = 0
    error_message: Optional[str] = None
    processing_time_ms: Optional[int] = None

    model_config = {"from_attributes": True}


class ScanDetailResponse(ScanResponse):
    original_image_path: Optional[str] = None
    annotated_image_path: Optional[str] = None
    image_hash: Optional[str] = None
    raw_ocr_text: Optional[str] = None
    extracted_data: Optional[Dict[str, Any]] = None
    compliance_result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    processing_time_ms: Optional[int] = None
    ingredients: List[IngredientResponse] = []
    violations: List[ViolationResponse] = []

    model_config = {"from_attributes": True}


class ScanSummaryResponse(BaseModel):
    id: str
    product_id: Optional[str] = None
    status: ScanStatus
    compliance_status: Optional[ComplianceStatus] = None
    violation_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class PaginatedScanResponse(BaseModel):
    items: List[ScanResponse]
    total: int
    page: int
    limit: int
    pages: int
