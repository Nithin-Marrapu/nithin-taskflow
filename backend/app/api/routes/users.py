"""Employee management endpoints (admin only)."""

from fastapi import APIRouter, status

from app.api.deps import AdminUser, DbSession
from app.models import UserRole
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services import UserService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=list[UserOut])
def list_users(db: DbSession, _admin: AdminUser, role: UserRole | None = None, active_only: bool = False):
    """List people. Use `?role=employee&active_only=true` to fill the 'Assign to' dropdown."""
    return UserService(db).list_users(role=role, active_only=active_only)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, db: DbSession, _admin: AdminUser):
    """Add an employee (or another admin)."""
    return UserService(db).create(data)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: DbSession, _admin: AdminUser):
    """One person's details."""
    return UserService(db).get(user_id)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, db: DbSession, admin: AdminUser):
    """Edit a person's details, role, password or active status."""
    return UserService(db).update(user_id, data, actor=admin)


@router.delete("/{user_id}", response_model=UserOut)
def deactivate_user(user_id: int, db: DbSession, admin: AdminUser):
    """Deactivate a person (they can't log in, but their task history is kept)."""
    return UserService(db).deactivate(user_id, actor=admin)
