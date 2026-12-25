import hashlib
import os
import re
import uuid
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings


class StorageError(Exception):
    """Base error for evidence storage operations."""


class StorageValidationError(StorageError):
    """Raised when a file fails type, size, or filename validation."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class StorageUnavailableError(StorageError):
    """Raised when private cloud storage is not configured."""


class StorageUploadError(StorageError):
    """Raised when uploading, signing, or deleting from cloud storage fails."""


ALLOWED_EVIDENCE_TYPES: Dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/octet-stream",
    },
    ".csv": {"text/csv", "application/csv", "text/plain"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
}


class StorageService:
    """
    Private Supabase Storage adapter for deliverable evidence.
    Never silently creates fake placeholder URLs on missing config or failure.
    """

    @classmethod
    def is_supabase_enabled(cls) -> bool:
        return bool(settings.SUPABASE_URL and settings.supabase_backend_key)

    @staticmethod
    def _headers(content_type: Optional[str] = None) -> Dict[str, str]:
        key = settings.supabase_backend_key or ""
        headers = {
            "Authorization": f"Bearer {key}",
            "apikey": key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    @staticmethod
    def sanitize_filename(filename: str) -> str:
        base = os.path.basename(filename or "").strip()
        if not base or base in (".", ".."):
            raise StorageValidationError("Invalid filename.")
        cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
        cleaned = cleaned.strip("._") or "evidence_file"
        return cleaned[:160]

    @classmethod
    def validate_file(cls, filename: str, content_type: Optional[str], size_bytes: int) -> tuple[str, str]:
        safe_name = cls.sanitize_filename(filename)
        _, ext = os.path.splitext(safe_name.lower())

        if ext not in ALLOWED_EVIDENCE_TYPES:
            allowed = ", ".join(sorted(ALLOWED_EVIDENCE_TYPES.keys()))
            raise StorageValidationError(
                f"Unsupported file extension '{ext or 'none'}'. Allowed: {allowed}.",
                status_code=400,
            )

        normalized_mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
        if normalized_mime not in ALLOWED_EVIDENCE_TYPES[ext]:
            raise StorageValidationError(
                f"MIME type '{normalized_mime}' is not allowed for '{ext}' files.",
                status_code=400,
            )

        if size_bytes <= 0:
            raise StorageValidationError("Uploaded file is empty.", status_code=400)

        if size_bytes > settings.MAX_EVIDENCE_FILE_SIZE_BYTES:
            max_mb = round(settings.MAX_EVIDENCE_FILE_SIZE_BYTES / (1024 * 1024), 1)
            raise StorageValidationError(
                f"File exceeds maximum allowed size of {max_mb} MB.",
                status_code=413,
            )

        return safe_name, ext.lstrip(".")

    @staticmethod
    def compute_sha256(file_bytes: bytes) -> str:
        return hashlib.sha256(file_bytes).hexdigest()

    @classmethod
    def build_storage_path(
        cls,
        organization_id: Optional[str],
        task_id: str,
        evidence_id: str,
        filename: str,
    ) -> str:
        org_segment = re.sub(r"[^A-Za-z0-9_-]", "_", organization_id or "default")
        task_segment = re.sub(r"[^A-Za-z0-9_-]", "_", task_id)
        ev_segment = re.sub(r"[^A-Za-z0-9_-]", "_", evidence_id)
        safe_name = cls.sanitize_filename(filename)
        unique_prefix = uuid.uuid4().hex[:12]
        return f"{org_segment}/{task_segment}/{ev_segment}/{unique_prefix}_{safe_name}"

    @classmethod
    async def upload_private_file(
        cls,
        file_bytes: bytes,
        filename: str,
        content_type: str,
        organization_id: Optional[str],
        task_id: str,
        evidence_id: str,
    ) -> Dict[str, Any]:
        """
        Validates, hashes, and uploads a file to the private Supabase Storage bucket.
        Raises StorageValidationError, StorageUnavailableError, or StorageUploadError.
        """
        safe_name, file_type = cls.validate_file(filename, content_type, len(file_bytes))
        sha256_hash = cls.compute_sha256(file_bytes)
        storage_path = cls.build_storage_path(organization_id, task_id, evidence_id, safe_name)

        if not cls.is_supabase_enabled():
            raise StorageUnavailableError(
                "Private evidence storage is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."
            )

        base_url = settings.SUPABASE_URL.rstrip("/")
        bucket = settings.SUPABASE_STORAGE_BUCKET
        upload_url = f"{base_url}/storage/v1/object/{bucket}/{storage_path}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    upload_url,
                    content=file_bytes,
                    headers={**cls._headers(content_type), "x-upsert": "false"},
                )
        except httpx.HTTPError as exc:
            raise StorageUploadError(f"Evidence upload request failed: {exc}") from exc

        if resp.status_code not in (200, 201):
            raise StorageUploadError(
                f"Evidence upload rejected by storage provider (HTTP {resp.status_code})."
            )

        return {
            "storage_provider": "supabase_private",
            "bucket": bucket,
            "storage_path": storage_path,
            "filename": safe_name,
            "file_type": file_type,
            "file_size_bytes": len(file_bytes),
            "sha256_hash": sha256_hash,
            "content_type": content_type,
        }

    @classmethod
    async def create_signed_download_url(
        cls,
        storage_path: str,
        expires_in: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not cls.is_supabase_enabled():
            raise StorageUnavailableError("Private evidence storage is not configured.")

        ttl = expires_in if expires_in is not None else settings.SIGNED_URL_EXPIRES_SECONDS
        base_url = settings.SUPABASE_URL.rstrip("/")
        bucket = settings.SUPABASE_STORAGE_BUCKET
        sign_url = f"{base_url}/storage/v1/object/sign/{bucket}/{storage_path}"

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    sign_url,
                    json={"expiresIn": ttl},
                    headers=cls._headers("application/json"),
                )
        except httpx.HTTPError as exc:
            raise StorageUploadError(f"Failed to generate signed URL: {exc}") from exc

        if resp.status_code not in (200, 201):
            raise StorageUploadError(
                f"Storage provider failed to sign URL (HTTP {resp.status_code})."
            )

        data = resp.json()
        signed_path = data.get("signedURL") or data.get("signedUrl")
        if not signed_path:
            raise StorageUploadError("Storage provider did not return a signed URL.")

        full_url = signed_path if signed_path.startswith("http") else f"{base_url}/storage/v1{signed_path}"
        return {"signed_url": full_url, "expires_in_seconds": ttl}

    @classmethod
    async def delete_file(cls, storage_path: str) -> None:
        if not cls.is_supabase_enabled():
            raise StorageUnavailableError("Private evidence storage is not configured.")

        base_url = settings.SUPABASE_URL.rstrip("/")
        bucket = settings.SUPABASE_STORAGE_BUCKET
        delete_url = f"{base_url}/storage/v1/object/{bucket}/{storage_path}"

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.delete(delete_url, headers=cls._headers())
        except httpx.HTTPError as exc:
            raise StorageUploadError(f"Failed to delete evidence file: {exc}") from exc

        if resp.status_code not in (200, 204, 404):
            raise StorageUploadError(
                f"Storage provider failed to delete file (HTTP {resp.status_code})."
            )
