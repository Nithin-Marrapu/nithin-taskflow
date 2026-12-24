"""
Reusable FastAPI dependencies.

A dependency is a small function FastAPI runs before the route. Adding
`user: CurrentUser` to a route means "the caller must be logged in", and
`admin: AdminUser` means "the caller must be an admin".
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token
from app.models import User

# Tells FastAPI (and the Swagger "Authorize" button) where to get a token.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(db: DbSession, token: Annotated[str, Depends(oauth2_scheme)]) -> User:
    """Read the JWT from the request, and return the matching active user."""
    user_id = decode_access_token(token)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User not found or deactivated")
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Allow the request only if the logged-in user is an admin."""
    if not user.is_admin:
        raise PermissionDeniedError("Only admins can do this")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
