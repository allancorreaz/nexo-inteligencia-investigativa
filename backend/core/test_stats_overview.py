import hashlib

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Alert,
    AnalysisRule,
    AnalysisRun,
    Entity,
    Evidence,
    Municipality,
    PublicRole,
    Source,
    State,
)


def make_evidence(source, record, external_id=""):
    digest = hashlib.sha256(f"{source.name}-{external_id}-{record}".encode()).hexdigest()
    return Evidence.objects.create(
        source=source,
        external_id=external_id,
        collected_at=timezone.now(),
        sha256=digest,
        metadata={"record": record},
    )


class StatsOverviewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = reverse("stats-overview")
        user = get_user_model().objects.create_user(username="ana", password="senha-forte-123")
        self.user = user

    def test_requires_authentication(self):
        response = self.client.get(self.url)
        self.assertIn(response.status_code, (401, 403))

    def test_empty_database_returns_honest_empty_series(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["alerts"]["by_city"], [])
        self.assertEqual(data["alerts"]["by_party"], [])
        self.assertEqual(data["spending"]["election_spending_by_party_year"], [])
        self.assertEqual(data["spending"]["public_spending_by_party_year"], [])
        self.assertEqual(data["camara_propositions"], [])
        self.assertIn("nenhum", data["spending"]["note"].lower())

    def test_aggregates_alerts_by_city_party_and_spending(self):
        state = State.objects.create(ibge_id=33, name="Rio de Janeiro", abbreviation="RJ")
        city = Municipality.objects.create(ibge_id=3301900, name="Itaguaí", state=state)
        person = Entity.objects.create(
            entity_type=Entity.Type.PERSON, name="Pessoa Teste", municipality=city, state=state
        )
        source = Source.objects.create(name="Fonte Teste", publisher="Teste")
        evidence = make_evidence(source, {"x": 1}, "ev-1")
        PublicRole.objects.create(
            person=person,
            role_name="Prefeito",
            category=PublicRole.Category.ELECTED_MANDATE,
            primary_evidence=evidence,
            metadata={"partido": "abc"},
        )
        rule = AnalysisRule.objects.create(
            key="regra-teste", name="Regra Teste", purpose="p", method="m", limitations="l"
        )
        run = AnalysisRun.objects.create(rule=rule, status=AnalysisRun.Status.SUCCEEDED)
        alert = Alert.objects.create(
            rule=rule,
            analysis_run=run,
            title="Alerta teste",
            summary="s",
            rationale="r",
            limitations="l",
            severity=AnalysisRule.Severity.HIGH,
        )
        alert.entities.add(person)
        alert.evidence.add(evidence)

        tse = Source.objects.create(
            name="TSE — Prestação de Contas Eleitorais — despesas-pagas", publisher="TSE"
        )
        make_evidence(tse, {"familia": "despesas-pagas", "partido": "ABC", "ano": 2024, "valor": "1000.00"}, "tse-1")
        make_evidence(tse, {"familia": "despesas-pagas", "partido": "ABC", "ano": 2020, "valor": "500.00"}, "tse-2")
        camara = Source.objects.create(name="Câmara dos Deputados — Cota Parlamentar", publisher="Câmara")
        make_evidence(camara, {"partido": "ABC", "ano": 2025, "valor": "200.50", "deputado_id": "1", "uf": "RJ"}, "ceap-1")
        props = Source.objects.create(name="Câmara dos Deputados — Proposições", publisher="Câmara")
        make_evidence(
            props,
            {
                "proposicao_id": "123",
                "tipo": "PL",
                "numero": "10",
                "ano": "2026",
                "ementa": "Dispõe sobre transparência de contratos.",
                "ultimoStatus_descricaoSituacao": "Aguardando parecer do relator na comissão",
            },
            "CD-PROPOSICAO-123",
        )

        self.client.force_authenticate(self.user)
        data = self.client.get(self.url).json()

        self.assertIn({"label": "Itaguaí/RJ", "value": 1}, data["alerts"]["by_city"])
        self.assertIn({"label": "ABC", "value": 1}, data["alerts"]["by_party"])
        self.assertEqual(data["alerts"]["by_severity"][0], {"label": "Alta", "value": 1})
        election = data["spending"]["election_spending_by_party_year"]
        self.assertEqual(election[0]["party"], "ABC")
        points = {point["year"]: point for point in election[0]["points"]}
        self.assertEqual(points["2024"]["total"], "1000.00")
        self.assertEqual(points["2024"]["growth_percent_vs_previous_year"], "100.0")
        public = data["spending"]["public_spending_by_party_year"]
        self.assertEqual(public[0]["points"][0]["total"], "200.50")
        overview = {row["name"]: row for row in data["sources_overview"]}
        self.assertEqual(overview["Câmara dos Deputados — Cota Parlamentar"]["evidences"], 1)
        coverage = data["spending"]["public_spending_coverage"]
        self.assertEqual(coverage["deputies_with_data"], 1)
        self.assertEqual(coverage["deputies_total"], 513)
        self.assertEqual(coverage["ufs"], ["RJ"])
        self.assertLess(coverage["percent"], 1)
        proposition = data["camara_propositions"][0]
        self.assertEqual(proposition["title"], "PL 10/2026")
        self.assertIn("transparência", proposition["plain_explanation"]["what_it_is"])
        self.assertIn("comissão", proposition["plain_explanation"]["next_step"])


