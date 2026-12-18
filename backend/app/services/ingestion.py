import asyncio
import httpx
from .documents import extract_pdf, chunk_pages, content_hash


class Ingestion:
    def __init__(self, repo, embeddings, settings):
        self.repo, self.embeddings, self.settings = repo, embeddings, settings

    async def ingest(self, data, metadata):
        pages, review = await asyncio.to_thread(extract_pdf, data, self.settings.max_pdf_mb * 1024 * 1024)
        digest = content_hash(data)
        job = (await self.repo.rows("insert into ingestion_jobs(status) values ('processing') returning id"))[0]['id']
        document_id = None
        try:
            # Serialize duplicate ingestion without keeping a long-running transaction open.
            async with self.repo.thread_lock(digest) as acquired:
                if not acquired:
                    await self.finish(job, 'duplicate', 'This document is already being processed')
                    return await self.status(job)
                existing = await self.repo.rows('select * from policy_documents where content_hash=%s', (digest,))
                if existing and existing[0]['status'] != 'failed':
                    await self.finish(job, 'duplicate', 'Content hash already exists', existing[0]['id'])
                    return await self.status(job)
                if existing:
                    document_id = existing[0]['id']
                    policy_id = existing[0]['policy_id']
                    await self.repo.rows("update policy_documents set status='processing' where id=%s returning id", (document_id,))
                else:
                    policy = (await self.repo.rows('''insert into policies(name,version,effective_from,effective_to,synthetic)
                        values (%s,%s,%s,%s,%s) on conflict(name,version) do update set name=excluded.name returning *''',
                        (metadata.name, metadata.version, metadata.effective_from, metadata.effective_to, metadata.synthetic)))[0]
                    if (policy['effective_from'], policy['effective_to'], policy['synthetic']) != (
                        metadata.effective_from, metadata.effective_to, metadata.synthetic):
                        raise ValueError('Existing policy version has different metadata')
                    policy_id = policy['id']
                    document_id = (await self.repo.rows('''insert into policy_documents
                        (policy_id,source_url,storage_path,content_hash,status,page_count)
                        values (%s,%s,%s,%s,'processing',%s) returning id''',
                        (policy_id, str(metadata.source_url) if metadata.source_url else None,
                         f'{digest}.pdf', digest, len(pages) or None)))[0]['id']
                await self.repo.rows('update ingestion_jobs set document_id=%s where id=%s returning id', (document_id, job))
                async with httpx.AsyncClient(timeout=90) as client:
                    response = await client.post(
                        f'{self.settings.supabase_url.rstrip("/")}/storage/v1/object/{self.settings.storage_bucket}/{digest}.pdf',
                        headers={**self.settings.supabase_headers,
                                 'Content-Type': 'application/pdf', 'x-upsert': 'true'}, content=data)
                    response.raise_for_status()
                if review:
                    await self.repo.rows("update policy_documents set status='review_required' where id=%s returning id", (document_id,))
                    await self.finish(job, 'review_required', review, document_id)
                    return await self.status(job)
                chunks = chunk_pages(pages, self.settings.chunk_size, self.settings.chunk_overlap)
                if not chunks:
                    raise ValueError('No usable text chunks')
                vectors = []
                for start in range(0, len(chunks), 64):
                    vectors.extend(await self.embeddings.documents([c['content'] for c in chunks[start:start + 64]]))
                async with self.repo.pool.connection() as conn, conn.transaction():
                    await conn.execute('delete from document_chunks where document_id=%s', (document_id,))
                    async with conn.cursor() as cursor:
                        await cursor.executemany('''insert into document_chunks
                            (document_id,ordinal,page_number,section_heading,clause,content,embedding)
                            values (%s,%s,%s,%s,%s,%s,%s::extensions.vector)''',
                            [(document_id, c['ordinal'], c['page_number'], c['section_heading'], c['clause'],
                              c['content'], str(v)) for c, v in zip(chunks, vectors, strict=True)])
                    await conn.execute("update policy_documents set status='ready' where id=%s", (document_id,))
                await self.finish(job, 'ready', f'{len(chunks)} chunks indexed', document_id)
        except Exception:
            if document_id:
                await self.repo.rows("update policy_documents set status='failed' where id=%s returning id", (document_id,))
            await self.finish(job, 'failed', 'Ingestion failed. Check configuration and retry the PDF.', document_id)
            raise
        return await self.status(job)

    async def finish(self, job, status, detail, document_id=None):
        await self.repo.rows('update ingestion_jobs set status=%s,detail=%s,document_id=%s where id=%s returning id',
                             (status, detail, document_id, job))

    async def status(self, job):
        rows = await self.repo.rows('select * from ingestion_jobs where id=%s', (job,))
        return rows[0] if rows else None
