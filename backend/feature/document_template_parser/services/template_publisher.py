"""
Template Publisher — saves final JSX locally and optionally uploads to OneDrive.
"""
import json
from pathlib import Path
from typing import Optional, Dict, Any
from ..config.settings import settings

try:
    from backend.util_services.onedrive_client import OneDriveClient
except ImportError:
    from util_services.onedrive_client import OneDriveClient


class TemplatePublisher:
    def __init__(self):
        self._onedrive = None

    @property
    def onedrive(self):
        """Lazy-load OneDriveClient to avoid import errors at module load time."""
        if self._onedrive is None:
            try:
                from backend.util_services.onedrive_client import OneDriveClient
            except ImportError:
                from util_services.onedrive_client import OneDriveClient
            self._onedrive = OneDriveClient()
        return self._onedrive

    def save_local(self, job_id: str, jsx_code: str, metadata: Dict[str, Any] = None, template_jsx: str = None) -> str:
        """
        Save final JSX to local storage.
        Returns absolute path to the saved file.
        """
        job_dir = settings.STORAGE_ROOT / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        output_path = job_dir / "output.jsx"
        output_path.write_text(jsx_code)

        if template_jsx:
            template_path = job_dir / "template.jsx"
            template_path.write_text(template_jsx)

        # Save metadata alongside
        if metadata:
            meta_path = job_dir / "output_meta.json"
            meta_path.write_text(json.dumps(metadata, indent=2, default=str))

        return str(output_path.absolute())

    def publish_to_onedrive(
        self,
        job_id: str,
        jsx_code: str,
        access_token: str,
        folder_path: str = "/templates",
        filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Upload the final template to OneDrive.

        Args:
            job_id: Pipeline job ID
            jsx_code: Final React component code
            access_token: OAuth token for OneDrive
            folder_path: Target folder in OneDrive (default: /templates)
            filename: Custom filename (default: {job_id}_template.jsx)

        Returns:
            dict with OneDrive item info (id, name, webUrl, size)
        """
        if not filename:
            filename = f"{job_id}_template.jsx"

        content = jsx_code.encode("utf-8")

        result = self.onedrive.upload_to_folder(
            folder_path=folder_path,
            filename=filename,
            content=content,
            access_token=access_token,
        )

        return {
            "onedrive_item_id": result["id"],
            "onedrive_name": result["name"],
            "onedrive_url": result["webUrl"],
            "onedrive_size": result["size"],
            "folder_path": folder_path,
        }

    def publish(
        self,
        job_id: str,
        jsx_code: str,
        access_token: Optional[str] = None,
        folder_path: str = "/templates",
        filename: Optional[str] = None,
        metadata: Dict[str, Any] = None,
        template_jsx: str = None,
    ) -> Dict[str, Any]:
        """
        Full publish: save locally + optionally upload to OneDrive.
        Returns combined result.
        """
        # Always save locally
        local_path = self.save_local(job_id, jsx_code, metadata, template_jsx)

        result = {
            "local_path": local_path,
            "published_to_onedrive": False,
        }

        # Upload to OneDrive if token provided
        if access_token:
            # Prefer uploading the templatized version if available
            code_to_upload = template_jsx if template_jsx else jsx_code
            
            onedrive_result = self.publish_to_onedrive(
                job_id=job_id,
                jsx_code=code_to_upload,
                access_token=access_token,
                folder_path=folder_path,
                filename=filename,
            )
            result.update(onedrive_result)
            result["published_to_onedrive"] = True

        return result
