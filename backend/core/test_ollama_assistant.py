from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Alert,
    AnalysisRule,
    AnalysisRun,
    Entity,
    EntityIdentifier,
    Evidence,
    Relationship,
    Source,
)
from .ollama_client import OllamaUnavailable

URL = "/api/ai/assistant/"


@override_settings(NEXO_OLLAMA_ENABLED=True, NEXO_OLLAMA_MODEL="llama3.1:8b")
class OllamaAssistantApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="ai-reader", password="test-password-123"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    @patch("core.ai_views.chat_with_ollama", return_value="Resposta do modelo local.")
    def test_enabled_returns_answer_and_sends_system_rules(self, mock_chat):
        response = self.client.post(URL, {"question": "O que você sabe?"}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["answer"], "Resposta do modelo local.")
        self.assertEqual(response.data["model"], "llama3.1:8b")
        messages = mock_chat.call_args.args[0]
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("Correlação não é prova", messages[0]["content"])
        self.assertIn("cite a evidência", messages[0]["content"])
        self.assertIn("O que você sabe?", messages[1]["content"])

    @override_settings(NEXO_OLLAMA_ENABLED=False)
    @patch("core.ai_views.chat_with_ollama")
    def test_disabled_returns_503_without_calling_ollama(self, mock_chat):
        response = self.client.post(URL, {"question": "Olá?"}, format="json")

        self.assertEqual(response.status_code, 503)
        self.assertIn("desabilitado", response.data["detail"])
        mock_chat.assert_not_called()

    @patch(
        "core.ai_views.chat_with_ollama",
        side_effect=OllamaUnavailable("connection refused em 127.0.0.1:11434"),
    )
    def test_unavailable_returns_503_without_internal_details(self, mock_chat):
        response = self.client.post(URL, {"question": "Olá?"}, format="json")

        self.assertEqual(response.status_code, 503)
        self.assertIn("indisponível", response.data["detail"])
        self.assertNotIn("127.0.0.1", response.data["detail"])
        self.assertNotIn("connection refused", response.data["detail"])

    def test_requires_authentication(self):
        anonymous = APIClient()
        response = anonymous.post(URL, {"question": "Olá?"}, format="json")
        self.assertIn(response.status_code, (401, 403))

    @patch("core.ai_views.chat_with_ollama")
    def test_missing_question_returns_400(self, mock_chat):
        response = self.client.post(URL, {}, format="json")
        self.assertEqual(response.status_code, 400)
        mock_chat.assert_not_called()

    @patch("core.ai_views.chat_with_ollama", return_value="ok")
    def test_unknown_entity_returns_404(self, mock_chat):
        response = self.client.post(
            URL,
            {
                "question": "Quem é?",
                "entity_id": "00000000-0000-4000-8000-000000000001",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        mock_chat.assert_not_called()

    @patch("core.ai_views.chat_with_ollama", return_value="Resumo com fonte citada.")
    def test_entity_context_is_summarized_without_raw_payload(self, mock_chat):
        source = Source.objects.create(name="PNCP")
        evidence = Evidence.objects.create(
            source=source,
            external_id="CONTRATO-1",
            source_url="https://pncp.gov.br/exemplo/1",
            collected_at=timezone.now(),
            sha256="a" * 64,
            metadata={"record": {"segredo_bruto": "NAO_DEVE_VAZAR"}},
        )
        company = Entity.objects.create(
            entity_type=Entity.Type.COMPANY, name="Empresa Exemplo LTDA"
        )
        body = Entity.objects.create(
            entity_type=Entity.Type.PUBLIC_BODY, name="Prefeitura Exemplo"
        )
        EntityIdentifier.objects.create(
            entity=company,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value="00.000.000/0001-00",
            issuer="Receita Federal",
            source_evidence=evidence,
        )
        relationship = Relationship.objects.create(
            source_entity=company,
            target_entity=body,
            relationship_type="fornecedor_de",
            status=Relationship.Status.OBSERVED,
        )
        relationship.evidence.add(evidence)
        rule = AnalysisRule.objects.create(
            key="ai-test-rule",
            name="Regra de teste",
            purpose="Teste",
            method="Teste",
            limitations="Teste",
        )
        run = AnalysisRun.objects.create(rule=rule, status=AnalysisRun.Status.SUCCEEDED)
        alert = Alert.objects.create(
            rule=rule,
            analysis_run=run,
            title="Múltiplos contratos",
            summary="Fornecedor com vários contratos no órgão.",
            rationale="Teste",
            limitations="Não representa conclusão.",
            severity=AnalysisRule.Severity.INFO,
        )
        alert.entities.add(company)
        alert.evidence.add(evidence)

        response = self.client.post(
            URL,
            {"question": "Resuma esta empresa.", "entity_id": str(company.id)},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["context"]["entity_id"], str(company.id))
        user_content = mock_chat.call_args.args[0][1]["content"]
        self.assertIn("Empresa Exemplo LTDA", user_content)
        self.assertIn("00.000.000/0001-00", user_content)
        self.assertIn("Prefeitura Exemplo", user_content)
        self.assertIn("fornecedor_de", user_content)
        self.assertIn("Múltiplos contratos", user_content)
        self.assertIn("fonte: PNCP", user_content)
        self.assertIn("https://pncp.gov.br/exemplo/1", user_content)
        # Payload bruto da evidência nunca entra no contexto.
        self.assertNotIn("NAO_DEVE_VAZAR", user_content)
        self.assertNotIn("segredo_bruto", user_content)
