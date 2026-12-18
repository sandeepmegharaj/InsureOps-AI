"""Warm the 24-hour Redis search cache for the prototype's common questions.

Run from the project root: python -m backend.warm_policy_cache
"""
import asyncio
import sys
import selectors
from .app.config import settings
from .app.db.repository import Repository
from .app.services.embeddings import Embeddings
from .app.tools.retrieval import Retrieval

QUESTIONS = [
    'What does comprehensive motor insurance cover?',
    'What does liability-only motor insurance cover?',
    'Which policy can I consider for a new car worth 10 lakh rupees?',
    'Which motor policy covers theft and flood damage?',
    'What exclusions apply to comprehensive car insurance?',
    'What does the motor policy say about deductibles?',
]

async def main():
    cfg = settings()
    if not cfg.upstash_redis_rest_url or not cfg.upstash_redis_rest_token:
        raise SystemExit('Configure Upstash Redis before warming the cache.')
    repo = Repository(cfg.database_url)
    await repo.pool.open(wait=True)
    try:
        retrieval = Retrieval(repo, Embeddings(cfg.openai_api_key, cfg.openai_base_url, cfg.openai_embedding_model), cfg)
        filters = {'policy_ids': [], 'version': None, 'effective_date': None}
        cache_filters = {'filters': filters, 'candidates': cfg.hybrid_candidates, 'rrf_k': cfg.rrf_k, 'mode': 'single'}
        for question in QUESTIONS:
            rows = await retrieval.search(question, filters)
            cached = await retrieval.cache.get(question, cache_filters)
            print(f'{question} | retrieved={len(rows)} | cached={cached is not None}', flush=True)
    finally:
        await repo.pool.close()

if __name__ == '__main__':
    if sys.platform == 'win32':
        asyncio.run(main(), loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(main())
