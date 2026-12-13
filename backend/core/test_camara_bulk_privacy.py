import hashlib
import json

from django.test import TestCase, SimpleTestCase
from django.utils import timezone

from core.models import Evidence, Source

from core.management.commands.coletar_camara_bulk import Command


class ChamberBulkPrivacyTests(TestCase):
    def test_ceap_sanitizer_keeps_only_company_tax_id(self):
        row = {
            "cpf": "12345678900",
            "txtcnpjcpf": "12.345.678/0001-90",
            "txtfornecedor": "Fornecedor Ltda.",
            "txtpassageiro": "Nome de Passageiro",
            "txttrecho": "RIO-BSB",
            "ideDocumento": "123",
        }
        sanitized = Command.sanitize_ceap_record(row)
        self.assertNotIn("cpf", sanitized)
        self.assertNotIn("txtpassageiro", sanitized)
        self.assertNotIn("txttrecho", sanitized)
        self.assertEqual(sanitized["txtcnpjcpf"], "12.345.678/0001-90")
        self.assertEqual(sanitized["txtfornecedor"], "Fornecedor Ltda.")
        self.assertEqual(sanitized["ideDocumento"], "123")

    def test_ceap_sanitizer_drops_individual_supplier_identity(self):
        row = {
            "txtcnpjcpf": "12345678900",
            "txtfornecedor": "Fornecedor pessoa física",
            "txtpassageiro": "Pessoa",
        }
        sanitized = Command.sanitize_ceap_record(row)
        self.assertEqual(sanitized["txtcnpjcpf"], "")
        self.assertEqual(sanitized["txtfornecedor"], "")
        self.assertNotIn("txtpassageiro", sanitized)

    def test_legacy_evidence_is_redacted_and_rehashed_without_duplicate(self):
        source = Source.objects.create(name="Câmara — CEAP privacy test")
        original = {
            "cpf": "12345678900",
            "txtcnpjcpf": "12345678900",
            "txtfornecedor": "Fornecedor pessoa física",
            "txtpassageiro": "Pessoa",
            "txttrecho": "RIO-BSB",
            "ideDocumento": "456",
        }
        original_bytes = json.dumps(original, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        original_digest = hashlib.sha256(original_bytes).hexdigest()
        evidence = Evidence.objects.create(
            source=source,
            collected_at=timezone.now(),
            sha256=original_digest,
            byte_size=len(original_bytes),
            storage_key=f"postgres-jsonb:{original_digest}",
            metadata={"record": original, "_archive": {"sha256": original_digest}},
        )

        Command.sanitize_existing_ceap_evidence(source)

        evidence.refresh_from_db()
        record = evidence.metadata["record"]
        self.assertNotIn("cpf", record)
        self.assertNotIn("txtpassageiro", record)
        self.assertNotIn("txttrecho", record)
        self.assertEqual(record["txtcnpjcpf"], "")
        self.assertEqual(record["txtfornecedor"], "")
        self.assertEqual(evidence.metadata["redaction"]["source_record_sha256"], original_digest)
        self.assertNotEqual(evidence.sha256, original_digest)
        self.assertEqual(evidence.metadata["_archive"]["sha256"], evidence.sha256)
        self.assertEqual(Evidence.objects.filter(source=source).count(), 1)

    def test_legacy_raw_evidence_merges_into_existing_sanitized_duplicate(self):
        source = Source.objects.create(name="Câmara — CEAP deduplication test")
        original = {
            "cpf": "12345678900",
            "txtcnpjcpf": "12345678900",
            "txtfornecedor": "Fornecedor pessoa física",
            "txtpassageiro": "Pessoa",
            "txttrecho": "RIO-BSB",
            "ideDocumento": "789",
        }
        original_bytes = json.dumps(original, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        original_digest = hashlib.sha256(original_bytes).hexdigest()
        sanitized = Command.sanitize_ceap_record(dict(original))
        sanitized.pop("_nexo_redacted_fields", None)
        sanitized.pop("_nexo_source_record_sha256", None)
        sanitized_bytes = json.dumps(sanitized, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        sanitized_digest = hashlib.sha256(sanitized_bytes).hexdigest()
        duplicate = Evidence.objects.create(
            source=source,
            collected_at=timezone.now(),
            sha256=sanitized_digest,
            byte_size=len(sanitized_bytes),
            storage_key=f"postgres-jsonb:{sanitized_digest}",
            metadata={"record": sanitized, "_archive": {"sha256": sanitized_digest}},
        )
        Evidence.objects.create(
            source=source,
            collected_at=timezone.now(),
            sha256=original_digest,
            byte_size=len(original_bytes),
            storage_key=f"postgres-jsonb:{original_digest}",
            metadata={"record": original, "_archive": {"sha256": original_digest}},
        )

        Command.sanitize_existing_ceap_evidence(source)

        self.assertEqual(Evidence.objects.filter(source=source).count(), 1)
        duplicate.refresh_from_db()
        self.assertEqual(duplicate.sha256, sanitized_digest)
        self.assertEqual(duplicate.metadata["redaction"]["source_record_sha256"], original_digest)

    def test_empty_personal_fields_do_not_change_non_sensitive_record(self):
        row = {
            "cpf": "",
            "txtpassageiro": "",
            "txttrecho": "",
            "txtcnpjcpf": "12.345.678/0001-90",
            "txtfornecedor": "Fornecedor PJ Ltda.",
            "ideDocumento": "999",
        }
        sanitized = Command.sanitize_ceap_record(dict(row))
        self.assertEqual(sanitized, row)
        self.assertNotIn("_nexo_redacted_fields", sanitized)
        self.assertNotIn("_nexo_source_record_sha256", sanitized)
