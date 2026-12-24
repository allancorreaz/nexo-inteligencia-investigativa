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
            metadata={"record": {"public_record": "ARCHIVE-1"}},
        )
        self.key = archive_evidence_payload(self.evidence, self.payload)
        self.user = get_user_model().objects.create_user(username="archive-reader", password="test-pass")

    def tearDown(self):
        self.tempdir.cleanup()

    def test_download_requires_authentication(self):
        response = APIClient().get(f"/api/evidence/{self.evidence.pk}/download/")
        self.assertEqual(response.status_code, 401)

    def test_download_metadata_only_returns_recovery_info(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get(f"/api/evidence/{self.evidence.pk}/download/")
        self.assertEqual(response.status_code, 410)
        self.assertEqual(response.json()["sha256"], self.evidence.sha256)

    @override_settings(NEXO_EVIDENCE_PAYLOAD_MODE="postgres")
    def test_download_rejects_tampered_database_payload(self):
        archive_evidence_payload(self.evidence, self.payload)
        self.evidence.refresh_from_db()
        self.evidence.metadata = {"_archive_payload": {"public_record": "TAMPERED"}}
        self.evidence.save(update_fields=["metadata"])
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get(f"/api/evidence/{self.evidence.pk}/download/")
        self.assertEqual(response.status_code, 409)