class MediaPorDeputadoTests(TestCase):
    def test_media_por_deputado_usa_total_dividido_pelos_deputados_do_partido(self):
        user = get_user_model().objects.create_user(username="bia", password="senha-forte-123")
        client = APIClient()
        client.force_authenticate(user)
        source = Source.objects.create(name="Cota Parlamentar", publisher="Câmara")
        for dep, valor in (("1", "100000"), ("2", "300000")):
            make_evidence(
                source,
                {"agregado": True, "ano": "2026", "deputado_id": dep, "partido": "xyz", "uf": "RJ", "valor": valor},
                f"CD-CEAP-TOTAL-2026-{dep}",
            )
        data = client.get(reverse("stats-overview")).json()
        ponto = data["spending"]["public_spending_by_party_year"][0]["points"][0]
        self.assertEqual(ponto["deputies"], 2)
        self.assertEqual(ponto["average_per_deputy"], "200000.00")


class RastreioDeFontesTests(TestCase):
    def test_visao_de_fontes_traz_site_oficial_e_exemplo_com_hash(self):
        user = get_user_model().objects.create_user(username="cai", password="senha-forte-123")
        client = APIClient()
        client.force_authenticate(user)
        source = Source.objects.create(name="Fonte X", publisher="Órgão X", base_url="https://dados.exemplo.gov.br/")
        ev = make_evidence(source, {"a": 1}, "id-1")
        ev.source_url = "https://dados.exemplo.gov.br/registro/1"
        ev.save()
        fonte = next(f for f in client.get(reverse("stats-overview")).json()["sources_overview"] if f["name"] == "Fonte X")
        self.assertEqual(fonte["base_url"], "https://dados.exemplo.gov.br/")
        self.assertEqual(fonte["example"]["url"], "https://dados.exemplo.gov.br/registro/1")
        self.assertEqual(fonte["example"]["sha256"], ev.sha256)


class RastroTests(TestCase):
    def setUp(self):
        from .rastro import montar_rastro
        self.montar = montar_rastro

    def evid(self, fonte, ext, url, meta):
        source, _ = Source.objects.get_or_create(name=fonte, defaults={"publisher": "Órgão"})
        ev = make_evidence(source, {"x": ext}, ext)
        ev.source_url, ev.metadata, ev.external_id = url, meta, ext
        ev.save()
        return ev

    def test_proposicao_vira_ficha_de_tramitacao(self):
        r = self.montar(self.evid("Câmara dos Deputados — Proposições", "CD-PROPOSICAO-2429665",
                                  "https://dadosabertos.camara.leg.br/api/v2/proposicoes/2429665",
                                  {"summary": {"tipo": "REQ", "numero": "1353"}}))
        self.assertEqual(r["tipo_link"], "pagina")
        self.assertTrue(r["conferido"])
        self.assertTrue(r["pagina_url"].endswith("idProposicao=2429665"))
        self.assertEqual(r["campos"][0], {"campo": "tipo", "valor": "REQ"})

    def test_contrato_pncp_aponta_para_o_registro_exato(self):
        r = self.montar(self.evid("Portal Nacional de Contratações Públicas (PNCP)", "46599833000111-2-000786/2026",
                                  "https://pncp.gov.br/api/consulta/v1/contratos", {"summary": {}}))
        self.assertEqual(r["pagina_url"], "https://pncp.gov.br/app/contratos/46599833000111/2026/786")
        self.assertTrue(r["dado_url"].endswith("/orgaos/46599833000111/contratos/2026/786"))

    def test_fonte_so_com_api_avisa_que_e_dado_tecnico(self):
        r = self.montar(self.evid("Tesouro Nacional — SICONFI (entes declarantes)", "ENTE:3304003",
                                  "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/entes", {"summary": {"ente": "Piraí"}}))
        self.assertEqual(r["tipo_link"], "api")
        self.assertIn("dados técnicos", r["aviso"])

    def test_sancao_do_portal_nao_e_marcada_como_conferida(self):
        r = self.montar(self.evid("Portal da Transparência — CEIS", "CEIS:381039",
                                  "https://api.portaldatransparencia.gov.br/api-de-dados/ceis", {"summary": {"id": "381039"}}))
        self.assertFalse(r["conferido"])
        self.assertIn("não conferido", r["aviso_conferencia"])

    def test_nao_expoe_campos_sensiveis(self):
        r = self.montar(self.evid("Fonte Z", "z1", "https://x.gov.br/a", {"summary": {"cpf": "123", "nome": "N"}}))
        self.assertEqual([c["campo"] for c in r["campos"]], ["nome"])
