import tempfile
from pathlib import Path
from uuid import UUID

from werkzeug.utils import secure_filename


UPLOAD_FOLDER = tempfile.gettempdir()
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "gif", "webp", "svg", "xlsx"}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload_to_temp(file_storage) -> Path:
    filename = secure_filename(file_storage.filename)
    temp_path = Path(UPLOAD_FOLDER) / filename
    file_storage.save(str(temp_path))
    return temp_path


def cleanup_file(path: Path) -> None:
    try:
        if path and path.exists():
            path.unlink()
    except Exception:
        # best-effort cleanup
        pass


def is_valid_uuid(value: str) -> bool:
    """Check if a string is a valid UUID."""
    try:
        UUID(value)
        return True
    except (ValueError, TypeError):
        return False

