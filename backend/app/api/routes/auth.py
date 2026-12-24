"""Login and "who am I" endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUser, DbSession
from app.schemas.auth import TokenResponse
from app.schemas.user import UserOut
from app.services import UserService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(db: DbSession, form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> TokenResponse:
    """
    Log in with email and password (sent as form fields `username` and `password`).
    Returns a JWT to send as `Authorization: Bearer <token>` on later requests.
    """
    token, user = UserService(db).authenticate(form.username, form.password)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def read_current_user(user: CurrentUser) -> UserOut:
    """Return the logged-in user (the frontend uses this to choose the admin or employee panel)."""
    return UserOut.model_validate(user)
