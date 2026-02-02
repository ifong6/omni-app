import tempfile
import uuid
from pathlib import Path

from werkzeug.utils import secure_filename


UPLOAD_FOLDER = tempfile.gettempdir()
ALLOWED_EXTENSIONS = {"pdf"}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload_to_temp(file_storage) -> Path:
    filename = secure_filename(file_storage.filename)
    if not filename or "." not in filename:
        ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else "pdf"
        filename = f"{uuid.uuid4().hex}.{ext}"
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

