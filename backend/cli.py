"""Trusted local operations. Run from repository root: python -m backend.cli --help."""
import argparse
import asyncio
import json
import sys
from pathlib import Path
from .app.config import settings


async def run(args):
    from .app.db.repository import Repository
    cfg = settings()
    if not cfg.ready:
        raise SystemExit('Configure the backend variables in .env first.')
    if args.command == 'setup-checkpoints':
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        async with AsyncPostgresSaver.from_conn_string(cfg.database_url) as saver:
            await saver.setup()
        # Checkpoint tables are internal: no public REST access.
        repo = Repository(cfg.database_url)
        await repo.pool.open(wait=True)
        try:
            async with repo.pool.connection() as conn:
                for table in ['checkpoints', 'checkpoint_blobs', 'checkpoint_writes', 'checkpoint_migrations']:
                    await conn.execute(f'alter table public.{table} enable row level security')
                    await conn.execute(f'revoke all on public.{table} from anon, authenticated')
        finally:
            await repo.pool.close()
        print('Checkpoint tables initialized and public access disabled.')
        return
    from .app.schemas import PolicyMetadata
    from .app.services.embeddings import Embeddings
    from .app.services.ingestion import Ingestion
    metadata = PolicyMetadata.model_validate_json(Path(args.metadata).read_text(encoding='utf-8'))
    path = Path(args.pdf)
    if path.suffix.lower() != '.pdf' or path.stat().st_size > cfg.max_pdf_mb * 1024 * 1024:
        raise SystemExit('Expected a PDF within the size limit.')
    repo = Repository(cfg.database_url)
    await repo.pool.open(wait=True)
    try:
        embeddings = Embeddings(cfg.openai_api_key, cfg.openai_base_url, cfg.openai_embedding_model)
        result = await Ingestion(repo, embeddings, cfg).ingest(path.read_bytes(), metadata)
        print(json.dumps(result, default=str, indent=2))
    finally:
        await repo.pool.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('setup-checkpoints')
    ingest = commands.add_parser('ingest')
    ingest.add_argument('pdf')
    ingest.add_argument('--metadata', required=True)
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run(parser.parse_args()))


if __name__ == '__main__':
    main()
