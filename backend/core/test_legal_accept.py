from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from core.models import LegalAcceptance


class LegalAcceptTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("ana", password="x")
        self.client = APIClient()

    def test_requires_authentication(self):
        self.assertIn(self.client.post("/api/auth/legal-accept/", {"version": "v1"}, format="json").status_code, (401, 403))
        self.assertEqual(LegalAcceptance.objects.count(), 0)

    def test_records_version_and_date_for_user(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=self.user).key)
        resp = self.client.post("/api/auth/legal-accept/", {"version": "v1"}, format="json")
        self.assertEqual(resp.status_code, 201)
        item = LegalAcceptance.objects.get()
        self.assertEqual((item.user, item.version), (self.user, "v1"))
        self.assertIsNotNone(item.accepted_at)

    def test_rejects_empty_version(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=self.user).key)
        self.assertEqual(self.client.post("/api/auth/legal-accept/", {}, format="json").status_code, 400)
