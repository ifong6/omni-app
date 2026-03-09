import os
import json
import hashlib
import subprocess
import shutil
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union
from pydantic import BaseModel, Field
from fastapi import UploadFile
import httpx

# Fix relative import for running as module vs script
try:
    from ...config.settings import settings
except ImportError:
    pass


class JobArtifacts(BaseModel):
    job_id: str
    pdf_ref: str  # path to stored PDF
    screenshot_ref: str  # path to stored screenshot PNG
    metadata: Dict[str, Any]  # page count, dimensions, source info


class Preprocessor:
    """
    Normalizes any PDF input into stored artifacts.
    Every downstream consumer receives a reference (path/URL), never raw bytes.
    """

    def __init__(self):
        # Lazy-load OneDriveClient to avoid import errors when not needed
        self._onedrive = None

    @property
    def onedrive(self):
        if self._onedrive is None:
            try:
                from util_services.onedrive_client import OneDriveClient
            except ImportError:
                from util_services.onedrive_client import OneDriveClient
            self._onedrive = OneDriveClient()
        return self._onedrive

    async def process(
        self,
        source_type: str,  # "upload" | "path" | "url"
        source_ref: Union[str, UploadFile, bytes],  # the reference or file object
        access_token: Optional[str] = None,  # OAuth token for cloud drives
    ) -> JobArtifacts:
        from ...config.settings import settings

        # Step 1: Resolve input to raw bytes + source metadata
        pdf_bytes, source_meta = await self._resolve_input(
            source_type, source_ref, access_token
        )

        # Step 2: Generate job ID (content-hash for deduplication)
        job_id = hashlib.sha256(pdf_bytes).hexdigest()[:16]
        job_dir = settings.STORAGE_ROOT / job_id

        # Step 2b: Check cache — if job_dir exists, reuse artifacts
        if job_dir.exists() and (job_dir / "meta.json").exists():
            try:
                cached_meta = json.loads((job_dir / "meta.json").read_text())
                pdf_ref = cached_meta.get("pdf_ref", str(job_dir / "source.pdf"))
                return JobArtifacts(
                    job_id=job_id,
                    pdf_ref=pdf_ref,
                    screenshot_ref=str(job_dir / "reference.png"),
                    metadata=cached_meta,
                )
            except Exception:
                pass

        job_dir.mkdir(parents=True, exist_ok=True)

        # Detect if input is an image (PNG/JPEG/etc.) vs PDF
        is_image = source_meta.get("path", source_meta.get("filename", "")).lower().endswith(
            (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff")
        )

        # Step 3: Store the original file
        pdf_path = job_dir / ("source.png" if is_image else "source.pdf")
        pdf_path.write_bytes(pdf_bytes)

        # Step 4: Generate reference screenshot
        screenshot_path = job_dir / "reference.png"
        if is_image:
            # Image input — use directly as the reference screenshot
            if pdf_path != screenshot_path:
                shutil.copy2(str(pdf_path), str(screenshot_path))
        else:
            # PDF input — convert first page to PNG at 300 DPI
            await self._pdf_to_screenshot(pdf_path, screenshot_path, dpi=300)

        # Step 5: Build and store metadata
        metadata = {
            **source_meta,
            "job_id": job_id,
            "pdf_ref": str(pdf_path.absolute()),
            "screenshot_ref": str(screenshot_path.absolute()),
            "file_size_bytes": pdf_path.stat().st_size,
        }
        (job_dir / "meta.json").write_text(json.dumps(metadata, indent=2))

        return JobArtifacts(
            job_id=job_id,
            pdf_ref=str(pdf_path.absolute()),
            screenshot_ref=str(screenshot_path.absolute()),
            metadata=metadata,
        )

    async def _resolve_input(
        self, source_type, source_ref, access_token
    ) -> Tuple[bytes, dict]:
        """Normalize any input type to (raw PDF bytes, source metadata)."""

        if source_type == "upload":
            # FastAPI UploadFile
            if isinstance(source_ref, UploadFile):
                content = await source_ref.read()
                await source_ref.seek(0)
                return content, {"source": "upload", "filename": source_ref.filename}
            elif isinstance(source_ref, bytes):
                # Fallback for direct bytes
                return source_ref, {"source": "upload", "filename": "uploaded.pdf"}

        if source_type == "path":
            path = Path(source_ref)
            if not path.exists():
                raise FileNotFoundError(f"File not found: {path}")
            return path.read_bytes(), {"source": "path", "path": str(path)}

        if source_type == "url":
            async with httpx.AsyncClient() as client:
                resp = await client.get(str(source_ref), follow_redirects=True)
                resp.raise_for_status()
                return resp.content, {"source": "url", "url": str(source_ref)}

        if source_type == "onedrive":
            if not access_token:
                raise ValueError("access_token is required for OneDrive source")
            # source_ref can be an item_id or a download URL
            if source_ref.startswith("http"):
                content = self.onedrive.download(source_ref, access_token)
                return content, {"source": "onedrive", "url": source_ref}
            else:
                content = self.onedrive.download_by_item_id(source_ref, access_token)
                return content, {"source": "onedrive", "item_id": source_ref}

        raise ValueError(f"Unsupported source_type: {source_type}")

    async def _pdf_to_screenshot(
        self, pdf_path: Path, output_path: Path, dpi: int = 300
    ):
        """Convert first page of PDF to PNG screenshot using pdftoppm."""

        prefix = output_path.with_suffix("")  # strips .png

        # -singlefile makes pdftoppm write to prefix.png
        cmd = [
            "pdftoppm",
            "-png",
            "-r",
            str(dpi),
            "-singlefile",
            str(pdf_path),
            str(prefix),
        ]

        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        if not output_path.exists():
            raise RuntimeError(f"pdftoppm failed to create {output_path}")
