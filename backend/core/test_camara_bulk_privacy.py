from django.test import SimpleTestCase

from core.management.commands.coletar_camara_bulk import Command


class ChamberBulkPrivacyTests(SimpleTestCase):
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
        self.assertEqual(sanitized["txtcnpjcpf"], "12345678000190")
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
