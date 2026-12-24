"""Request and response shapes for users (admins and employees)."""

from datetime import datetime

from pydantic import EmailStr, Field

from app.models.base import UserRole
from app.schemas.common import ApiModel


class UserCreate(ApiModel):
    """What an admin sends to add a new person."""

    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72, description="At least 8 characters")
    role: UserRole = UserRole.EMPLOYEE
    job_title: str | None = Field(default=None, max_length=100)


class UserUpdate(ApiModel):
    """Fields an admin may change. Anything left out stays as it is."""

    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=72)
    role: UserRole | None = None
    job_title: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class UserBrief(ApiModel):
    """Small version of a user, embedded inside tasks."""

    id: int
    full_name: str
    email: EmailStr


class UserOut(ApiModel):
    """Full user details returned by the API (never includes the password)."""

    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    job_title: str | None
    is_active: bool
    created_at: datetime
