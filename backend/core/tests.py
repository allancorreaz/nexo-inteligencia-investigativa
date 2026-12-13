import uuid

from django.db import IntegrityError, transaction
from django.db.utils import OperationalError
from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.core import signing
from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token

from .management.commands.coletar_ibge import Command as IBGECommand
from .management.commands.registrar_fontes_publicas import Command as SourceCatalogCommand, SOURCE_CATALOG
from .management.commands.propor_resolucao_entidades import Command as EntityResolutionCommand
from .models import (
    Alert, AlertReviewEvent, AnalysisRule, AnalysisRun, CaseEvent, CaseNote, Entity,
    EntityIdentifier, EntityResolutionCandidate, EntityResolutionReviewEvent, Evidence, IngestionRun, Municipality,
    InvestigationCase, PublicRole, Relationship, Source, State,
)


class HealthEndpointTests(TestCase):
    def test_liveness_reports_application_without_checking_database(self):
        response = APIClient().get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["application"], "NEXO")
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "not_checked")

    @patch("core.views.connection.ensure_connection")
    def test_readiness_reports_database_available(self, ensure_connection):
        response = APIClient().get("/api/health/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")
        ensure_connection.assert_called_once()

    @patch("core.views.connection.ensure_connection", side_effect=OperationalError("database unavailable"))
    def test_readiness_returns_service_unavailable_when_database_is_down(self, _ensure_connection):
        response = APIClient().get("/api/health/ready/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["status"], "degraded")
        self.assertEqual(response.data["database"], "unavailable")
        self.assertEqual(response.data["detail"], "Database connection unavailable")
        self.assertNotIn("error", response.data)

    def test_health_check_is_not_rate_limited(self):
        client = APIClient()
        responses = [client.get("/api/health/") for _ in range(65)]
        self.assertTrue(all(response.status_code == 200 for response in responses))


class DataApiPermissionTests(TestCase):
    def test_sources_require_authentication(self):
        self.assertEqual(APIClient().get("/api/sources/").status_code, 401)

    def test_evidence_requires_authentication(self):
        self.assertEqual(APIClient().get("/api/evidence/").status_code, 401)

    def test_evidence_listing_omits_large_raw_metadata_payload(self):
        source = Source.objects.create(name="Fonte API")
        Evidence.objects.create(
            source=source,
            external_id="DOC-API-1",
            collected_at=timezone.now(),
            sha256="e" * 64,
            metadata={"record": {"documento": "conteudo bruto", "campo_grande": "x" * 10000}},
        )
        user = get_user_model().objects.create_user(username="evidence-reader", password="test-pass")
        client = APIClient()
        client.force_authenticate(user=user)
        response = client.get("/api/evidence/")
        self.assertEqual(response.status_code, 200)
        item = response.data["results"][0]
        self.assertIn("sha256", item)
        self.assertNotIn("metadata", item)
        self.assertNotIn("conteudo bruto", str(response.data))


class TerritoryModelTests(TestCase):
    def test_municipality_is_related_to_state(self):
        state = State.objects.create(ibge_id=33, name="Rio de Janeiro", abbreviation="RJ", region="Sudeste")
        municipality = Municipality.objects.create(ibge_id=3304557, name="Rio de Janeiro", state=state)
        self.assertEqual(municipality.state.abbreviation, "RJ")
        self.assertEqual(str(municipality), "Rio de Janeiro/RJ")

    def test_ibge_collector_resolves_current_locality_schema(self):
        item = {
            "regiao-imediata": {
                "nome": "Rio de Janeiro",
                "regiao-intermediaria": {
                    "nome": "Rio de Janeiro",
                    "UF": {"id": 33, "sigla": "RJ"},
                },
            },
        }
        self.assertEqual(IBGECommand().extract_geography(item), (33, "Rio de Janeiro", "Rio de Janeiro"))


class EvidenceIntegrityTests(TestCase):
    def test_same_hash_cannot_be_registered_twice_for_one_source(self):
        source = Source.objects.create(name="Fonte de teste")
        run = IngestionRun.objects.create(source=source)
        Evidence.objects.create(source=source, ingestion_run=run, collected_at=timezone.now(), sha256="a" * 64)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Evidence.objects.create(source=source, ingestion_run=run, collected_at=timezone.now(), sha256="a" * 64)


class PNCPReadOnlyEndpointTests(TestCase):
    def test_contract_endpoint_returns_only_ingested_pncp_evidence(self):
        source = Source.objects.create(name="Portal Nacional de Contratações Públicas (PNCP)")
        run = IngestionRun.objects.create(source=source)
        Evidence.objects.create(
            source=source, ingestion_run=run, external_id="PNCP-1",
            source_url="https://pncp.gov.br/api/consulta/v1/contratos",
            collected_at=timezone.now(), sha256="b" * 64,
            metadata={"record": {"numeroControlePNCP": "PNCP-1"}},
        )
        response = APIClient().get("/api/pncp/contracts/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["record"]["numeroControlePNCP"], "PNCP-1")



class EntityRelationshipTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(username="reviewer", password="test-pass")
        self.source = Source.objects.create(name="Fonte oficial de teste")
        self.run = IngestionRun.objects.create(source=self.source)
        self.evidence = Evidence.objects.create(
            source=self.source,
            ingestion_run=self.run,
            external_id="DOC-001",
            source_url="https://example.gov.br/documento/1",
            collected_at=timezone.now(),
            sha256="c" * 64,
            metadata={"record": {"document": "DOC-001"}},
        )
        self.person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa de Teste")
        self.company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa de Teste")

    def test_entity_names_are_not_unique(self):
        duplicate = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa de Teste")
        self.assertNotEqual(self.person.id, duplicate.id)

    def test_identifier_must_point_to_source_evidence(self):
        identifier = EntityIdentifier.objects.create(
            entity=self.company,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value="12.345.678/0001-90",
            issuer="Receita Federal",
            source_evidence=self.evidence,
        )
        self.assertEqual(identifier.source_evidence.sha256, "c" * 64)

    def test_relationship_requires_distinct_entities_and_evidence(self):
        relationship = Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.company,
            relationship_type="representante_de",
            valid_from="2024-01-01",
        )
        relationship.evidence.add(self.evidence)
        self.assertEqual(relationship.evidence.count(), 1)

    def test_entity_and_relationship_apis_require_authentication(self):
        client = APIClient()
        self.assertEqual(client.get("/api/entities/").status_code, 401)
        self.assertEqual(client.get("/api/relationships/").status_code, 401)
        client.force_authenticate(user=self.user)
        self.assertEqual(client.get("/api/entities/").status_code, 200)
        response = client.get("/api/relationships/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_entity_api_is_read_only(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.post("/api/entities/", {"entity_type": "person", "name": "Nova"})
        self.assertEqual(response.status_code, 405)



class AlertReviewWorkflowTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        user_model = get_user_model()
        self.reviewer = user_model.objects.create_user(
            username="reviewer", password="test-pass", is_staff=True,
        )
        self.regular_user = user_model.objects.create_user(
            username="reader", password="test-pass",
        )
        self.source = Source.objects.create(name="Fonte para análise")
        self.run = IngestionRun.objects.create(source=self.source)
        self.evidence = Evidence.objects.create(
            source=self.source,
            ingestion_run=self.run,
            external_id="ANALYSIS-001",
            source_url="https://example.gov.br/evidence/1",
            collected_at=timezone.now(),
            sha256="d" * 64,
            metadata={"record": {"reference": "ANALYSIS-001"}},
        )
        self.rule = AnalysisRule.objects.create(
            key="sample-review-rule",
            name="Regra demonstrativa",
            purpose="Demonstrar o fluxo de revisão.",
            method="Regra criada apenas para teste automatizado.",
            limitations="Não representa detecção real de irregularidade.",
        )
        self.analysis_run = AnalysisRun.objects.create(
            rule=self.rule, status=AnalysisRun.Status.SUCCEEDED,
            records_examined=1, alerts_created=1,
        )
        self.alert = Alert.objects.create(
            rule=self.rule,
            analysis_run=self.analysis_run,
            title="Registro para revisão",
            summary="Padrão estruturado para revisão humana.",
            rationale="Resultado sintético de teste.",
            limitations="Não é uma conclusão nem acusação.",
            severity=AnalysisRule.Severity.INFO,
            score=10,
        )
        self.alert.evidence.add(self.evidence)

    def test_alert_review_requires_staff_and_a_justification(self):
        url = f"/api/alerts/{self.alert.id}/review/"
        client = APIClient()
        self.assertEqual(client.post(url, {"status": "dismissed", "note": "teste"}).status_code, 401)

        client.force_authenticate(user=self.regular_user)
        self.assertEqual(client.post(url, {"status": "dismissed", "note": "teste"}).status_code, 403)

        client.force_authenticate(user=self.reviewer)
        response = client.post(url, {"status": "dismissed", "note": ""}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_alert_review_updates_status_and_preserves_audit_event(self):
        client = APIClient()
        client.force_authenticate(user=self.reviewer)
        response = client.post(
            f"/api/alerts/{self.alert.id}/review/",
            {"status": "follow_up", "note": "Revisão documental autorizou acompanhamento."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, Alert.Status.FOLLOW_UP)
        event = AlertReviewEvent.objects.get(alert=self.alert)
        self.assertEqual(event.previous_status, Alert.Status.NEW)
        self.assertEqual(event.new_status, Alert.Status.FOLLOW_UP)
        self.assertEqual(event.reviewer, self.reviewer)

    def test_alerts_and_rules_are_read_only(self):
        client = APIClient()
        client.force_authenticate(user=self.reviewer)
        self.assertEqual(client.get("/api/alerts/").status_code, 200)
        self.assertEqual(client.get("/api/analysis-rules/").status_code, 200)
        self.assertEqual(
            client.post("/api/alerts/", {"title": "Não criar via API"}).status_code,
            405,
        )


from .management.commands.analisar_concentracao_pncp import Command as PNCPAnalysisCommand


class PNCPConcentrationAnalysisTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(
            name="Portal Nacional de Contratações Públicas (PNCP)",
        )
        self.supplier_cnpj = "12ABC34501DE35"
        self.agency_cnpj = "00394460000141"
        for index in range(3):
            record = {
                "numeroControlePNCP": f"00000000000000-2-00000{index}/2026",
                "tipoPessoa": "PJ",
                "niFornecedor": self.supplier_cnpj,
                "nomeRazaoSocialFornecedor": "Fornecedor Exemplo Ltda.",
                "orgaoEntidade": {
                    "cnpj": self.agency_cnpj,
                    "razaoSocial": "Órgão Público Exemplo",
                },
            }
            Evidence.objects.create(
                source=self.source,
                external_id=record["numeroControlePNCP"],
                source_url="https://pncp.gov.br/api/consulta/v1/contratos",
                collected_at=timezone.now(),
                sha256=str(index + 1) * 64,
                metadata={"record": record},
            )

    def test_concentration_rule_creates_alert_with_all_source_evidence(self):
        PNCPAnalysisCommand().handle(minimo_contratos=3, limite_registros=100)
        alert = Alert.objects.get()
        self.assertEqual(alert.evidence.count(), 3)
        self.assertEqual(alert.entities.count(), 2)
        self.assertEqual(alert.relationships.count(), 1)
        self.assertEqual(alert.severity, AnalysisRule.Severity.INFO)
        self.assertEqual(alert.status, Alert.Status.NEW)
        self.assertEqual(alert.fingerprint and len(alert.fingerprint), 64)

    def test_repeating_same_analysis_does_not_duplicate_alert(self):
        command = PNCPAnalysisCommand()
        command.handle(minimo_contratos=3, limite_registros=100)
        command.handle(minimo_contratos=3, limite_registros=100)
        self.assertEqual(Alert.objects.count(), 1)
        self.assertEqual(AnalysisRun.objects.filter(status=AnalysisRun.Status.SUCCEEDED).count(), 2)

    def test_person_supplier_records_are_not_included(self):
        Evidence.objects.all().delete()
        for index in range(3):
            Evidence.objects.create(
                source=self.source,
                external_id=f"PERSON-{index}",
                collected_at=timezone.now(),
                sha256=chr(97 + index) * 64,
                metadata={"record": {
                    "numeroControlePNCP": f"PERSON-{index}",
                    "tipoPessoa": "PF",
                    "niFornecedor": "12345678901",
                    "orgaoEntidade": {"cnpj": self.agency_cnpj, "razaoSocial": "Órgão"},
                }},
            )
        PNCPAnalysisCommand().handle(minimo_contratos=3, limite_registros=100)
        self.assertEqual(Alert.objects.count(), 0)



import io
import zipfile
from .management.commands.coletar_candidaturas_tse import Command as TSECandidatesCommand


class TSECandidateIngestionTests(TestCase):
    def make_archive(self, result_status="ELEITO"):
        headers = [
            "ANO_ELEICAO", "NR_TURNO", "SG_UF", "SG_UE", "NM_UE",
            "CD_CARGO", "DS_CARGO", "SQ_CANDIDATO", "NR_CANDIDATO",
            "NM_CANDIDATO", "NM_URNA_CANDIDATO", "NM_SOCIAL_CANDIDATO",
            "SG_PARTIDO", "NM_PARTIDO", "DS_SITUACAO_CANDIDATURA",
            "DS_DETALHE_SITUACAO_CAND", "DS_SIT_TOT_TURNO",
            "NR_CPF_CANDIDATO", "DT_NASCIMENTO",
        ]
        values = [
            "2026", "1", "RJ", "60011", "RIO DE JANEIRO",
            "11", "PREFEITO", "987654321", "12",
            "CANDIDATO EXEMPLO", "NOME DE URNA", "",
            "ABC", "PARTIDO EXEMPLO", "APTO",
            "DEFERIDO", result_status, "12345678901", "01/01/1980",
        ]
        csv_content = ";".join(headers) + "\n" + ";".join(values) + "\n"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zipped:
            zipped.writestr("consulta_cand_2026_BRASIL.csv", csv_content.encode("latin-1"))
        buffer.seek(0)
        return buffer

    def test_tse_import_creates_candidate_and_candidacy_with_evidence(self):
        with patch.object(TSECandidatesCommand, "download_archive", side_effect=lambda *args: self.make_archive()):
            TSECandidatesCommand().handle(ano=2026, limite_registros=0, timeout=30)

        source = Source.objects.get(name="TSE — Dados Abertos de Candidaturas")
        evidence = Evidence.objects.get(source=source)
        person = Entity.objects.get(entity_type=Entity.Type.PERSON)
        identifier = EntityIdentifier.objects.get(entity=person)
        relationship = Relationship.objects.get(relationship_type="eleito_para")

        self.assertEqual(person.name, "CANDIDATO EXEMPLO")
        self.assertEqual(identifier.value, "2026:987654321")
        self.assertEqual(relationship.target_entity.entity_type, Entity.Type.OTHER)
        self.assertEqual(relationship.evidence.count(), 1)
        public_role = PublicRole.objects.get(person=person)
        self.assertEqual(public_role.category, PublicRole.Category.ELECTED_RESULT)
        self.assertEqual(public_role.evidence.count(), 1)
        self.assertIn("não comprova posse", public_role.metadata["interpretation"].lower())
        self.assertNotIn("NR_CPF_CANDIDATO", evidence.metadata["record"])
        self.assertNotIn("DT_NASCIMENTO", evidence.metadata["record"])

    def test_tse_import_is_idempotent_for_same_candidate_file(self):
        command = TSECandidatesCommand()
        with patch.object(TSECandidatesCommand, "download_archive", side_effect=lambda *args: self.make_archive()):
            command.handle(ano=2026, limite_registros=0, timeout=30)
            command.handle(ano=2026, limite_registros=0, timeout=30)

        self.assertEqual(Evidence.objects.filter(source__name="TSE — Dados Abertos de Candidaturas").count(), 1)
        self.assertEqual(Entity.objects.filter(entity_type=Entity.Type.PERSON).count(), 1)
        self.assertEqual(Relationship.objects.filter(relationship_type="eleito_para").count(), 1)


from django.test import override_settings
from .management.commands.coletar_servidores_federais import Command as FederalServantsCommand


class FederalServantsIngestionTests(TestCase):
    def setUp(self):
        self.server_record = {
            "servidor": {
                "idServidorAposentadoPensionista": 445566,
                "pessoa": {
                    "id": 999,
                    "nome": "Servidor Público Exemplo",
                    "cpfFormatado": "***.123.456-**",
                },
                "situacao": "Ativo",
                "tipoServidor": "Civil",
                "orgaoServidorLotacao": {"codigo": "123", "nome": "Órgão Exemplo"},
                "orgaoServidorExercicio": {"codigo": "123", "nome": "Órgão Exemplo"},
                "funcao": {"codigoFuncaoCargo": "FCE-1", "descricaoFuncaoCargo": "Função de exemplo"},
            },
            "fichasCargoEfetivo": [{
                "cargo": "Analista",
                "orgaoExercicio": "Órgão Exemplo",
                "dataIngressoCargo": "01/02/2020",
                "situacaoServidor": "Ativo",
                "regimeJuridico": "Estatutário",
                "cpfDescaracterizado": "***.123.456-**",
                "matriculaDescaracterizada": "****123",
            }],
            "fichasFuncao": [{
                "funcao": "Chefe de Divisão",
                "orgaoExercicio": "Órgão Exemplo",
                "dataIngressoFuncao": "01/03/2022",
                "situacaoServidor": "Ativo",
                "cpfDescaracterizado": "***.123.456-**",
            }],
            "fichasMilitar": [],
        }

    def fake_get_json(self, path, params, api_key, timeout, pause):
        if path == "/orgaos-siape":
            return [{"codigo": "123", "descricao": "Órgão Exemplo"}] if params["pagina"] == 1 else []
        if path == "/servidores":
            if params.get("orgaoServidorLotacao") == "123" and params["pagina"] == 1:
                return [self.server_record]
            return []
        raise AssertionError(f"Endpoint inesperado: {path}")

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_import_creates_person_roles_and_minimized_evidence(self):
        with patch.object(FederalServantsCommand, "get_json", side_effect=self.fake_get_json):
            FederalServantsCommand().handle(
                orgao=None, todos_orgaos=True, limite_orgaos=1,
                max_paginas=1, limite_registros=0, vinculo="lotacao",
                pausa=0, timeout=30,
            )

        source = Source.objects.get(name="Portal da Transparência — Servidores do Poder Executivo Federal")
        evidence = Evidence.objects.get(source=source)
        person = Entity.objects.get(entity_type=Entity.Type.PERSON)
        identifier = EntityIdentifier.objects.get(entity=person)
        self.assertEqual(identifier.value, "445566")
        self.assertEqual(person.name, "Servidor Público Exemplo")
        self.assertEqual(Relationship.objects.filter(source_entity=person).count(), 2)
        self.assertNotIn("cpfFormatado", evidence.metadata["record"])
        self.assertNotIn("cpfDescaracterizado", str(evidence.metadata))
        self.assertNotIn("matriculaDescaracterizada", str(evidence.metadata))

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_repeated_import_does_not_duplicate_evidence_or_relationships(self):
        with patch.object(FederalServantsCommand, "get_json", side_effect=self.fake_get_json):
            command = FederalServantsCommand()
            for _ in range(2):
                command.handle(
                    orgao=None, todos_orgaos=True, limite_orgaos=1,
                    max_paginas=1, limite_registros=0, vinculo="lotacao",
                    pausa=0, timeout=30,
                )
        self.assertEqual(Evidence.objects.filter(source__name="Portal da Transparência — Servidores do Poder Executivo Federal").count(), 1)
        self.assertEqual(Relationship.objects.filter(relationship_type="ocupa_cargo_efetivo").count(), 1)
        self.assertEqual(Relationship.objects.filter(relationship_type="exerce_funcao").count(), 1)
        self.assertEqual(PublicRole.objects.filter(person__name="Servidor Público Exemplo").count(), 2)
        self.assertEqual(PublicRole.objects.filter(category=PublicRole.Category.CAREER_POSITION).count(), 1)
        self.assertEqual(PublicRole.objects.filter(category=PublicRole.Category.PUBLIC_FUNCTION).count(), 1)

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="")
    def test_import_requires_api_key(self):
        with self.assertRaises(CommandError):
            FederalServantsCommand().handle(
                orgao="123", todos_orgaos=False, limite_orgaos=1,
                max_paginas=1, limite_registros=0, vinculo="lotacao",
                pausa=0, timeout=30,
            )



class TSECandidateElectionStatusTests(TestCase):
    def make_archive(self, result_status):
        return TSECandidateIngestionTests().make_archive(result_status)

    def test_tse_marks_substitute_without_claiming_current_office(self):
        with patch.object(
            TSECandidatesCommand, "download_archive",
            side_effect=lambda *args: self.make_archive("SUPLENTE"),
        ):
            TSECandidatesCommand().handle(ano=2026, limite_registros=0, timeout=30)
        relationship = Relationship.objects.get(relationship_type="suplente_para")
        self.assertIn("SUPLENTE", relationship.description)
        self.assertIn("Candidatura:", relationship.target_entity.name)

    def test_non_elected_candidate_remains_only_a_candidate(self):
        with patch.object(
            TSECandidatesCommand, "download_archive",
            side_effect=lambda *args: self.make_archive("NÃO ELEITO"),
        ):
            TSECandidatesCommand().handle(ano=2026, limite_registros=0, timeout=30)
        self.assertEqual(Relationship.objects.filter(relationship_type="candidatou_se").count(), 1)
        self.assertEqual(Relationship.objects.filter(relationship_type="eleito_para").count(), 0)


from .management.commands.coletar_sancoes_cgu import Command as SanctionsCommand


class CGUSanctionsIngestionTests(TestCase):
    def setUp(self):
        self.ceis_record = {
            "id": 7001,
            "dataReferencia": "01/12/2026",
            "dataInicioSancao": "01/02/2024",
            "dataFimSancao": "01/02/2028",
            "dataPublicacaoSancao": "05/02/2024",
            "tipoSancao": {"descricaoPortal": "Impedimento de licitar"},
            "fonteSancao": {"nomeExibicao": "Controladoria-Geral da União"},
            "fundamentacao": [{"descricao": "Lei de referência"}],
            "orgaoSancionador": {
                "nome": "Órgão Sancionador Exemplo",
                "siglaUf": "DF",
                "poder": "E",
                "esfera": "F",
            },
            "pessoa": {
                "id": 987,
                "nome": "Empresa Sancionada Exemplo",
                "tipo": "JURIDICA",
                "cnpjFormatado": "12.345.678/0001-90",
                "cpfFormatado": "***.123.456-**",
            },
            "sancionado": {
                "nome": "Empresa Sancionada Exemplo",
                "codigoFormatado": "12.345.678/0001-90",
            },
            "textoPublicacao": "Publicação oficial de exemplo",
            "linkPublicacao": "https://example.gov.br/publicacao/7001",
            "detalhamentoPublicacao": "Detalhe público",
            "numeroProcesso": "00000.000001/2024-00",
        }
        self.ceaf_record = {
            "id": 9003,
            "dataPublicacao": "15/06/2025",
            "dataReferencia": "01/06/2025",
            "punicao": {
                "nomePunido": "Servidor Expulso Exemplo",
                "cpfPunidoFormatado": "***.123.456-**",
                "portaria": "Portaria 123/2025",
                "processo": "00000.000003/2025-00",
                "paginaDOU": "10",
                "secaoDOU": "2",
            },
            "tipoPunicao": {"descricao": "Demissão"},
            "pessoa": {
                "id": 789,
                "nome": "Servidor Expulso Exemplo",
                "tipo": "FISICA",
                "cpfFormatado": "***.123.456-**",
            },
            "orgaoLotacao": {
                "nome": "Órgão Federal Exemplo",
                "sigla": "OFE",
                "siglaDaPasta": "MEX",
            },
            "cargoEfetivo": "Analista",
            "codigoCargoComissao": "DAS-4",
            "cargoComissao": "Diretor",
            "fundamentacao": [{"descricao": "Fundamento legal"}],
        }
        self.cnep_record = {
            "id": 8002,
            "dataInicioSancao": "10/03/2025",
            "dataFimSancao": "",
            "tipoSancao": {"descricaoResumida": "Multa"},
            "pessoa": {
                "id": 654,
                "nome": "Pessoa Sancionada Exemplo",
                "tipo": "FISICA",
                "cpfFormatado": "***.987.654-**",
            },
            "sancionado": {
                "nome": "Pessoa Sancionada Exemplo",
                "codigoFormatado": "***.987.654-**",
            },
        }

    def fake_get_json(self, path, params, api_key, timeout, pause):
        if path == "/ceis":
            return [self.ceis_record]
        if path == "/cnep":
            return [self.cnep_record]
        if path == "/ceaf":
            return [self.ceaf_record]
        raise AssertionError(f"Endpoint inesperado: {path}")

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_ceis_import_links_company_and_sanction_record(self):
        with patch.object(SanctionsCommand, "get_json", side_effect=self.fake_get_json):
            SanctionsCommand().handle(
                tipo="ceis", max_paginas=1, limite_registros=0,
                pausa=0, timeout=30,
            )
        evidence = Evidence.objects.get(source__name="Portal da Transparência — CEIS")
        company = Entity.objects.get(entity_type=Entity.Type.COMPANY)
        relationship = Relationship.objects.get(relationship_type="consta_no_ceis")
        self.assertEqual(company.name, "Empresa Sancionada Exemplo")
        self.assertEqual(relationship.source_entity, company)
        self.assertEqual(relationship.valid_from.isoformat(), "2024-02-01")
        self.assertEqual(relationship.valid_to.isoformat(), "2028-02-01")
        self.assertNotIn("cpfFormatado", str(evidence.metadata))
        self.assertNotIn("codigoFormatado", str(evidence.metadata))

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_cnep_import_uses_portal_person_id_without_cpf(self):
        with patch.object(SanctionsCommand, "get_json", side_effect=self.fake_get_json):
            SanctionsCommand().handle(
                tipo="cnep", max_paginas=1, limite_registros=0,
                pausa=0, timeout=30,
            )
        person = Entity.objects.get(entity_type=Entity.Type.PERSON)
        identifier = EntityIdentifier.objects.get(entity=person)
        relationship = Relationship.objects.get(relationship_type="consta_no_cnep")
        self.assertEqual(identifier.value, "654")
        self.assertEqual(identifier.issuer, "Portal da Transparência — Pessoa ID")
        self.assertEqual(relationship.source_entity, person)

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_repeated_ceis_import_does_not_duplicate_evidence(self):
        with patch.object(SanctionsCommand, "get_json", side_effect=self.fake_get_json):
            command = SanctionsCommand()
            for _ in range(2):
                command.handle(
                    tipo="ceis", max_paginas=1, limite_registros=0,
                    pausa=0, timeout=30,
                )
        self.assertEqual(Evidence.objects.filter(source__name="Portal da Transparência — CEIS").count(), 1)
        self.assertEqual(Relationship.objects.filter(relationship_type="consta_no_ceis").count(), 1)


from .management.commands.coletar_peps_cgu import Command as PEPCommand


class PEPIngestionTests(TestCase):
    def setUp(self):
        self.pep_record = {
            "id": "PEP-001",
            "cpf": "12345678901",
            "nome": "Pessoa Exposta Exemplo",
            "sigla_funcao": "FCE",
            "descricao_funcao": "Secretário",
            "nivel_funcao": "Especial",
            "cod_orgao": "26000",
            "nome_orgao": "Órgão Federal Exemplo",
            "dt_inicio_exercicio": "01/01/2024",
            "dt_fim_exercicio": "",
            "dt_fim_carencia": "",
        }

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_full_pep_collection_excludes_cpf(self):
        with patch.object(PEPCommand, "fetch_page", return_value=[self.pep_record]):
            PEPCommand().handle(
                descricao_funcao=None, todos=True, pagina_inicial=1,
                max_paginas=1, limite_registros=0, pausa=0, timeout=30,
            )
        evidence = Evidence.objects.get(source__name="Portal da Transparência — Pessoas Expostas Politicamente (PEPs)")
        self.assertEqual(evidence.metadata["record"]["nome"], "Pessoa Exposta Exemplo")
        self.assertNotIn("cpf", evidence.metadata["record"])
        self.assertNotIn("12345678901", str(evidence.metadata))
        person = Entity.objects.get(entity_type=Entity.Type.PERSON)
        role = PublicRole.objects.get(person=person)
        self.assertEqual(role.category, PublicRole.Category.PEP_CLASSIFICATION)
        self.assertEqual(role.organization.name, "Órgão Federal Exemplo")
        self.assertEqual(role.evidence.count(), 1)

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_pep_collection_is_idempotent_after_cpf_is_removed(self):
        with patch.object(PEPCommand, "fetch_page", side_effect=[[self.pep_record], [dict(self.pep_record, cpf="99999999999")]]):
            command = PEPCommand()
            for _ in range(2):
                command.handle(
                    descricao_funcao=None, todos=True, pagina_inicial=1,
                    max_paginas=1, limite_registros=0, pausa=0, timeout=30,
                )
        self.assertEqual(Evidence.objects.filter(source__name="Portal da Transparência — Pessoas Expostas Politicamente (PEPs)").count(), 1)
        self.assertEqual(Entity.objects.filter(entity_type=Entity.Type.PERSON).count(), 1)
        self.assertEqual(PublicRole.objects.filter(category=PublicRole.Category.PEP_CLASSIFICATION).count(), 1)

    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_pep_collection_requires_explicit_full_or_filtered_mode(self):
        with self.assertRaises(CommandError):
            PEPCommand().handle(
                descricao_funcao=None, todos=False, pagina_inicial=1,
                max_paginas=1, limite_registros=0, pausa=0, timeout=30,
            )



class CEAFIngestionTests(TestCase):
    @override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-key")
    def test_ceaf_import_preserves_public_role_and_excludes_cpf(self):
        record = {
            "id": 9003,
            "dataPublicacao": "15/06/2025",
            "dataReferencia": "01/06/2025",
            "punicao": {
                "nomePunido": "Servidor Expulso Exemplo",
                "cpfPunidoFormatado": "***.123.456-**",
                "portaria": "Portaria 123/2025",
                "processo": "00000.000003/2025-00",
                "paginaDOU": "10",
                "secaoDOU": "2",
            },
            "tipoPunicao": {"descricao": "Demissão"},
            "pessoa": {
                "id": 789,
                "nome": "Servidor Expulso Exemplo",
                "tipo": "FISICA",
                "cpfFormatado": "***.123.456-**",
            },
            "orgaoLotacao": {"nome": "Órgão Federal Exemplo", "sigla": "OFE"},
            "cargoEfetivo": "Analista",
            "codigoCargoComissao": "DAS-4",
            "cargoComissao": "Diretor",
            "fundamentacao": [{"descricao": "Fundamento legal"}],
        }
        with patch.object(SanctionsCommand, "get_json", return_value=[record]):
            SanctionsCommand().handle(
                tipo="ceaf", max_paginas=1, limite_registros=0,
                pausa=0, timeout=30,
            )
        evidence = Evidence.objects.get(source__name="Portal da Transparência — CEAF")
        person = Entity.objects.get(entity_type=Entity.Type.PERSON)
        relationship = Relationship.objects.get(relationship_type="consta_no_ceaf")
        self.assertEqual(person.name, "Servidor Expulso Exemplo")
        self.assertIsNone(relationship.valid_from)
        self.assertIn("Analista", relationship.description)
        self.assertIn("Diretor", relationship.description)
        self.assertNotIn("cpfFormatado", str(evidence.metadata))
        self.assertNotIn("cpfPunidoFormatado", str(evidence.metadata))
        self.assertIn("Portaria 123/2025", str(evidence.metadata))



class InvestigationCaseManagementTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            username="case-admin", password="test-pass", is_staff=True,
        )
        self.reader = user_model.objects.create_user(
            username="case-reader", password="test-pass",
        )

    def create_case(self, client, classification="internal"):
        return client.post(
            "/api/cases/",
            {
                "title": "Análise de contratação pública",
                "objective": "Verificar evidências e vínculos documentados.",
                "hypothesis": "Hipótese a testar, não conclusão.",
                "classification": classification,
                "priority": "high",
            },
            format="json",
        )

    def test_only_staff_can_create_and_update_cases(self):
        reader_client = APIClient()
        reader_client.force_authenticate(user=self.reader)
        self.assertEqual(self.create_case(reader_client).status_code, 403)

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        response = self.create_case(admin_client)
        self.assertEqual(response.status_code, 201)
        case_id = response.data["id"]
        case = InvestigationCase.objects.get(id=case_id)
        self.assertTrue(case.reference.startswith("NEXO-"))
        self.assertEqual(case.created_by, self.admin)
        self.assertEqual(CaseEvent.objects.filter(case=case, event_type="case_created").count(), 1)

        update = admin_client.patch(
            f"/api/cases/{case_id}/", {"status": "closed"}, format="json",
        )
        self.assertEqual(update.status_code, 200)
        case.refresh_from_db()
        self.assertIsNotNone(case.closed_at)
        self.assertEqual(CaseEvent.objects.filter(case=case, event_type="case_updated").count(), 1)

    def test_restricted_cases_are_hidden_from_non_staff_users(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        internal = self.create_case(admin_client, "internal")
        restricted = self.create_case(admin_client, "restricted")
        self.assertEqual(internal.status_code, 201)
        self.assertEqual(restricted.status_code, 201)

        reader_client = APIClient()
        reader_client.force_authenticate(user=self.reader)
        response = reader_client.get("/api/cases/")
        references = {item["reference"] for item in response.data["results"]}
        self.assertIn(internal.data["reference"], references)
        self.assertNotIn(restricted.data["reference"], references)

    def test_case_notes_are_append_only_and_audited(self):
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        created = self.create_case(admin_client)
        case_id = created.data["id"]

        reader_client = APIClient()
        reader_client.force_authenticate(user=self.reader)
        self.assertEqual(
            reader_client.post(
                "/api/case-notes/",
                {"case": case_id, "body": "Nota não autorizada."},
                format="json",
            ).status_code,
            403,
        )

        note_response = admin_client.post(
            "/api/case-notes/",
            {"case": case_id, "body": "Documento oficial conferido."},
            format="json",
        )
        self.assertEqual(note_response.status_code, 201)
        note_id = note_response.data["id"]
        self.assertEqual(CaseNote.objects.get(id=note_id).author, self.admin)
        self.assertEqual(CaseEvent.objects.filter(case_id=case_id, event_type="case_note_added").count(), 1)
        self.assertEqual(admin_client.get(f"/api/case-notes/{note_id}/").status_code, 200)
        self.assertEqual(
            admin_client.patch(f"/api/case-notes/{note_id}/", {"body": "Alterada."}, format="json").status_code,
            405,
        )
        self.assertEqual(admin_client.delete(f"/api/case-notes/{note_id}/").status_code, 405)

    def test_case_endpoints_require_authentication(self):
        self.assertEqual(APIClient().get("/api/cases/").status_code, 401)
        self.assertEqual(APIClient().get("/api/case-events/").status_code, 401)



class DashboardAndPaginationTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(
            username="dashboard-reader", password="test-pass",
        )
        self.source = Source.objects.create(name="Fonte do painel")
        self.run = IngestionRun.objects.create(source=self.source)
        self.evidence = Evidence.objects.create(
            source=self.source,
            ingestion_run=self.run,
            external_id="DASH-1",
            source_url="https://example.gov.br/dash/1",
            collected_at=timezone.now(),
            sha256="e" * 64,
            metadata={"record": {"name": "Painel"}},
        )
        Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Alfa")
        Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa Beta")

    def test_dashboard_requires_authentication_and_reports_database_counts(self):
        self.assertEqual(APIClient().get("/api/dashboard/").status_code, 401)
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get("/api/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["counts"]["sources"], 1)
        self.assertEqual(response.data["counts"]["evidence"], 1)
        self.assertEqual(response.data["counts"]["entities"], 2)
        self.assertIn("recent_ingestion_runs", response.data)

    def test_source_mutations_require_staff_permissions(self):
        reader_client = APIClient()
        reader_client.force_authenticate(user=self.user)
        self.assertEqual(
            reader_client.post("/api/sources/", {"name": "Fonte não autorizada"}, format="json").status_code,
            403,
        )
        from django.contrib.auth import get_user_model
        admin = get_user_model().objects.create_user(
            username="source-admin", password="test-pass", is_staff=True,
        )
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin)
        response = admin_client.post(
            "/api/sources/", {"name": "Fonte autorizada", "status": "preparation"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

    def test_dashboard_hides_restricted_case_counts_from_non_staff(self):
        InvestigationCase.objects.create(
            title="Caso restrito",
            objective="Objetivo de teste",
            classification=InvestigationCase.Classification.RESTRICTED,
            created_by=self.user,
        )
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get("/api/dashboard/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["counts"]["cases"], 0)
        self.assertEqual(response.data["counts"]["open_cases"], 0)

    def test_collection_endpoints_are_paginated_and_searchable(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get("/api/entities/?page_size=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 1)

        search = client.get("/api/entities/?search=Alfa")
        self.assertEqual(search.data["count"], 1)
        self.assertEqual(search.data["results"][0]["name"], "Empresa Alfa")


class ApiTokenAuthenticationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="api-user",
            password="Strong-test-password-2026!",
            is_staff=True,
        )

    def test_token_login_returns_token_and_current_user(self):
        client = APIClient()
        response = client.post(
            "/api/auth/token/",
            {"username": "api-user", "password": "Strong-test-password-2026!"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.data)
        self.assertEqual(Token.objects.get(user=self.user).key, response.data["token"])

        client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        current = client.get("/api/auth/me/")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.data["username"], "api-user")
        self.assertTrue(current.data["is_staff"])

    def test_token_logout_revokes_token(self):
        token = Token.objects.create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = client.post("/api/auth/logout/", {}, format="json")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        self.assertEqual(client.get("/api/auth/me/").status_code, 401)

    def test_current_user_requires_authentication(self):
        self.assertEqual(APIClient().get("/api/auth/me/").status_code, 401)


class PublicRoleRegistryTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(
            username="public-role-reader", password="test-pass",
        )
        self.source = Source.objects.create(name="Fonte oficial de cargos")
        self.run = IngestionRun.objects.create(source=self.source)
        self.evidence = Evidence.objects.create(
            source=self.source,
            ingestion_run=self.run,
            external_id="ROLE-001",
            source_url="https://example.gov.br/roles/1",
            collected_at=timezone.now(),
            sha256="f" * 64,
            metadata={"record": {"role": "Analista"}},
        )
        self.person = Entity.objects.create(
            entity_type=Entity.Type.PERSON, name="Pessoa Pública Exemplo",
        )
        self.organization = Entity.objects.create(
            entity_type=Entity.Type.PUBLIC_BODY, name="Órgão Público Exemplo",
        )
        self.role = PublicRole.objects.create(
            person=self.person,
            organization=self.organization,
            role_name="Analista de políticas públicas",
            category=PublicRole.Category.CAREER_POSITION,
            valid_from="2020-01-01",
            primary_evidence=self.evidence,
        )
        self.role.evidence.add(self.evidence)

    def test_public_role_requires_authenticated_read_access(self):
        self.assertEqual(APIClient().get("/api/public-roles/").status_code, 401)
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.get("/api/public-roles/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        item = response.data["results"][0]
        self.assertEqual(item["person_name"], "Pessoa Pública Exemplo")
        self.assertEqual(item["organization_name"], "Órgão Público Exemplo")
        self.assertEqual(item["category"], "career_position")
        self.assertEqual(item["evidence_hashes"], ["f" * 64])
        self.assertEqual(item["primary_evidence"], self.evidence.id)

    def test_public_role_endpoint_is_read_only_and_searchable(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        self.assertEqual(client.get("/api/public-roles/?search=Analista").data["count"], 1)
        self.assertEqual(
            client.post("/api/public-roles/", {"role_name": "Inventado"}, format="json").status_code,
            405,
        )

    def test_public_role_rejects_non_person_holder(self):
        company = Entity.objects.create(
            entity_type=Entity.Type.COMPANY, name="Empresa não é pessoa",
        )
        invalid = PublicRole(
            person=company,
            role_name="Cargo",
            category=PublicRole.Category.OTHER,
            primary_evidence=self.evidence,
        )
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            invalid.full_clean()


class PublicSourceCatalogTests(TestCase):
    def test_catalog_registration_is_idempotent_and_preserves_existing_source_state(self):
        existing_name = SOURCE_CATALOG[0]["name"]
        existing = Source.objects.create(
            name=existing_name,
            status=Source.Status.ACTIVE,
            terms_reviewed=True,
        )
        command = SourceCatalogCommand()
        command.handle()
        command.handle()

        self.assertEqual(Source.objects.count(), len(SOURCE_CATALOG))
        existing.refresh_from_db()
        self.assertEqual(existing.status, Source.Status.ACTIVE)
        self.assertTrue(existing.terms_reviewed)
        self.assertEqual(
            Source.objects.filter(status=Source.Status.PREPARATION).count(),
            len(SOURCE_CATALOG) - 1,
        )


class EntityResolutionCandidateTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            username="resolution-admin", password="test-pass", is_staff=True,
        )
        self.reader = user_model.objects.create_user(
            username="resolution-reader", password="test-pass",
        )
        self.source_a = Source.objects.create(name="Fonte A")
        self.source_b = Source.objects.create(name="Fonte B")
        self.evidence_a = Evidence.objects.create(
            source=self.source_a,
            external_id="CNPJ-A",
            source_url="https://a.example.gov.br/company",
            collected_at=timezone.now(),
            sha256="a" * 64,
            metadata={},
        )
        self.evidence_b = Evidence.objects.create(
            source=self.source_b,
            external_id="CNPJ-B",
            source_url="https://b.example.gov.br/company",
            collected_at=timezone.now(),
            sha256="b" * 64,
            metadata={},
        )
        self.company_a = Entity.objects.create(
            entity_type=Entity.Type.COMPANY, name="Empresa Alfa Ltda.",
        )
        self.company_b = Entity.objects.create(
            entity_type=Entity.Type.COMPANY, name="Alfa Serviços Ltda.",
        )
        EntityIdentifier.objects.create(
            entity=self.company_a,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value="12.345.678/0001-90",
            issuer="PNCP",
            source_evidence=self.evidence_a,
        )
        EntityIdentifier.objects.create(
            entity=self.company_b,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value="12345678000190",
            issuer="CGU",
            source_evidence=self.evidence_b,
        )

    def test_command_proposes_exact_cnpj_matches_without_merging_entities(self):
        command = EntityResolutionCommand()
        command.handle(tipo=None, max_pares=0, dry_run=False)
        candidate = EntityResolutionCandidate.objects.get()
        self.assertEqual(candidate.identifier_type, EntityIdentifier.Type.CNPJ)
        self.assertEqual(candidate.confidence, 100)
        self.assertEqual(candidate.status, EntityResolutionCandidate.Status.PENDING)
        self.assertEqual({candidate.entity_a_id, candidate.entity_b_id}, {self.company_a.id, self.company_b.id})
        self.assertEqual({candidate.evidence_a_id, candidate.evidence_b_id}, {self.evidence_a.id, self.evidence_b.id})
        self.assertEqual(Entity.objects.count(), 2)

        command.handle(tipo=None, max_pares=0, dry_run=False)
        self.assertEqual(EntityResolutionCandidate.objects.count(), 1)

    def test_command_dry_run_does_not_persist_candidates(self):
        EntityResolutionCommand().handle(tipo=None, max_pares=0, dry_run=True)
        self.assertEqual(EntityResolutionCandidate.objects.count(), 0)

    def test_keyset_pagination_keeps_match_across_batch_boundary(self):
        EntityIdentifier.objects.all().delete()
        identifiers = [
            EntityIdentifier(
                id=uuid.UUID(int=1),
                entity=self.company_a,
                identifier_type=EntityIdentifier.Type.CNPJ,
                value="12345678000190",
                issuer="PNCP",
                source_evidence=self.evidence_a,
            )
        ]
        filler_entities = [
            Entity(entity_type=Entity.Type.COMPANY, name=f"Paginated filler {index:04d}")
            for index in range(501)
        ]
        Entity.objects.bulk_create(filler_entities)
        identifiers.extend(
            EntityIdentifier(
                id=uuid.UUID(int=index + 2),
                entity=entity,
                identifier_type=EntityIdentifier.Type.CNPJ,
                value=f"{index + 1:014d}",
                issuer="test",
                source_evidence=self.evidence_a,
            )
            for index, entity in enumerate(filler_entities)
        )
        identifiers.append(
            EntityIdentifier(
                id=uuid.UUID(int=503),
                entity=self.company_b,
                identifier_type=EntityIdentifier.Type.CNPJ,
                value="12345678000190",
                issuer="CGU",
                source_evidence=self.evidence_b,
            )
        )
        EntityIdentifier.objects.bulk_create(identifiers)

        EntityResolutionCommand().handle(tipo="cnpj", max_pares=0, dry_run=False)

        self.assertTrue(
            EntityResolutionCandidate.objects.filter(
                entity_a=self.company_a,
                entity_b=self.company_b,
                identifier_value="12345678000190",
            ).exists()
            or EntityResolutionCandidate.objects.filter(
                entity_a=self.company_b,
                entity_b=self.company_a,
                identifier_value="12345678000190",
            ).exists()
        )

    def test_review_requires_admin_and_justification_and_is_audited(self):
        candidate = EntityResolutionCandidate.objects.create(
            entity_a=self.company_b,
            entity_b=self.company_a,
            identifier_type=EntityIdentifier.Type.CNPJ,
            identifier_value="12345678000190",
            issuer="CNPJ — correspondência entre fontes",
            evidence_a=self.evidence_b,
            evidence_b=self.evidence_a,
            confidence=100,
            rationale="Mesmo CNPJ em duas fontes públicas.",
        )
        self.assertLess(str(candidate.entity_a_id), str(candidate.entity_b_id))
        expected_evidence_a = self.evidence_a.id if candidate.entity_a_id == self.company_a.id else self.evidence_b.id
        self.assertEqual(candidate.evidence_a_id, expected_evidence_a)

        reader_client = APIClient()
        reader_client.force_authenticate(user=self.reader)
        denied = reader_client.post(
            f"/api/entity-resolution-candidates/{candidate.id}/review/",
            {"status": "same_entity", "note": "Revisado."},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        missing_note = admin_client.post(
            f"/api/entity-resolution-candidates/{candidate.id}/review/",
            {"status": "same_entity", "note": "  "},
            format="json",
        )
        self.assertEqual(missing_note.status_code, 400)

        response = admin_client.post(
            f"/api/entity-resolution-candidates/{candidate.id}/review/",
            {"status": "same_entity", "note": "CNPJ confirmado em documentos oficiais."},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        candidate.refresh_from_db()
        self.assertEqual(candidate.status, EntityResolutionCandidate.Status.SAME_ENTITY)
        self.assertEqual(candidate.reviewed_by, self.admin)
        self.assertEqual(EntityResolutionReviewEvent.objects.filter(candidate=candidate).count(), 1)
        self.assertEqual(response.data["review_events"][0]["note"], "CNPJ confirmado em documentos oficiais.")

    def test_resolution_queue_requires_authentication(self):
        self.assertEqual(APIClient().get("/api/entity-resolution-candidates/").status_code, 401)


class FirstAdminSetupTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.token = signing.dumps(
            {"purpose": "nexo-first-admin"},
            salt="nexo-first-admin-setup",
        )

    def test_valid_one_time_token_creates_first_superuser_and_api_token(self):
        response = self.client.post("/api/auth/first-admin/", {
            "token": self.token,
            "username": "initial-admin",
            "email": "owner@example.com",
            "password": "Nexo!TestPass-2026-Strong-98",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        user = get_user_model().objects.get(username="initial-admin")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertTrue(Token.objects.filter(user=user, key=response.data["token"]).exists())

    def test_setup_is_disabled_after_first_superuser_exists(self):
        get_user_model().objects.create_superuser(
            username="existing-admin",
            email="existing@example.com",
            password="Existing!AdminPass-2026-98",
        )
        response = self.client.post("/api/auth/first-admin/", {
            "token": self.token,
            "username": "second-admin",
            "email": "second@example.com",
            "password": "Nexo!TestPass-2026-Strong-98",
        }, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(get_user_model().objects.filter(is_superuser=True).count(), 1)

    def test_invalid_setup_token_is_rejected(self):
        response = self.client.post("/api/auth/first-admin/", {
            "token": "invalid-token",
            "username": "initial-admin",
            "email": "owner@example.com",
            "password": "Nexo!TestPass-2026-Strong-98",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(get_user_model().objects.filter(is_superuser=True).exists())
