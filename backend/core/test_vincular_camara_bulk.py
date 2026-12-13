import hashlib

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Entity, EntityIdentifier, Evidence, PublicRole, Relationship, Source


class ChamberBulkLinkingTests(TestCase):
    def create_evidence(self, source, external_id, record):
        digest = hashlib.sha256(external_id.encode("utf-8")).hexdigest()
        return Evidence.objects.create(
            source=source,
            external_id=external_id,
            collected_at=timezone.now(),
            sha256=digest,
            metadata={"record": record},
        )


    def test_skips_ambiguous_cnpj_without_arbitrarily_merging_entities(self):
        deputies = Source.objects.create(name="Câmara dos Deputados — Parlamentares e mandatos")
        ceap = Source.objects.create(name="Câmara dos Deputados — Cota Parlamentar")
        self.create_evidence(deputies, "deputy-2002", {
            "id": 2002,
            "nome": "Deputada de Teste",
            "siglaPartido": "XYZ",
            "siglaUf": "RJ",
            "idLegislatura": 57,
        })
        expense_evidence = self.create_evidence(ceap, "expense-ambiguous", {
            "ideCadastro": "2002",
            "txtcnpjcpf": "12345678000190",
            "txtfornecedor": "Empresa Duplicada Ltda.",
        })
        for suffix in ("A", "B"):
            entity = Entity.objects.create(
                entity_type=Entity.Type.COMPANY,
                name="Empresa Duplicada Ltda.",
            )
            EntityIdentifier.objects.create(
                entity=entity,
                identifier_type=EntityIdentifier.Type.CNPJ,
                value="12345678000190",
                issuer=f"Fonte {suffix}",
                source_evidence=expense_evidence,
            )

        call_command("vincular_camara_bulk")

        self.assertEqual(
            Entity.objects.filter(
                entity_type=Entity.Type.COMPANY,
                name="Empresa Duplicada Ltda.",
            ).count(),
            2,
        )
        self.assertFalse(
            Relationship.objects.filter(
                relationship_type="despesa_parlamentar_com",
            ).exists()
        )

    def test_links_deputy_to_company_and_is_idempotent(self):
        deputies = Source.objects.create(name="Câmara dos Deputados — Parlamentares e mandatos")
        ceap = Source.objects.create(name="Câmara dos Deputados — Cota Parlamentar")
        deputy_evidence = self.create_evidence(deputies, "deputy-1001", {
            "id": 1001,
            "nome": "Deputado de Teste",
            "siglaPartido": "ABC",
            "siglaUf": "RJ",
            "idLegislatura": 57,
        })
        expense_evidence = self.create_evidence(ceap, "expense-1", {
            "ideCadastro": "1001",
            "txtcnpjcpf": "12345678000190",
            "txtfornecedor": "Empresa de Teste Ltda.",
            "ano": "2026",
            "valor": "1000,00",
        })

        call_command("vincular_camara_bulk")
        call_command("vincular_camara_bulk")

        person = Entity.objects.get(name="Deputado de Teste", entity_type=Entity.Type.PERSON)
        company = Entity.objects.get(name="Empresa de Teste Ltda.", entity_type=Entity.Type.COMPANY)
        self.assertTrue(EntityIdentifier.objects.filter(
            entity=person, issuer="Câmara dos Deputados", value="1001",
        ).exists())
        self.assertTrue(EntityIdentifier.objects.filter(
            entity=company, identifier_type=EntityIdentifier.Type.CNPJ, value="12345678000190",
        ).exists())
        relation = Relationship.objects.get(
            source_entity=person,
            target_entity=company,
            relationship_type="despesa_parlamentar_com",
        )
        self.assertTrue(relation.evidence.filter(pk=expense_evidence.pk).exists())
        self.assertEqual(
            Relationship.objects.filter(relationship_type="despesa_parlamentar_com").count(),
            1,
        )
        self.assertTrue(PublicRole.objects.filter(person=person).exists())
        self.assertTrue(deputy_evidence.relationships.exists())
