import unittest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.config import settings


class APITests(unittest.TestCase):
    def setUp(self):
        self.cfg = settings()
        self.old = self.cfg.database_url
        self.cfg.database_url = ''  # These tests never access a real DB.
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.cfg.database_url = self.old

    def test_unconfigured_health_is_explicit(self):
        response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['configured'])

    def test_workflow_not_faked_without_services(self):
        self.assertEqual(self.client.get('/api/policies').status_code, 503)

    def test_ingestion_requires_infrastructure_secret(self):
        self.assertEqual(self.client.get('/api/admin/ingestions').status_code, 403)
