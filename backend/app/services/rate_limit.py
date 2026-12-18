"""Best-effort fixed-window protection for public API requests."""
import logging
import time

import httpx
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

# One atomic operation avoids creating a counter without an expiry after a crash.
_COUNTER_SCRIPT = "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n"


class RateLimitMiddleware:
    def __init__(self, app, url, token, limit=15):
        self.app = app
        self.url = url.rstrip('/')
        self.token = token
        self.limit = limit
        self.client = None

    async def __call__(self, scope, receive, send):
        path = scope.get('path', '')
        if (scope['type'] != 'http' or not path.startswith('/api/')
                or path == '/api/health' or scope.get('method') == 'OPTIONS'
                or not self.url or not self.token):
            return await self.app(scope, receive, send)
        host = (scope.get('client') or ('unknown', 0))[0]
        now = int(time.time())
        key = f'ratelimit:{host}:{now // 60}'
        try:
            if self.client is None:
                self.client = httpx.AsyncClient(timeout=0.75)
            response = await self.client.post(
                self.url,
                headers={'Authorization': f'Bearer {self.token}'},
                json=['EVAL', _COUNTER_SCRIPT, '1', key],
            )
            response.raise_for_status()
            body = response.json()
            if body.get('error') or 'result' not in body:
                raise ValueError('Redis counter unavailable')
            if int(body['result']) > self.limit:
                response = JSONResponse({'detail': 'Too many requests. Please try again shortly.'},
                                        status_code=429, headers={'Retry-After': str(60 - now % 60)})
                return await response(scope, receive, send)
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            logger.warning('Rate limiter unavailable; allowing request')
        return await self.app(scope, receive, send)
