import asyncio
import unittest
from unittest.mock import AsyncMock

from backend.app.config import Settings
from backend.app.tools.retrieval import Retrieval


class RetrievalPerformanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_many_embeds_once_and_preserves_filters(self):
        embeddings, repo = AsyncMock(), AsyncMock()
        embeddings.query.return_value = [1.0]
        active = 0
        peak = 0

        async def hybrid(vector, query, filters, count, rrf_k):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            self.assertEqual(filters['version'], '1.0')
            self.assertEqual(filters['effective_date'], '2026-06-01')
            return [{'id': filters['policy_ids'][0], 'policy_id': filters['policy_ids'][0]}]

        repo.hybrid.side_effect = hybrid
        service = Retrieval(repo, embeddings, Settings(_env_file=None))
        result = await service.search_many('waiting', {'version': '1.0', 'effective_date': '2026-06-01'}, ['a', 'b'])
        embeddings.query.assert_awaited_once_with('waiting')
        self.assertEqual([row['id'] for row in result], ['a', 'b'])
        self.assertEqual(peak, 2)

    async def test_empty_policy_list_does_not_embed(self):
        embeddings, repo = AsyncMock(), AsyncMock()
        service = Retrieval(repo, embeddings, Settings(_env_file=None))
        self.assertEqual(await service.search_many('waiting', {}, []), [])
        embeddings.query.assert_not_awaited()

    async def test_fallback_reranking_does_not_serialize_network_calls(self):
        service = Retrieval(None, None, Settings(_env_file=None, rerank_fallback='model'))
        service._native_unavailable = True
        active = 0
        peak = 0

        async def model_rerank(query, candidates):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0.01)
            active -= 1
            return [{'id': candidates[0]['id'], 'score': 0.8}]

        service.model_rerank = model_rerank
        candidate = {'id': 'one', 'policy_id': 'a', 'content': 'Sample policy.'}
        result = await asyncio.gather(service.rerank('q', [candidate]), service.rerank('q', [candidate]))
        self.assertEqual(peak, 2)
        self.assertEqual([r[0]['id'] for r in result], ['one', 'one'])


class FastFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_rrf_fallback_uses_fused_order_without_model_scores(self):
        service = Retrieval(None, None, Settings(_env_file=None, rerank_fallback='rrf'))
        service._native_unavailable = True
        service.model_rerank = AsyncMock()
        candidates = [
            {'id': 'low', 'policy_id': 'a', 'content': 'second passage', 'score': 0.01},
            {'id': 'high', 'policy_id': 'b', 'content': 'first passage', 'score': 0.03}]
        result = await service.rerank('question', candidates)
        self.assertEqual([item['id'] for item in result], ['high', 'low'])
        self.assertNotIn('rerank_score', result[0])
        service.model_rerank.assert_not_awaited()

    async def test_explicit_policy_evidence_is_reserved(self):
        service = Retrieval(None, None, Settings(_env_file=None, rerank_fallback='rrf'))
        service._native_unavailable = True
        candidates = [{'id': str(i), 'policy_id': 'a', 'content': 'a', 'score': 0.03-i*0.001} for i in range(6)]
        candidates.append({'id': 'b', 'policy_id': 'b', 'content': 'b', 'score': 0.001})
        result = await service.rerank('question', candidates, ['a','b'])
        self.assertEqual({c['policy_id'] for c in result}, {'a','b'})
        self.assertLessEqual(len(result), 5)


