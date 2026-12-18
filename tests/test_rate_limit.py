import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.app.services.rate_limit import RateLimitMiddleware


@pytest.mark.asyncio
async def test_fixed_window_counter_and_429(monkeypatch):
    calls = []

    def redis(request):
        import json
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={'result': len(calls)})

    async def endpoint(request):
        return JSONResponse({'ok': True})

    app = RateLimitMiddleware(Starlette(routes=[Route('/api/test', endpoint)]), 'https://redis.example', 'token', limit=1)
    app.client = httpx.AsyncClient(transport=httpx.MockTransport(redis))
    monkeypatch.setattr('backend.app.services.rate_limit.time.time', lambda: 120)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.get('/api/test')).status_code == 200
        limited = await client.get('/api/test')
        assert limited.status_code == 429
        assert limited.headers['retry-after'] == '60'
    assert calls[0][0] == 'EVAL'
    assert calls[0][-1] == 'ratelimit:127.0.0.1:2'
    assert 'INCR' in calls[0][1] and 'EXPIRE' in calls[0][1]
    await app.client.aclose()


@pytest.mark.asyncio
async def test_redis_failure_and_missing_configuration_fail_open():
    async def endpoint(request):
        return JSONResponse({'ok': True})

    def redis(request):
        raise httpx.ConnectError('unavailable', request=request)

    app = RateLimitMiddleware(Starlette(routes=[Route('/api/test', endpoint)]), 'https://redis.example', 'token')
    app.client = httpx.AsyncClient(transport=httpx.MockTransport(redis))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.get('/api/test')).status_code == 200
    await app.client.aclose()
    app = RateLimitMiddleware(Starlette(routes=[Route('/api/test', endpoint)]), '', '')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        assert (await client.get('/api/test')).status_code == 200
