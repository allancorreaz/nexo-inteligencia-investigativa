from django.test import TestCase
from rest_framework.test import APIClient

class HealthEndpointTests(TestCase):
    def test_health_reports_application_and_database(self):
        response = APIClient().get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["application"], "NEXO")
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")

class DataApiPermissionTests(TestCase):
    def test_sources_require_authentication(self):
        response = APIClient().get("/api/sources/")
        self.assertEqual(response.status_code, 401)

    def test_evidence_requires_authentication(self):
        response = APIClient().get("/api/evidence/")
        self.assertEqual(response.status_code, 401)
