from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient


class ExpiringTokenAuthenticationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="token-user", password="test-pass")
        self.token = Token.objects.create(user=self.user)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_valid_token_authenticates(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "token-user")

    @override_settings(NEXO_TOKEN_TTL_SECONDS=3600)
    def test_expired_token_is_rejected_and_revoked(self):
        Token.objects.filter(pk=self.token.pk).update(created=timezone.now() - timedelta(hours=2))
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Token.objects.filter(pk=self.token.pk).exists())

    @override_settings(NEXO_TOKEN_TTL_SECONDS=3600)
    def test_token_within_lifetime_is_accepted(self):
        Token.objects.filter(pk=self.token.pk).update(created=timezone.now() - timedelta(minutes=30))
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 200)
