"""
Authentication routes — /api/v1/auth
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
)
from backend.app.core.permissions import UserRole, require_roles
from backend.app.database.session import get_db
from backend.app.models.user import User
from backend.app.schemas.user import (
    RegisterResponse,
    TokenResponse,
    UserAuthInfo,
    UserCreate,
    UserResponse,
    UserUpdate,
)
from backend.app.services.audit_service import AuditService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _to_user_auth_info(user: User) -> UserAuthInfo:
    role_val = user.role if isinstance(user.role, UserRole) else UserRole(user.role)
    return UserAuthInfo(
        id=user.id,
        name=user.full_name or user.email.split("@")[0],
        email=user.email,
        role=role_val,
    )


async def _extract_login_credentials(request: Request) -> tuple[Optional[str], Optional[str]]:
    """Support both JSON ({email, password}) and OAuth2 form ({username, password})."""
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            body = await request.json()
        except Exception:
            body = {}
        if isinstance(body, dict):
            email = body.get("email") or body.get("username")
            password = body.get("password")
            return (str(email).strip() if email else None, str(password) if password is not None else None)
        return None, None

    form = await request.form()
    username = form.get("username") or form.get("email")
    password = form.get("password")
    return (
        str(username).strip() if username else None,
        str(password) if password is not None else None,
    )


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    """Register a new user account."""
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )
    display_name = payload.full_name or payload.name or payload.email.split("@")[0]
    user = User(
        id=str(uuid.uuid4()),
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=display_name,
        role=UserRole.PUBLIC,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    AuditService(db).log(
        action="user.registered",
        user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    db.commit()

    access_token = create_access_token(
        subject=user.id,
        extra_claims={"role": user.role.value if isinstance(user.role, UserRole) else str(user.role), "email": user.email},
    )
    refresh_token = create_refresh_token(subject=user.id)

    return RegisterResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_to_user_auth_info(user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    db: Session = Depends(get_db),
):
    """Login with email/password (JSON or OAuth2 form) and receive JWT tokens."""
    email, password = await _extract_login_credentials(request)
    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Email and password are required",
        )

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated",
        )

    role_str = user.role.value if isinstance(user.role, UserRole) else str(user.role)
    access_token = create_access_token(
        subject=user.id,
        extra_claims={"role": role_str, "email": user.email},
    )
    refresh_token = create_refresh_token(subject=user.id)

    AuditService(db).log(
        action="user.login",
        user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_to_user_auth_info(user),
    )


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
):
    """Get the authenticated user's profile."""
    return current_user


@router.put("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdate,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.PUBLIC)),
    db: Session = Depends(get_db),
):
    """Update the authenticated user's profile."""
    if payload.email and payload.email != current_user.email:
        if db.query(User).filter(User.email == payload.email).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already in use",
            )
        current_user.email = payload.email
    if payload.full_name is not None:
        current_user.full_name = payload.full_name

    db.commit()
    db.refresh(current_user)

    AuditService(db).log(
        action="user.profile_updated",
        user_id=current_user.id,
        resource_type="user",
        resource_id=current_user.id,
        ip_address=_get_client_ip(request),
    )
    db.commit()
    return current_user
