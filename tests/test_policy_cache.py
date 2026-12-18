import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from backend.app.services.policy_cache import PolicySearchCache
from backend.app.tools.retrieval import Retrieval


class PolicyCacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = SimpleNamespace(upstash_redis_rest_url='https://example.test',
            upstash_redis_rest_token='token', policy_cache_version='v1', hybrid_candidates=20, rrf_k=60)
        self.cache = PolicySearchCache(self.settings)

    async def test_keys_include_version_filters_and_normalized_query(self):
        key = self.cache.key(' Motor  Cover ', {'type': 'motor'})
        self.assertEqual(key, self.cache.key('motor cover', {'type': 'motor'}))
        self.assertNotEqual(key, self.cache.key('motor cover', {'type': 'home'}))
        self.cache.version = 'v2'
        self.assertNotEqual(key, self.cache.key('motor cover', {'type': 'motor'}))

    async def test_cache_write_is_compact_and_expires(self):
        self.cache._command = AsyncMock(return_value='OK')
        await self.cache.set('question', {}, [{'id': '1', 'policy_id': '2', 'content': 'text',
                                             'score': 0.5, 'embedding': [1, 2]}])
        command = self.cache._command.await_args.args[0]
        self.assertEqual(command[-2:], ['EX', 86400])
        self.assertNotIn('embedding', command[2])

    async def test_hit_skips_embedding_and_retrieval(self):
        repo = SimpleNamespace(hybrid=AsyncMock())
        embeddings = SimpleNamespace(query=AsyncMock())
        retrieval = Retrieval(repo, embeddings, self.settings)
        expected = [{'id': '1', 'policy_id': '2', 'content': 'text'}]
        retrieval.cache.get = AsyncMock(return_value=expected)
        self.assertEqual(await retrieval.search('motor', {}), expected)
        embeddings.query.assert_not_awaited()
        repo.hybrid.assert_not_awaited()

    async def test_miss_searches_when_cache_unavailable(self):
        self.settings.upstash_redis_rest_url = ''
        repo = SimpleNamespace(hybrid=AsyncMock(return_value=[{'id': 1, 'policy_id': 2, 'content': 'text'}]))
        embeddings = SimpleNamespace(query=AsyncMock(return_value=[0.1]))
        retrieval = Retrieval(repo, embeddings, self.settings)
        self.assertEqual((await retrieval.search('motor', {}))[0]['id'], '1')
        embeddings.query.assert_awaited_once()
        repo.hybrid.assert_awaited_once()
