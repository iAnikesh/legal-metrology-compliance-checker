"""
Report generation routes — /api/v1/reports
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.api.scans import get_client_ip, require_scan_access
from backend.app.core.config import settings
from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.user import User
from backend.app.reports.service import ReportService

router = APIRouter(prefix="/reports", tags=["Reports"])

_REPORT_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _generate_report_response(
    scan_id: str,
    report_format: str,
    request: Request,
    current_user: User,
    db: Session,
) -> Response:
    """Authorize scan access, build the report bytes, and return an attachment response."""
    require_scan_access(scan_id, current_user, db)
    service = ReportService(db=db, upload_dir=settings.UPLOAD_DIR)
    ip_address = get_client_ip(request)
    try:
        if report_format == "pdf":
            content, filename = service.generate_pdf(
                scan_id=scan_id,
                user_id=current_user.id,
                ip_address=ip_address,
            )
        else:
            content, filename = service.generate_docx(
                scan_id=scan_id,
                user_id=current_user.id,
                ip_address=ip_address,
            )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return Response(
        content=content,
        media_type=_REPORT_MEDIA_TYPES[report_format],
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/{scan_id}/pdf", summary="Generate PDF inspection report")
def download_pdf_report(
    scan_id: str,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and return a PDF Legal Metrology inspection report for a scan."""
    return _generate_report_response(scan_id, "pdf", request, current_user, db)


@router.post("/{scan_id}/docx", summary="Generate DOCX inspection report")
def download_docx_report(
    scan_id: str,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and return an editable DOCX Legal Metrology inspection report for a scan."""
    return _generate_report_response(scan_id, "docx", request, current_user, db)
