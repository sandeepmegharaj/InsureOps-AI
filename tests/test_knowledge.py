import unittest
from unittest.mock import AsyncMock, patch
from backend.app.services.knowledge import list_knowledge, local_policy_filenames


class KnowledgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_safe_metadata_only_and_verified_filename(self):
        repo = AsyncMock()
        repo.rows.return_value = [{'id':'document', 'policy_id':'policy', 'name':'Demo',
            'version':'1', 'effective_from':'2026-01-01', 'synthetic':True, 'status':'ready',
            'page_count':2, 'chunk_count':4, 'content_hash':'known',
            'storage_path':'private.pdf', 'secret':'private'}]
        with patch('backend.app.services.knowledge.local_policy_filenames', return_value={'known':'policy.pdf'}):
            result = await list_knowledge(repo)
        self.assertEqual(result[0]['filename'], 'policy.pdf')
        self.assertEqual(result[0]['chunk_count'], 4)
        self.assertNotIn('content_hash', result[0])
        self.assertNotIn('storage_path', result[0])
        self.assertNotIn('secret', result[0])

    async def test_unknown_hash_has_no_invented_filename(self):
        repo = AsyncMock()
        repo.rows.return_value = [{'id':'d', 'policy_id':'p', 'name':'Policy', 'version':'1',
            'effective_from':'2026-01-01', 'synthetic':True, 'status':'ready',
            'page_count':1, 'chunk_count':1, 'content_hash':'unknown'}]
        with patch('backend.app.services.knowledge.local_policy_filenames', return_value={}):
            result = await list_knowledge(repo)
        self.assertIsNone(result[0]['filename'])


class KnowledgeEndpointTests(unittest.TestCase):
    def test_endpoint_exposes_only_inventory_fields(self):
        from fastapi.testclient import TestClient
        from backend.app.main import app, services
        repo = AsyncMock()
        repo.rows.return_value = [{'id':'d', 'policy_id':'p', 'name':'Demo', 'version':'1',
            'effective_from':'2026-01-01', 'synthetic':True, 'status':'ready',
            'page_count':2, 'chunk_count':4, 'content_hash':'known', 'storage_path':'private'}]
        app.dependency_overrides[services] = lambda: {'repo': repo}
        try:
            with patch('backend.app.services.knowledge.local_policy_filenames', return_value={'known':'policy.pdf'}):
                result = TestClient(app).get('/api/knowledge')
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()[0]['filename'], 'policy.pdf')
            self.assertNotIn('storage_path', result.json()[0])
            self.assertNotIn('content_hash', result.json()[0])
        finally:
            app.dependency_overrides.pop(services, None)
