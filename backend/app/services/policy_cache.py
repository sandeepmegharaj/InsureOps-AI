"""Optional REST cache for policy retrieval results, never a source of truth."""
import hashlib
import json
import logging

import httpx

logger = logging.getLogger(__name__)
_FIELDS = frozenset(('id', 'content', 'page_number', 'section_heading', 'clause',
                     'policy_id', 'policy_name', 'version', 'synthetic', 'source_url', 'score'))


class PolicySearchCache:
    def __init__(self, settings):
        self.url = getattr(settings, 'upstash_redis_rest_url', '').rstrip('/')
        self.token = getattr(settings, 'upstash_redis_rest_token', '')
        self.version = getattr(settings, 'policy_cache_version', 'v1')

    def key(self, query, filters):
        normalized = ' '.join(query.split()).casefold()
        query_hash = hashlib.sha256(normalized.encode('utf-8')).hexdigest()
        filter_json = json.dumps(filters, sort_keys=True, separators=(',', ':'), default=str)
        filter_hash = hashlib.sha256(filter_json.encode('utf-8')).hexdigest()
        return f'policy:search:{self.version}:{filter_hash}:{query_hash}'

    async def _command(self, command):
        if not self.url or not self.token:
            return None
        try:
            async with httpx.AsyncClient(timeout=0.5) as client:
                response = await client.post(self.url, headers={'Authorization': f'Bearer {self.token}'}, json=command)
                response.raise_for_status()
                body = response.json()
                if body.get('error'):
                    raise ValueError('Redis command failed')
                return body.get('result')
        except (httpx.HTTPError, ValueError, TypeError):
            logger.warning('Policy cache unavailable; using direct search')
            return None

    async def get(self, query, filters):
        raw = await self._command(['GET', self.key(query, filters)])
        if raw is None:
            return None
        try:
            value = json.loads(raw)
            if not isinstance(value, list) or any(not isinstance(row, dict) or
                    not {'id', 'policy_id', 'content'}.issubset(row) for row in value):
                return None
            return value
        except (TypeError, ValueError):
            return None

    async def set(self, query, filters, rows):
        # A retrieval hit bypasses both embedding and database calls; storing the
        # vector as well would consume space without improving this path.
        compact = [{key: value for key, value in row.items() if key in _FIELDS} for row in rows]
        try:
            payload = json.dumps(compact, separators=(',', ':'), default=str)
        except (TypeError, ValueError):
            return
        await self._command(['SET', self.key(query, filters), payload, 'EX', 86400])
