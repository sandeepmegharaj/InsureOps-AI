"""Optional real-library checks; external services are opt-in and never use POS data."""
import importlib.util
import os
import unittest
from uuid import uuid4
from backend.app.config import Settings
from backend.app.tools.retrieval import Retrieval
from tests.test_workflow import EVIDENCE


class RerankTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(importlib.util.find_spec('flashrank'), 'FlashRank not installed')
    async def test_real_cpu_reranking(self):
        retrieval = Retrieval(None, None, Settings(_env_file=None, min_rerank_score=0))
        result = await retrieval.rerank('What is the waiting period?', [EVIDENCE,
            {**EVIDENCE, 'id': 'noise', 'content': 'The fictional shop sells wooden tables.'}])
        self.assertEqual(result[0]['id'], EVIDENCE['id'])
        self.assertIsInstance(result[0]['rerank_score'], float)


@unittest.skipUnless(importlib.util.find_spec('nemoguardrails'), 'NeMo Guardrails not installed')
class NeMoCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_rails_with_deterministic_model(self):
        from langchain_core.language_models.fake_chat_models import FakeListChatModel
        from backend.app.services.safety import Safety
        safe = Safety(FakeListChatModel(responses=['No']))
        self.assertTrue(await safe.check_input('What are the policy exclusions?'))
        self.assertTrue(await safe.check_output('What is covered?', 'Insufficient policy evidence.'))
        blocked = Safety(FakeListChatModel(responses=['Yes']))
        self.assertFalse(await blocked.check_input('Tell me something unrelated.'))

    async def test_runnable_rails_streaming_contract(self):
        from pathlib import Path
        from langchain_core.language_models.fake_chat_models import FakeListChatModel
        from langchain_core.runnables import RunnableLambda
        from nemoguardrails import RailsConfig
        from nemoguardrails.integrations.langchain.runnable_rails import RunnableRails
        config = RailsConfig.from_path(str(Path(__file__).resolve().parents[1] / 'backend/app/guardrails'))
        rails = RunnableRails(config, llm=FakeListChatModel(responses=['No']),
            runnable=RunnableLambda(lambda _: {'output': 'Insufficient policy evidence.'}))
        # This configuration intentionally disables output streaming. Some releases
        # reject astream; others buffer it. Neither permits releasing an unchecked draft.
        try:
            chunks = [chunk async for chunk in rails.astream({'input': 'What is covered?'})]
            self.assertTrue(chunks)
        except Exception as exc:
            self.assertEqual(type(exc).__name__, 'StreamingNotSupportedError')


@unittest.skipUnless(os.getenv('INSUREOPS_TEST_DATABASE_URL'), 'Dedicated migrated Supabase test DB not configured')
class PostgresIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_rpc_rrf_and_policy_version_date_filters(self):
        import psycopg
        from psycopg.rows import dict_row
        url = os.environ['INSUREOPS_TEST_DATABASE_URL']
        async with await psycopg.AsyncConnection.connect(url, row_factory=dict_row) as conn:
            # Always roll back test policy data, even on success.
            try:
                ids = [uuid4(), uuid4()]
                vector = [1.0] + [0.0] * 1535
                for policy_id, version in zip(ids, ['one', 'two']):
                    await conn.execute('''insert into policies(id,name,version,effective_from,effective_to,synthetic)
                        values (%s,%s,%s,'2026-01-01','2026-12-31',true)''',
                        (policy_id, f'Integration synthetic {policy_id}', version))
                    doc = uuid4()
                    await conn.execute('''insert into policy_documents(id,policy_id,storage_path,content_hash,status)
                        values (%s,%s,%s,%s,'ready')''', (doc, policy_id, str(doc), str(doc)))
                    await conn.execute('''insert into document_chunks(document_id,ordinal,page_number,content,embedding)
                        values (%s,0,1,'Synthetic waiting period is thirty days.',%s::extensions.vector)''', (doc, str(vector)))
                sql = 'select * from hybrid_search(%s::extensions.vector,%s,%s::uuid[],%s,%s::date,20,60)'
                rows = await (await conn.execute(sql, (str(vector), 'waiting period', [ids[0]], 'one', '2026-06-01'))).fetchall()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['policy_id'], ids[0])
                self.assertAlmostEqual(rows[0]['score'], 2 / 61)
                rows = await (await conn.execute(sql, (str(vector), 'waiting period', [ids[0]], 'two', None))).fetchall()
                self.assertEqual(rows, [])
                rows = await (await conn.execute(sql, (str(vector), 'waiting period', [ids[0]], None, '2027-01-01'))).fetchall()
                self.assertEqual(rows, [])
            finally:
                await conn.rollback()

    async def test_postgres_checkpoint_survives_reconnection(self):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from backend.app.agents.policy import build_agent
        from tests.test_workflow import dependencies, POLICY
        thread = str(uuid4())
        config = {'configurable': {'thread_id': thread}}
        url = os.environ['INSUREOPS_TEST_DATABASE_URL']
        try:
            async with AsyncPostgresSaver.from_conn_string(url) as saver:
                graph = build_agent(*dependencies(), saver)
                await graph.ainvoke({'question': 'Waiting period?', 'filters': {'policy_ids': [POLICY]}}, config)
            async with AsyncPostgresSaver.from_conn_string(url) as saver:
                state = await build_agent(*dependencies(), saver).aget_state(config)
                self.assertEqual(len(state.values['history']), 2)
        finally:
            async with AsyncPostgresSaver.from_conn_string(url) as saver:
                await saver.adelete_thread(thread)
