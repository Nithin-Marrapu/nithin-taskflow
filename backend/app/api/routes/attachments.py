"""
Attachment endpoints: upload, list, preview/download and delete files on projects and tasks.

Uploads are multipart form data with one field called `file`.
"""

from typing import Annotated

from fastapi import APIRouter, File, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, NotFoundError
from app.integrations.storage import get_storage
from app.schemas.attachment import AttachmentOut
from app.services.attachment_service import AttachmentService

router = APIRouter(tags=["Attachments"])

UploadedFile = Annotated[UploadFile, File(description="PNG, JPG, GIF, WebP or PDF, up to MAX_UPLOAD_MB")]


def read_upload(file: UploadFile) -> bytes:
    """Read the upload, but stop just past the size limit so a huge file can't fill the memory."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise BusinessRuleError(f"Files can be at most {get_settings().max_upload_mb} MB")
    return data


# ------------------------------------ Tasks ------------------------------------
@router.get("/tasks/{task_id}/attachments", response_model=list[AttachmentOut])
def list_task_attachments(task_id: int, db: DbSession, user: CurrentUser):
    """Files attached to a task, newest first."""
    service = AttachmentService(db)
    return [service.to_out(a) for a in service.list_for_task(task_id, user)]


@router.post("/tasks/{task_id}/attachments", response_model=AttachmentOut, status_code=status.HTTP_201_CREATED)
def upload_task_attachment(task_id: int, file: UploadedFile, db: DbSession, user: CurrentUser):
    """Attach a file to a task (admins, or the employee it is assigned to)."""
    service = AttachmentService(db)
    return service.to_out(service.upload_to_task(task_id, file.filename, read_upload(file), user))


# ----------------------------------- Projects ----------------------------------
@router.get("/projects/{project_id}/attachments", response_model=list[AttachmentOut])
def list_project_attachments(project_id: int, db: DbSession, user: CurrentUser):
    """Files attached to the project itself, newest first."""
    service = AttachmentService(db)
    return [service.to_out(a) for a in service.list_for_project(project_id, user)]


@router.post("/projects/{project_id}/attachments", response_model=AttachmentOut, status_code=status.HTTP_201_CREATED)
def upload_project_attachment(project_id: int, file: UploadedFile, db: DbSession, user: CurrentUser):
    """Attach a file to a project (admins and project members)."""
    service = AttachmentService(db)
    return service.to_out(service.upload_to_project(project_id, file.filename, read_upload(file), user))


# ------------------------------ Download and delete -----------------------------
@router.get("/attachments/{attachment_id}/download", response_class=FileResponse)
def download_attachment(
    attachment_id: int,
    db: DbSession,
    user: CurrentUser,
    inline: Annotated[bool, Query(description="true = show in the browser (images and PDFs)")] = False,
):
    """The file itself. With `inline=true`, images and PDFs open in the browser (preview)."""
    attachment = AttachmentService(db).get_for_download(attachment_id, user)
    path = get_storage().path(attachment.storage_key)
    if not path.exists():
        raise NotFoundError("The file is missing from storage")
    show_inline = inline and attachment.is_previewable
    return FileResponse(
        path,
        media_type=attachment.content_type,
        filename=attachment.original_name,
        content_disposition_type="inline" if show_inline else "attachment",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300"},
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(attachment_id: int, db: DbSession, user: CurrentUser) -> None:
    """Delete a file (admins, or whoever uploaded it)."""
    AttachmentService(db).delete(attachment_id, user)
