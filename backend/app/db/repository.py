from contextlib import asynccontextmanager
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool


class Repository:
    def __init__(self, url):
        self.pool = AsyncConnectionPool(url, min_size=1, max_size=8, open=False,
            kwargs={'autocommit': True, 'prepare_threshold': 0, 'row_factory': dict_row})

    async def rows(self, sql, params=()):
        async with self.pool.connection() as conn:
            cursor = await conn.execute(sql, params)
            return await cursor.fetchall()

    async def policies(self):
        return await self.rows('''select p.* from policies p where exists (
            select 1 from policy_documents d where d.policy_id=p.id and d.status='ready')
            order by p.name,p.version''')

    async def create_thread(self):
        return (await self.rows('insert into chat_threads default values returning *'))[0]

    async def thread_exists(self, thread_id):
        return bool(await self.rows('select id from chat_threads where id=%s', (thread_id,)))

    async def history(self, thread_id):
        return await self.rows('select * from chat_messages where thread_id=%s order by sequence', (thread_id,))

    async def save_turn(self, thread_id, question, answer, sources):
        # Save both messages and the thread timestamp atomically in one round trip.
        async with self.pool.connection() as conn:
            await conn.execute('''with inserted as (
                insert into chat_messages(thread_id,role,content,sources)
                values (%s,'user',%s,%s), (%s,'assistant',%s,%s) returning id)
                update chat_threads set updated_at=now() where id=%s''',
                (thread_id, question, Jsonb([]), thread_id, answer, Jsonb(sources), thread_id))


    async def hybrid(self, embedding, query, filters, count, rrf_k):
        return await self.rows('''select * from public.hybrid_search(
            %s::extensions.vector,%s,%s::uuid[],%s,%s::date,%s,%s)''',
            (str(embedding), query, filters.get('policy_ids') or None, filters.get('version'),
             filters.get('effective_date'), count, rrf_k))

    @asynccontextmanager
    async def thread_lock(self, thread_id):
        # Session advisory lock also protects threads across multiple API workers.
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                'select pg_try_advisory_lock(hashtextextended(%s,0)) as locked', (str(thread_id),))).fetchone()
            try:
                yield row['locked']
            finally:
                if row['locked']:
                    await conn.execute('select pg_advisory_unlock(hashtextextended(%s,0))', (str(thread_id),))
