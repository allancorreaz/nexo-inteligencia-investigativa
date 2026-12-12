import hashlib
import tempfile

from django.core.files.storage import FileSystemStorage
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

from .evidence_storage import archive_evidence_payload, canonical_json_bytes
from .models import Evidence, Source


class EvidenceArchiveDownloadApiTests(TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.storage = FileSystemStorage(location=self.tempdir.name)
        self.source = Source.objects.create(name="Fonte de arquivo")
        self.payload = canonical_json_bytes({"public_record": "ARCHIVE-1"})
        self.evidence = Evidence.objects.create(
            source=self.source,
            collected_at=timezone.now(),
            sha256=hashlib.sha256(self.payload).hexdigest(),
            mime_type="application/json",
            byte_size=len(self.payload),
        )
        self.key = archive_evidence_payload(self.evidence, self.payload, storage=self.storage)
        self.user = get_user_model().objects.create_user(username="archive-reader", password="test-pass")

    def tearDown(self):
        self.tempdir.cleanup()

    def test_download_requires_authentication(self):
        response = APIClient().get(f"/api/evidence/{self.evidence.pk}/download/")
        self.assertEqual(response.status_code, 401)

    def test_download_returns_verified_private_attachment(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        with override_settings(MEDIA_ROOT=self.tempdir.name):
            response = client.get(f"/api/evidence/{self.evidence.pk}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Content-SHA256"], self.evidence.sha256)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(b"".join(response.streaming_content), self.payload)

    def test_download_rejects_tampered_archive(self):
        with self.storage.open(self.key, "wb") as archived:
            archived.write(b'{"tampered":true}')
        client = APIClient()
        client.force_authenticate(user=self.user)
        with override_settings(MEDIA_ROOT=self.tempdir.name):
            response = client.get(f"/api/evidence/{self.evidence.pk}/download/")
        self.assertEqual(response.status_code, 409)
