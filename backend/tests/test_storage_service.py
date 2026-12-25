import asyncio
import hashlib
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.config import settings
from app.services.storage_service import (
    StorageService,
    StorageUnavailableError,
    StorageUploadError,
    StorageValidationError,
)


class TestStorageService(unittest.TestCase):
    def test_sanitize_filename_prevents_path_traversal(self):
        self.assertEqual(StorageService.sanitize_filename("../../etc/passwd.pdf"), "passwd.pdf")
        self.assertEqual(StorageService.sanitize_filename("my report (v2).pdf"), "my_report__v2_.pdf")

    def test_validate_file_accepts_pdf(self):
        safe_name, file_type = StorageService.validate_file("report.pdf", "application/pdf", 1024)
        self.assertEqual(safe_name, "report.pdf")
        self.assertEqual(file_type, "pdf")

    def test_validate_file_rejects_disallowed_extension(self):
        with self.assertRaises(StorageValidationError) as ctx:
            StorageService.validate_file("malware.exe", "application/octet-stream", 100)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_validate_file_rejects_mismatched_mime(self):
        with self.assertRaises(StorageValidationError) as ctx:
            StorageService.validate_file("report.pdf", "text/html", 100)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_validate_file_rejects_empty_file(self):
        with self.assertRaises(StorageValidationError) as ctx:
            StorageService.validate_file("empty.pdf", "application/pdf", 0)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_validate_file_rejects_oversized_file(self):
        with patch.object(settings, "MAX_EVIDENCE_FILE_SIZE_BYTES", 50):
            with self.assertRaises(StorageValidationError) as ctx:
                StorageService.validate_file("big.pdf", "application/pdf", 100)
            self.assertEqual(ctx.exception.status_code, 413)

    def test_compute_sha256_matches_hashlib(self):
        data = b"taskflow evidence bytes"
        self.assertEqual(StorageService.compute_sha256(data), hashlib.sha256(data).hexdigest())

    def test_build_storage_path_is_org_task_evidence_scoped(self):
        path = StorageService.build_storage_path("org-1", "task-2", "ev-3", "spec.pdf")
        parts = path.split("/")
        self.assertEqual(parts[:3], ["org-1", "task-2", "ev-3"])
        self.assertTrue(parts[3].endswith("_spec.pdf"))

    def test_upload_raises_when_supabase_unconfigured(self):
        with patch.object(settings, "SUPABASE_URL", None), patch.object(
            settings, "SUPABASE_SERVICE_ROLE_KEY", None
        ), patch.object(settings, "SUPABASE_KEY", None):
            with self.assertRaises(StorageUnavailableError):
                asyncio.run(
                    StorageService.upload_private_file(
                        file_bytes=b"%PDF-1.4",
                        filename="doc.pdf",
                        content_type="application/pdf",
                        organization_id="org-1",
                        task_id="task-1",
                        evidence_id="ev-1",
                    )
                )

    def test_upload_raises_on_provider_error_never_returns_fake_url(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 500

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        with patch.object(settings, "SUPABASE_URL", "https://example.supabase.co"), patch.object(
            settings, "SUPABASE_SERVICE_ROLE_KEY", "service-key"
        ), patch("app.services.storage_service.httpx.AsyncClient", return_value=mock_client):
            with self.assertRaises(StorageUploadError):
                asyncio.run(
                    StorageService.upload_private_file(
                        file_bytes=b"%PDF-1.4",
                        filename="doc.pdf",
                        content_type="application/pdf",
                        organization_id="org-1",
                        task_id="task-1",
                        evidence_id="ev-1",
                    )
                )

    def test_create_signed_download_url_success(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"signedURL": "/object/sign/taskflow-evidence/a/b.pdf?token=abc"}

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        with patch.object(settings, "SUPABASE_URL", "https://example.supabase.co"), patch.object(
            settings, "SUPABASE_SERVICE_ROLE_KEY", "service-key"
        ), patch("app.services.storage_service.httpx.AsyncClient", return_value=mock_client):
            result = asyncio.run(StorageService.create_signed_download_url("a/b.pdf", expires_in=120))
            self.assertEqual(
                result["signed_url"],
                "https://example.supabase.co/storage/v1/object/sign/taskflow-evidence/a/b.pdf?token=abc",
            )
            self.assertEqual(result["expires_in_seconds"], 120)


if __name__ == "__main__":
    unittest.main()
