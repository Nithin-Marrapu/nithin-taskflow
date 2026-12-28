"""Notification endpoints: the data behind the 🔔 bell. Everyone sees only their own."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.collaboration import NotificationList, NotificationOut
from app.services import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationList)
def my_notifications(db: DbSession, user: CurrentUser):
    """Your latest notifications and unread count (due-date reminders are added here)."""
    items, unread = NotificationService(db).list_for(user)
    return NotificationList(items=items, unread_count=unread)


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, db: DbSession, user: CurrentUser):
    """Mark one notification as read."""
    return NotificationService(db).mark_read(notification_id, user)


@router.post("/read-all")
def mark_all_read(db: DbSession, user: CurrentUser) -> dict:
    """Mark every notification as read."""
    return {"marked_read": NotificationService(db).mark_all_read(user)}
