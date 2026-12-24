import hashlib
import tempfile

from django.core.files.storage import FileSystemStorage
from django.test import TestCase

from .evidence_storage import archive_evidence_payload, canonical_json_bytes
from .models import Evidence, Source
from django.utils import timezone


class EvidenceArchiveTests(TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.storage = FileSystemStorage(location=self.tempdir.name)
        self.source = Source.objects.create(name="Arquivo de teste")
        self.payload = {"nome": "Registro público", "valor": 123}
        self.raw = canonical_json_bytes(self.payload)
        self.evidence = Evidence.objects.create(
            source=self.source,
            collected_at=timezone.now(),
            sha256=hashlib.sha256(self.raw).hexdigest(),
            mime_type="application/json",
            byte_size=len(self.raw),
            metadata={"record": self.payload},
        )

    def tearDown(self):
        self.tempdir.cleanup()

    def test_default_archive_is_metadata_only(self):
        key = archive_evidence_payload(self.evidence, self.raw)
        self.evidence.refresh_from_db()
        self.assertEqual(key, f"source:{self.evidence.sha256}")
        self.assertEqual(self.evidence.metadata["_archive"]["backend"], "source-reproducible")
        self.assertNotIn("record", self.evidence.metadata)
        self.assertEqual(self.evidence.byte_size, len(self.raw))

    def test_explicit_storage_archives_content_at_content_addressed_key(self):
        key = archive_evidence_payload(self.evidence, self.raw, storage=self.storage)
        self.assertTrue(self.storage.exists(key))
        import gzip
        with self.storage.open(key, "rb") as archived:
            self.assertEqual(gzip.decompress(archived.read()), self.raw)
        self.evidence.refresh_from_db()
        self.assertEqual(self.evidence.storage_key, key)
        self.assertEqual(self.evidence.sha256, hashlib.sha256(self.raw).hexdigest())

    def test_repeated_archive_is_idempotent(self):
        first = archive_evidence_payload(self.evidence, self.raw, storage=self.storage)
        second = archive_evidence_payload(self.evidence, self.raw, storage=self.storage)
        self.assertEqual(first, second)

    def test_rejects_payload_that_does_not_match_registered_hash(self):
        with self.assertRaises(ValueError):
            archive_evidence_payload(self.evidence, b'{"alterado":true}', storage=self.storage)
