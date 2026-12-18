"""Ingest the four explicitly synthetic P&C catalogs. Run from repository root.

Embeddings and private uploads are staged before the transaction replaces the
old demo policy documents. CSV rows are indexed independently (CSV line numbers).
"""
import asyncio
import csv
import hashlib
import io
import sys
from pathlib import Path

import httpx
from .app.config import settings
from .app.db.repository import Repository
from .app.services.embeddings import Embeddings

ROOT = Path('pc_insurance_demo_datasets')
FILES = {
    '01_motor_auto.csv': 'DEMO P&C Motor and Auto Catalog',
    '02_homeowners_renters.csv': 'DEMO P&C Homeowners and Renters Catalog',
    '03_commercial_business.csv': 'DEMO P&C Commercial and Business Catalog',
    '04_general_umbrella_liability.csv': 'DEMO P&C General and Umbrella Liability Catalog',
}
OLD_NAMES = ('DEMO Essential Care', 'DEMO Family Shield')


def read_catalogs():
    catalogs = []
    for filename, name in FILES.items():
        data = (ROOT / filename).read_bytes()
        rows = list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline='')))
        if len(rows) != 12 or any('FICTIONAL DEMO ONLY' not in r.get('synthetic_notice', '') for r in rows):
            raise ValueError('Invalid or non-synthetic catalog: ' + filename)
        if len({r['policy_id'] for r in rows}) != len(rows):
            raise ValueError('Duplicate policy ID: ' + filename)
        chunks = []
        for line, row in enumerate(rows, start=2):
            text = 'SYNTHETIC FICTIONAL POLICY CATALOG. Each policy record is an independent fictional product.\n'
            text += '\n'.join(f'{key.replace("_", " ").title()}: {value}' for key, value in row.items())
            chunks.append({'line': line, 'id': row['policy_id'], 'text': text})
        digest = hashlib.sha256(data).hexdigest()
        catalogs.append({'filename': filename, 'name': name, 'data': data, 'digest': digest,
                         'storage_path': 'pc-catalogs/' + digest + '.csv', 'chunks': chunks})
    return catalogs


async def main():
    cfg = settings()
    catalogs = read_catalogs()
    vectors = await Embeddings(cfg.openai_api_key, cfg.openai_base_url, cfg.openai_embedding_model).documents(
        [chunk['text'] for cat in catalogs for chunk in cat['chunks']])
    print('staged', len(vectors), 'vectors for', len(catalogs), 'catalogs', flush=True)
    async with httpx.AsyncClient(timeout=90) as client:
        url = cfg.supabase_url.rstrip('/')
        headers = cfg.supabase_headers
        bucket = await client.get(f'{url}/storage/v1/bucket/{cfg.storage_bucket}', headers=headers)
        bucket.raise_for_status()
        config = bucket.json()
        if config.get('public'):
            raise ValueError('Policy bucket must remain private')
        allowed = config.get('allowed_mime_types') or []
        if 'text/csv' not in allowed:
            update = await client.put(f'{url}/storage/v1/bucket/{cfg.storage_bucket}', headers=headers,
                json={'public': False, 'file_size_limit': config.get('file_size_limit') or 20971520,
                      'allowed_mime_types': sorted(set(allowed + ['text/csv']))})
            update.raise_for_status()
        for cat in catalogs:
            response = await client.post(f'{url}/storage/v1/object/{cfg.storage_bucket}/{cat["storage_path"]}',
                headers={**headers, 'Content-Type': 'text/csv', 'x-upsert': 'true'}, content=cat['data'])
            response.raise_for_status()
            check = await client.get(f'{url}/storage/v1/object/{cfg.storage_bucket}/{cat["storage_path"]}', headers=headers)
            check.raise_for_status()
            if hashlib.sha256(check.content).hexdigest() != cat['digest']:
                raise ValueError('Uploaded catalog integrity mismatch')
        print('uploaded and verified four private source files', flush=True)
        repo = Repository(cfg.database_url)
        await repo.pool.open(wait=True)
        old_paths = []
        try:
            async with repo.pool.connection() as conn, conn.transaction():
                old = await (await conn.execute('''select d.id,d.storage_path from policy_documents d
                    join policies p on p.id=d.policy_id where p.name=any(%s) and p.version='1.0'
                    and p.synthetic=true for update of d''', (list(OLD_NAMES),))).fetchall()
                old_paths = [r['storage_path'] for r in old]
                old_ids = [r['id'] for r in old]
                offset = 0
                for cat in catalogs:
                    policy = await (await conn.execute('''insert into policies(name,version,effective_from,synthetic)
                        values (%s,'1.0','2026-01-01',true) on conflict(name,version) do update
                        set name=excluded.name returning id,synthetic,effective_from''', (cat['name'],))).fetchone()
                    if not policy['synthetic'] or str(policy['effective_from']) != '2026-01-01':
                        raise ValueError('Catalog policy metadata conflict')
                    existing = await (await conn.execute('select id,policy_id from policy_documents where content_hash=%s', (cat['digest'],))).fetchone()
                    if existing:
                        if existing['policy_id'] != policy['id']: raise ValueError('Catalog hash already attached to another policy')
                        doc_id = existing['id']
                        await conn.execute('delete from document_chunks where document_id=%s', (doc_id,))
                    else:
                        doc_id = (await (await conn.execute('''insert into policy_documents(policy_id,storage_path,content_hash,status)
                            values (%s,%s,%s,'processing') returning id''',
                            (policy['id'],cat['storage_path'],cat['digest']))).fetchone())['id']
                    async with conn.cursor() as cursor:
                        await cursor.executemany('''insert into document_chunks(document_id,ordinal,page_number,
                            section_heading,clause,content,embedding) values (%s,%s,%s,%s,%s,%s,%s::extensions.vector)''',
                            [(doc_id,i,c['line'],cat['filename'],c['id'],c['text'],str(vectors[offset+i]))
                             for i,c in enumerate(cat['chunks'])])
                    offset += len(cat['chunks'])
                    await conn.execute("update policy_documents set status='ready',storage_path=%s,page_count=null where id=%s", (cat['storage_path'],doc_id))
                if old_ids:
                    await conn.execute('update ingestion_jobs set document_id=null where document_id=any(%s)', (old_ids,))
                    await conn.execute('delete from policy_documents where id=any(%s)', (old_ids,))
                print('transaction staged 48 new chunks and removed', len(old_ids), 'old health documents', flush=True)
            counts = await repo.rows('''select p.name, count(c.id) as chunks from policies p join policy_documents d on d.policy_id=p.id
                join document_chunks c on c.document_id=d.id where p.name=any(%s) and d.status='ready' group by p.name''',
                (list(FILES.values()),))
            if len(counts) != 4 or sum(r['chunks'] for r in counts) != 48:
                raise ValueError('Post-commit catalog verification failed')
            print('verified four catalogs and 48 indexed records', flush=True)
            for old_path in old_paths:
                delete = await client.request('DELETE', f'{url}/storage/v1/object/{cfg.storage_bucket}',
                    headers=headers, json={'prefixes':[old_path]})
                delete.raise_for_status()
            print('removed', len(old_paths), 'old private PDF objects', flush=True)
        finally:
            await repo.pool.close()


if __name__ == '__main__':
    if sys.platform == 'win32': asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
