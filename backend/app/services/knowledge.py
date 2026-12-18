"""Safe metadata for the policy knowledge inventory."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def local_policy_filenames():
    """Match supplied demo filenames by content; never return a filesystem path."""
    root = Path(__file__).resolve().parents[3] / 'demo_data' / 'star_health'
    try:
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        manifest = {}
    if manifest.get('dataset_type') != 'entirely_synthetic':
        manifest = {}
    matched = {}
    for item in manifest.get('policies', []):
        try:
            file = (root / item['path']).resolve()
            if not file.is_relative_to((root / 'policies').resolve()) or file.suffix.lower() != '.pdf':
                continue
            if file.stat().st_size > 20 * 1024 * 1024:
                continue
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            matched[digest] = file.name
        except (OSError, KeyError, TypeError, ValueError):
            continue
    catalog_root = Path(__file__).resolve().parents[3] / 'pc_insurance_demo_datasets'
    for filename in ('01_motor_auto.csv', '02_homeowners_renters.csv',
                     '03_commercial_business.csv', '04_general_umbrella_liability.csv'):
        try:
            file = catalog_root / filename
            if file.stat().st_size <= 20 * 1024 * 1024:
                matched[hashlib.sha256(file.read_bytes()).hexdigest()] = filename
        except OSError:
            continue
    return matched


async def list_knowledge(repo):
    rows = await repo.rows("""select d.id, p.id as policy_id, p.name, p.version, p.effective_from,
        p.synthetic, d.status, d.page_count, d.content_hash, count(c.id)::integer as chunk_count
        from public.policy_documents d join public.policies p on p.id = d.policy_id
        left join public.document_chunks c on c.document_id = d.id
        where p.synthetic or d.source_url is not null
        group by d.id, p.id order by p.name, p.version, d.created_at""")
    import asyncio
    filenames = await asyncio.to_thread(local_policy_filenames)
    safe_fields = ('id', 'policy_id', 'name', 'version', 'effective_from', 'synthetic',
                   'status', 'page_count', 'chunk_count')
    return [{**{field: row[field] for field in safe_fields},
             'filename': filenames.get(row['content_hash'])} for row in rows]
