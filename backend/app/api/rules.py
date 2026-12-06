"""
Rule management routes — /api/v1/rules
"""
from datetime import date
from pathlib import Path
import re
import uuid
from typing import Any, Dict, List, Optional

import yaml
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.user import User
from backend.app.rules.rule_loader import _DEFAULT_RULES_DIR, load_all_rules
from backend.app.services.audit_service import AuditService

router = APIRouter(prefix="/rules", tags=["Rules"])

_SAFE_RULE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class RuleDraftPayload(BaseModel):
    rule_number: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    category: str = "food"
    effective_date: Optional[str] = None
    source: Optional[str] = None


class RuleUpdatePayload(BaseModel):
    rule_number: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    effective_date: Optional[str] = None
    source: Optional[str] = None


def _parse_categories(category: str) -> List[str]:
    cats = [c.strip() for c in category.split(",") if c.strip()]
    return cats or ["food"]


def _find_rule_file(rule_id: str) -> tuple[Path, Dict[str, Any]]:
    """Locate a YAML rule file by its internal rule id."""
    if not _SAFE_RULE_ID_RE.match(rule_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    if _DEFAULT_RULES_DIR.exists():
        for yaml_file in sorted(_DEFAULT_RULES_DIR.glob("*.yaml")):
            try:
                with open(yaml_file, encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if isinstance(data, dict) and data.get("id") == rule_id:
                    return yaml_file, data
            except (yaml.YAMLError, OSError):
                continue

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")


def _write_rule_file(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _to_rule_record(rule: Dict[str, Any]) -> Dict[str, Any]:
    cats = rule.get("category") or []
    cat_str = ", ".join(cats) if isinstance(cats, list) else str(cats)
    source_obj = rule.get("source") or {}
    source_name = source_obj.get("name", "") if isinstance(source_obj, dict) else str(source_obj)
    approval = rule.get("approval") or {}
    approval_status = (
        str(approval.get("status", "approved")).upper()
        if isinstance(approval, dict)
        else "APPROVED"
    )
    versions = rule.get("versions") or []
    history = [
        {
            "version": str(v.get("version", "1.0")),
            "updated_at": str(v.get("effective_from", "")),
            "change_summary": v.get("description") or "Versioned rule definition",
        }
        for v in versions
        if isinstance(v, dict)
    ]
    return {
        "rule_id": rule.get("id", ""),
        "rule_number": str(rule.get("rule_number", "")),
        "description": rule.get("description", ""),
        "category": cat_str or "food",
        "version": str(rule.get("version", "1.0")),
        "effective_date": str(rule.get("effective_from", "")),
        "source": source_name,
        "approval_status": approval_status,
        "history": history,
    }


@router.get("")
@router.get("/", include_in_schema=False)
def list_rules(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
) -> List[Dict[str, Any]]:
    """List configured Legal Metrology YAML rules."""
    return [_to_rule_record(r) for r in load_all_rules()]


@router.get("/{rule_id}")
def get_rule(
    rule_id: str,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
) -> Dict[str, Any]:
    """Get a single rule by ID."""
    for rule in load_all_rules():
        if rule.get("id") == rule_id:
            return _to_rule_record(rule)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")


@router.post("", status_code=status.HTTP_201_CREATED)
@router.post("/", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_rule_draft(
    payload: RuleDraftPayload,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new pending rule draft YAML file (admin only)."""
    rule_id = f"LM-DRAFT-{uuid.uuid4().hex[:6].upper()}"
    rule_data: Dict[str, Any] = {
        "id": rule_id,
        "rule_number": payload.rule_number.strip(),
        "description": payload.description.strip(),
        "category": _parse_categories(payload.category),
        "effective_from": payload.effective_date or date.today().isoformat(),
        "effective_to": None,
        "source": {
            "name": (payload.source or "Legal Metrology (Packaged Commodities) Rules").strip(),
            "url": "",
        },
        "approval": {
            "status": "pending",
            "approved_by": None,
        },
        "version": "1.0",
    }
    target_path = _DEFAULT_RULES_DIR / f"{rule_id}.yaml"
    _write_rule_file(target_path, rule_data)
    AuditService(db).log(
        action="rule.created",
        user_id=current_user.id,
        resource_type="rule",
        resource_id=rule_id,
        details={"rule_number": rule_data["rule_number"]},
        ip_address=_get_client_ip(request),
    )
    db.commit()
    return _to_rule_record(rule_data)


@router.put("/{rule_id}")
def update_rule(
    rule_id: str,
    payload: RuleUpdatePayload,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Update editable metadata on an existing rule YAML file (admin only)."""
    rule_path, rule_data = _find_rule_file(rule_id)

    if payload.rule_number is not None and payload.rule_number.strip():
        rule_data["rule_number"] = payload.rule_number.strip()
    if payload.description is not None and payload.description.strip():
        rule_data["description"] = payload.description.strip()
    if payload.category is not None:
        rule_data["category"] = _parse_categories(payload.category)
    if payload.effective_date is not None:
        rule_data["effective_from"] = payload.effective_date.strip() or rule_data.get("effective_from", "")
    if payload.source is not None:
        existing_source = rule_data.get("source")
        if isinstance(existing_source, dict):
            existing_source["name"] = payload.source.strip()
        else:
            rule_data["source"] = {"name": payload.source.strip(), "url": ""}

    _write_rule_file(rule_path, rule_data)
    AuditService(db).log(
        action="rule.updated",
        user_id=current_user.id,
        resource_type="rule",
        resource_id=rule_id,
        details={"updated_fields": [k for k, v in payload.model_dump().items() if v is not None]},
        ip_address=_get_client_ip(request),
    )
    db.commit()
    return _to_rule_record(rule_data)


@router.post("/{rule_id}/approve")
def approve_rule(
    rule_id: str,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Approve a pending rule YAML file so it is active in compliance checks (admin only)."""
    rule_path, rule_data = _find_rule_file(rule_id)
    approval = rule_data.get("approval")
    if not isinstance(approval, dict):
        approval = {}
    approval["status"] = "approved"
    approval["approved_by"] = current_user.email
    rule_data["approval"] = approval

    _write_rule_file(rule_path, rule_data)
    AuditService(db).log(
        action="rule.approved",
        user_id=current_user.id,
        resource_type="rule",
        resource_id=rule_id,
        details={"approved_by": current_user.email},
        ip_address=_get_client_ip(request),
    )
    db.commit()
    return _to_rule_record(rule_data)
