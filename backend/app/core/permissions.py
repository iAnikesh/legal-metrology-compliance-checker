from enum import Enum
from functools import wraps
from typing import List, Optional
from fastapi import Depends, HTTPException, status

from backend.app.core.security import oauth2_scheme, decode_token
from jose import JWTError


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    INSPECTOR = "INSPECTOR"
    REVIEWER = "REVIEWER"
    PUBLIC = "PUBLIC"


# Role hierarchy: higher index = more privileges
ROLE_HIERARCHY = [
    UserRole.PUBLIC,
    UserRole.INSPECTOR,
    UserRole.REVIEWER,
    UserRole.ADMIN,
]


def role_rank(role: UserRole) -> int:
    try:
        return ROLE_HIERARCHY.index(role)
    except ValueError:
        return -1


def has_role(user_role: UserRole, required_role: UserRole) -> bool:
    """Return True if user_role satisfies required_role or higher."""
    return role_rank(user_role) >= role_rank(required_role)


def has_any_role(user_role: UserRole, required_roles: List[UserRole]) -> bool:
    return any(user_role == r for r in required_roles)


# ---------------------------------------------------------------------------
# FastAPI dependency factories
# ---------------------------------------------------------------------------

def require_roles(*roles: UserRole):
    """
    Dependency factory that enforces role-based access.
    Usage: Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER))
    """
    from backend.app.database.session import get_db
    from backend.app.models.user import User
    from sqlalchemy.orm import Session

    async def checker(
        token: str = Depends(oauth2_scheme),
        db: Session = Depends(get_db),
    ) -> User:
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
        try:
            payload = decode_token(token)
            user_id: str = payload.get("sub")
            if user_id is None:
                raise credentials_exception
        except JWTError:
            raise credentials_exception

        user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
        if user is None:
            raise credentials_exception

        user_role = UserRole(user.role)
        if not any(has_role(user_role, UserRole(r)) for r in roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required: {[r.value for r in roles]}",
            )
        return user

    return checker


def get_current_user():
    """Dependency: returns the authenticated user (any role)."""
    return require_roles(UserRole.PUBLIC)


def get_current_active_user():
    """Dependency: returns the authenticated active user (any role)."""
    return require_roles(UserRole.PUBLIC)
