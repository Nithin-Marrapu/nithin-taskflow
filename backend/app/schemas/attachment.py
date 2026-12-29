"""Response shape for attachments (uploads come in as multipart form data, not JSON)."""

from datetime import datetime

from app.schemas.common import ApiModel
from app.schemas.user import UserBrief


class AttachmentOut(ApiModel):
    """An uploaded file's details. The file itself is fetched from `download_url`."""

    id: int
    project_id: int | None
    task_id: int | None
    original_name: str
    content_type: str
    size_bytes: int
    is_previewable: bool  # images and PDFs can be shown in the browser
    uploaded_by: UserBrief | None
    created_at: datetime
    download_url: str = ""  # add ?inline=true to open it in the browser instead of downloading