class CacheAndDedupeTests(unittest.IsolatedAsyncioTestCase):
    async def test_unconfigured_cache_searches_directly(self):
        embeddings, repo = AsyncMock(), AsyncMock()
        async def embed(q):
            await asyncio.sleep(.01)
            return [1.0, 2.0]
        embeddings.query.side_effect = embed
        repo.hybrid.return_value = []
        service = Retrieval(repo, embeddings, Settings(_env_file=None))
        await asyncio.gather(service.search('exact query', {}), service.search('exact query', {}))
        await service.search('exact query', {'version':'1.0'})
        self.assertEqual(embeddings.query.await_count, 3)
        self.assertEqual(repo.hybrid.await_count, 3)

    async def test_failed_embedding_is_not_cached(self):
        embeddings, repo = AsyncMock(), AsyncMock()
        embeddings.query.side_effect = [RuntimeError('temporary'), [1.0]]
        repo.hybrid.return_value = []
        service = Retrieval(repo, embeddings, Settings(_env_file=None))
        with self.assertRaises(RuntimeError):
            await service.search('query', {})
        await service.search('query', {})
        self.assertEqual(embeddings.query.await_count, 2)

    async def test_deduplicates_only_within_same_policy_and_clause(self):
        service = Retrieval(None, None, Settings(_env_file=None, rerank_fallback='rrf'))
        service._native_unavailable = True
        rows = [{'id':'a1','policy_id':'a','version':'v1','clause':'1','content':'same text','score':.03},
                {'id':'a2','policy_id':'a','version':'v1','clause':'1','content':'same   text','score':.02},
                {'id':'b1','policy_id':'b','version':'v1','clause':'1','content':'same text','score':.01},
                {'id':'a3','policy_id':'a','version':'v1','clause':'2','content':'same text','score':.005}]
        result = await service.rerank('same', rows, ['a','b'])
        self.assertEqual({x['id'] for x in result}, {'a1','b1','a3'})

    async def test_lexical_rerank_is_not_claimed_as_probability(self):
        service = Retrieval(None, None, Settings(_env_file=None, rerank_fallback='lexical'))
        service._native_unavailable = True
        rows = [{'id':'a','policy_id':'a','content':'flood damage','score':.03},
                {'id':'b','policy_id':'b','content':'cyber ransomware security','score':.029}]
        result = await service.rerank('cyber ransomware', rows)
        self.assertEqual(result[0]['id'], 'b')
        self.assertNotIn('rerank_score', result[0])


class CatalogComparisonTests(unittest.IsolatedAsyncioTestCase):
    async def test_distinct_plans_in_same_category_count_for_comparison(self):
        from tests.test_workflow import dependencies, EVIDENCE, POLICY
        from backend.app.schemas import GroundedAnswer, Claim, QueryPlan
        from backend.app.agents.policy import build_agent
        from langgraph.checkpoint.memory import InMemorySaver
        retrieval, generation, safety = dependencies()
        a = {**EVIDENCE, 'id':'a', 'policy_id':POLICY, 'clause':'MOT-001'}
        b = {**EVIDENCE, 'id':'b', 'policy_id':POLICY, 'clause':'MOT-002'}
        retrieval.rerank.return_value = [a,b]
        generation.understand.return_value = QueryPlan(query='compare',intent='comparison')
        generation.generate.return_value = GroundedAnswer(insufficient=False,claims=[
          Claim(text='Option one',source_id='a',quote=EVIDENCE['content']),
          Claim(text='Option two',source_id='b',quote=EVIDENCE['content'])])
        graph=build_agent(retrieval,generation,safety,InMemorySaver())
        result=await graph.ainvoke({'question':'compare','filters':{'policy_ids':[POLICY]}}, {'configurable':{'thread_id':'catalog'}})
        self.assertEqual(len(result['sources']),2)

    async def test_clarification_without_evidence_claims(self):
        from tests.test_workflow import dependencies, POLICY
        from backend.app.schemas import GroundedAnswer
        from backend.app.agents.policy import build_agent
        from langgraph.checkpoint.memory import InMemorySaver
        retrieval,generation,safety=dependencies()
        generation.generate.return_value=GroundedAnswer(insufficient=True,claims=[],clarification='What coverage do you need?')
        graph=build_agent(retrieval,generation,safety,InMemorySaver())
        result=await graph.ainvoke({'question':'Recommend','filters':{'policy_ids':[POLICY]}},{'configurable':{'thread_id':'clarify'}})
        self.assertEqual(result['answer'], 'I do not have sufficient evidence in the available policy documents to answer that question.')
        self.assertEqual(result['sources'],[])

    async def test_clarification_must_be_a_question_and_indicate_insufficient(self):
        from tests.test_workflow import dependencies, POLICY
        from backend.app.schemas import GroundedAnswer
        from backend.app.agents.policy import build_agent
        from backend.app.services.safety import INSUFFICIENT
        from langgraph.checkpoint.memory import InMemorySaver
        for insufficient, clarification in [(True, 'Coverage is approved.'), (False, 'Which cover do you need?'), (True, '  ')]:
            retrieval,generation,safety=dependencies()
            generation.generate.return_value=GroundedAnswer(insufficient=insufficient,claims=[],clarification=clarification)
            graph=build_agent(retrieval,generation,safety,InMemorySaver())
            result=await graph.ainvoke({'question':'Recommend','filters':{'policy_ids':[POLICY]}},{'configurable':{'thread_id':'bad'}})
            self.assertEqual(result['answer'],INSUFFICIENT)
