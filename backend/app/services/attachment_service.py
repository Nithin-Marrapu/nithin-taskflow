"""
Business logic for attachments: upload, list, download, delete.

Rules:
    - Allowed files: PNG, JPEG, GIF, WebP images and PDF documents, up to MAX_UPLOAD_MB.
      The type is checked from the file's first bytes ("magic numbers"), not only its name,
      so a renamed .exe can't pass as a .png. The name's extension must match the content.
    - Who can see files: anyone who can see the project or task (employees: their own tasks).
    - Who can upload: admins anywhere; employees on tasks assigned to them and on projects they belong to.
    - Who can delete: admins, or the person who uploaded the file.
    - Archived projects are read-only: no uploads or deletes, downloads still work.
    - Files are stored under a random name; deleting a task or project removes its files too.
"""

from pathlib import PurePath

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.integrations.storage import get_storage
from app.models import Attachment, Project, Task, TaskActivity, User
from app.schemas.attachment import AttachmentOut
from app.services.audit_service import record_event
from app.services.base import BaseService
from app.services.project_service import ProjectService
from app.services.task_service import TaskService

# content type → (file name extensions allowed for it, test on the first bytes of the file)
ALLOWED_TYPES: dict[str, tuple[set[str], callable]] = {
    "image/png": ({".png"}, lambda head: head.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/jpeg": ({".jpg", ".jpeg"}, lambda head: head.startswith(b"\xff\xd8\xff")),
    "image/gif": ({".gif"}, lambda head: head[:6] in (b"GIF87a", b"GIF89a")),
    "image/webp": ({".webp"}, lambda head: head[:4] == b"RIFF" and head[8:12] == b"WEBP"),
    "application/pdf": ({".pdf"}, lambda head: head.startswith(b"%PDF-")),
}
ALLOWED_HINT = "PNG, JPG, GIF, WebP or PDF"


def detect_type(data: bytes) -> str | None:
    """Return the content type the file's bytes really are, or None if it isn't allowed."""
    head = data[:16]
    for content_type, (_extensions, matches) in ALLOWED_TYPES.items():
        if matches(head):
            return content_type
    return None


def clean_file_name(name: str | None) -> str:
    """Keep only the last part of the name (no folders) and a sensible length."""
    base = PurePath((name or "").replace("\\", "/")).name.strip()
    base = "".join(ch for ch in base if ch.isprintable())
    return base[:255] or "file"


class AttachmentService(BaseService):
    """Upload, list, download and delete files on projects and tasks."""

    # ------------------------------- Uploads ----------------------------------
    def upload_to_task(self, task_id: int, file_name: str | None, data: bytes, actor: User) -> Attachment:
        """Attach a file to a task (admins, or the employee the task is assigned to)."""
        task = TaskService(self.db).get(task_id, actor)  # 404 if the employee can't see it
        ProjectService.ensure_not_archived(task.project)
        attachment = self._store(file_name, data, actor, task_id=task.id)
        self.db.add(
            TaskActivity(
                task_id=task.id,
                actor_id=actor.id,
                action="attached",
                message=f"{actor.full_name} attached {attachment.original_name}",
            )
        )
        summary = f'{actor.full_name} attached "{attachment.original_name}" to task "{task.title}"'
        record_event(self.db, actor, "attachment.uploaded", summary, "task", task.id)
        self.db.commit()
        return self._load(attachment.id)

    def upload_to_project(self, project_id: int, file_name: str | None, data: bytes, actor: User) -> Attachment:
        """Attach a file to a project (admins and members of the project)."""
        project = ProjectService(self.db).get(project_id)
        if not ProjectService(self.db).can_view(project.id, actor):
            raise NotFoundError(f"Project {project_id} not found")
        ProjectService.ensure_not_archived(project)
        attachment = self._store(file_name, data, actor, project_id=project.id)
        summary = f'{actor.full_name} attached "{attachment.original_name}" to project "{project.name}"'
        record_event(self.db, actor, "attachment.uploaded", summary, "project", project.id)
        self.db.commit()
        return self._load(attachment.id)

    # -------------------------------- Reads -----------------------------------
    def list_for_task(self, task_id: int, viewer: User) -> list[Attachment]:
        """Files on a task, newest first."""
        TaskService(self.db).get(task_id, viewer)  # permission check
        return self._list(Attachment.task_id == task_id)

    def list_for_project(self, project_id: int, viewer: User) -> list[Attachment]:
        """Files on the project itself (not its tasks), newest first."""
        ProjectService(self.db).get(project_id)
        if not ProjectService(self.db).can_view(project_id, viewer):
            raise NotFoundError(f"Project {project_id} not found")
        return self._list(Attachment.project_id == project_id)

    def get_for_download(self, attachment_id: int, viewer: User) -> Attachment:
        """One attachment, if the viewer may see what it is attached to."""
        attachment = self._load(attachment_id)
        self._ensure_can_view(attachment, viewer)
        return attachment

    # ------------------------------- Delete -----------------------------------
    def delete(self, attachment_id: int, actor: User) -> None:
        """Delete a file (admins, or whoever uploaded it)."""
        attachment = self._load(attachment_id)
        self._ensure_can_view(attachment, actor)
        if not actor.is_admin and attachment.uploaded_by_id != actor.id:
            raise PermissionDeniedError("Only an admin or the person who uploaded a file can delete it")
        ProjectService.ensure_not_archived(self._project_of(attachment))

        summary = f'{actor.full_name} deleted the file "{attachment.original_name}"'
        target_type, target_id = (
            ("task", attachment.task_id) if attachment.task_id else ("project", attachment.project_id)
        )
        record_event(self.db, actor, "attachment.deleted", summary, target_type, target_id)
        if attachment.task_id:
            self.db.add(
                TaskActivity(
                    task_id=attachment.task_id,
                    actor_id=actor.id,
                    action="attachment_deleted",
                    message=f"{actor.full_name} removed {attachment.original_name}",
                )
            )
        key = attachment.storage_key
        self.db.delete(attachment)
        self.db.commit()
        get_storage().delete(key)  # only after the database change is saved

    def storage_keys_for(self, project_id: int | None = None, task_id: int | None = None) -> list[str]:
        """
        Storage keys of every file that goes away with a project or a task.
        Collected BEFORE deleting, so the files can be removed AFTER the commit.
        """
        if task_id is not None:
            return list(self.db.scalars(select(Attachment.storage_key).where(Attachment.task_id == task_id)))
        task_ids = select(Task.id).where(Task.project_id == project_id)
        query = select(Attachment.storage_key).where(
            (Attachment.project_id == project_id) | (Attachment.task_id.in_(task_ids))
        )
        return list(self.db.scalars(query))

    @staticmethod
    def remove_files(keys: list[str]) -> None:
        """Delete stored files (used after a task or project is deleted)."""
        storage = get_storage()
        for key in keys:
            storage.delete(key)

    # ------------------------------- Helpers ----------------------------------
    @staticmethod
    def to_out(attachment: Attachment) -> AttachmentOut:
        """API shape, including the URL to fetch the file from."""
        out = AttachmentOut.model_validate(attachment)
        out.download_url = f"/api/attachments/{attachment.id}/download"
        return out

    def _store(
        self, file_name: str | None, data: bytes, actor: User, task_id: int | None = None, project_id: int | None = None
    ) -> Attachment:
        """Validate the file, write it to storage and add its database row (not committed yet)."""
        if (task_id is None) == (project_id is None):
            raise ValueError("an attachment belongs to exactly one task or one project")
        name = clean_file_name(file_name)
        if not data:
            raise BusinessRuleError("The file is empty")
        if len(data) > get_settings().max_upload_mb * 1024 * 1024:
            raise BusinessRuleError(f"Files can be at most {get_settings().max_upload_mb} MB")

        content_type = detect_type(data)
        if content_type is None:
            raise BusinessRuleError(f"This file type isn't allowed. Upload a {ALLOWED_HINT} file.")
        extension = PurePath(name).suffix.lower()
        if extension not in ALLOWED_TYPES[content_type][0]:
            raise BusinessRuleError(f"The file name ends in '{extension or 'nothing'}' but the file is {content_type}")

        storage = get_storage()
        key = storage.new_key()
        storage.save(key, data)
        attachment = Attachment(
            task_id=task_id,
            project_id=project_id,
            original_name=name,
            content_type=content_type,
            size_bytes=len(data),
            storage_key=key,
            uploaded_by_id=actor.id,
        )
        self.db.add(attachment)
        try:
            self.db.flush()
        except Exception:
            storage.delete(key)  # don't leave an orphan file if the row can't be saved
            raise
        return attachment

    def _list(self, condition) -> list[Attachment]:
        query = select(Attachment).options(joinedload(Attachment.uploaded_by)).where(condition)
        return list(self.db.scalars(query.order_by(Attachment.created_at.desc(), Attachment.id.desc())))

    def _load(self, attachment_id: int) -> Attachment:
        attachment = self.db.scalar(
            select(Attachment).options(joinedload(Attachment.uploaded_by)).where(Attachment.id == attachment_id)
        )
        if attachment is None:
            raise NotFoundError(f"Attachment {attachment_id} not found")
        return attachment

    def _ensure_can_view(self, attachment: Attachment, viewer: User) -> None:
        """Same rule as the thing it's attached to. Hidden files look like they don't exist (404)."""
        if attachment.task_id is not None:
            try:
                TaskService(self.db).get(attachment.task_id, viewer)
            except NotFoundError:
                raise NotFoundError(f"Attachment {attachment.id} not found") from None
        elif not ProjectService(self.db).can_view(attachment.project_id, viewer):
            raise NotFoundError(f"Attachment {attachment.id} not found")

    def _project_of(self, attachment: Attachment) -> Project:
        if attachment.task_id is not None:
            return self.db.get(Task, attachment.task_id).project
        return self.db.get(Project, attachment.project_id)
