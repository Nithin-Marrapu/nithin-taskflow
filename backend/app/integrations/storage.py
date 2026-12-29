"""
File storage for attachments.

`LocalFileStorage` keeps files in a folder on the server (UPLOAD_DIR, default
`uploads/`, a Docker volume in production). Every file gets a random name (the
storage key), so nothing a user types ends up in a file path.

The rest of the app only uses `save`, `path` and `delete`, so the folder can
later be swapped for object storage (e.g. Nutanix Objects or S3) by writing a
class with the same three methods. Same idea as PrismClient / DemoPrism.
"""

import logging
import secrets
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger("taskflow.storage")


class LocalFileStorage:
    """Stores each file as <root>/<first 2 chars of key>/<key>."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    @staticmethod
    def new_key() -> str:
        """A random, unguessable file name (32 hex characters)."""
        return secrets.token_hex(16)

    def save(self, key: str, data: bytes) -> None:
        """Write the file. Sub-folders keep any one folder from getting huge."""
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def path(self, key: str) -> Path:
        """Where a stored file lives. Refuses anything that isn't a plain storage key."""
        if not key.isalnum():
            raise ValueError("invalid storage key")
        return self.root / key[:2] / key

    def delete(self, key: str) -> None:
        """Remove a file. A file that is already gone is not an error."""
        try:
            self.path(key).unlink(missing_ok=True)
        except OSError:  # pragma: no cover - logged, never breaks the request
            logger.warning("Could not delete stored file %s", key)


def get_storage() -> LocalFileStorage:
    """The storage the app uses (read from settings each time, so tests can point it elsewhere)."""
    return LocalFileStorage(get_settings().upload_dir)
