"""Employee management endpoints (admin only)."""

from fastapi import APIRouter, Query, status

from app.api.deps import AdminUser, DbSession
from app.models import UserRole
from app.schemas.suggestion import AssigneeSuggestion
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services import UserService
from app.services.suggestion_service import SuggestionService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=list[UserOut])
def list_users(db: DbSession, _admin: AdminUser, role: UserRole | None = None, active_only: bool = False):
    """List people. Use `?role=employee&active_only=true` to fill the 'Assign to' dropdown."""
    return UserService(db).list_users(role=role, active_only=active_only)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(data: UserCreate, db: DbSession, admin: AdminUser):
    """Add an employee (or another admin)."""
    return UserService(db).create(data, actor=admin)


@router.get("/suggest-assignee", response_model=list[AssigneeSuggestion])
def suggest_assignee(
    db: DbSession,
    _admin: AdminUser,
    title: str = Query(..., min_length=3, max_length=200),
    project_id: int | None = None,
):
    """Who should get this task? The top 3 people, best first, with the reasons (similar work, job title, load)."""
    return SuggestionService(db).suggest_assignees(title, project_id)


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
