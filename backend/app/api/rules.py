"""
Rule management routes — /api/v1/rules
"""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.core.permissions import UserRole, require_roles
from backend.app.models.user import User
from backend.app.rules.rule_loader import load_all_rules

router = APIRouter(prefix="/rules", tags=["Rules"])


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
