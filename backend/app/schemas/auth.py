"""Shapes for logging in."""

from app.schemas.common import ApiModel
from app.schemas.user import UserOut


class TokenResponse(ApiModel):
    """Returned after a successful login: the JWT plus who is logged in."""

    access_token: str
    token_type: str = "bearer"
    user: UserOut
