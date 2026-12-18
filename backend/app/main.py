import asyncio
import hmac
import sys
from contextlib import asynccontextmanager
from uuid import UUID
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from .config import settings
from .schemas import ChatRequest, PolicyMetadata
from .api.streaming import chat_events
from .services.rate_limit import RateLimitMiddleware


@asynccontextmanager
async def lifespan(app):
    cfg = settings()
    app.state.services = None
    if not cfg.ready:
        yield
        return
    from .services.llm import create_chat_model
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from .db.repository import Repository
    from .services.embeddings import Embeddings
    from .services.ingestion import Ingestion
    from .services.generation import Generation
    from .tools.retrieval import Retrieval
    from .agents.policy import build_agent
    from .agents.claims import build_claims_review_graph
    from .agents.motor_claims import build_motor_graph
    repo = Repository(cfg.database_url)
    await repo.pool.open(wait=True)
    try:
        async with AsyncPostgresSaver.from_conn_string(cfg.database_url) as saver:
            # Run the explicit setup CLI first; startup never mutates checkpoint schemas.
            llm = create_chat_model(cfg)
            embeddings = Embeddings(cfg.openai_api_key, cfg.openai_base_url, cfg.openai_embedding_model)
            safety = None
            if not cfg.policy_fast_mode:
                from .services.safety import Safety
                safety = Safety(llm)
            graph = build_agent(Retrieval(repo, embeddings, cfg), Generation(llm), safety, saver,
                                fast_mode=cfg.policy_fast_mode, semantic_review=cfg.policy_semantic_review)
            claims_graph = build_claims_review_graph(graph, saver, llm, cfg)
            motor_graph = build_motor_graph(graph, repo, saver)
            app.state.services = {'repo': repo, 'graph': graph, 'claims_graph': claims_graph, 'motor_graph': motor_graph,
                                  'ingestion': Ingestion(repo, embeddings, cfg)}
            yield
    finally:
        await repo.pool.close()


app = FastAPI(title='InsureOps AI — Phase 1', lifespan=lifespan)
from .api.claims import router as claims_router
app.include_router(claims_router)
from .api.motor_demo import router as motor_demo_router
app.include_router(motor_demo_router)
app.add_middleware(RateLimitMiddleware, url=settings().upstash_redis_rest_url,
                   token=settings().upstash_redis_rest_token, limit=settings().api_rate_limit_per_minute)
app.add_middleware(CORSMiddleware, allow_origins=[settings().frontend_origin],
                   allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])


def services(request: Request):
    if not request.app.state.services:
        raise HTTPException(503, 'Configure OpenAI and Supabase before using the workflow.')
    return request.app.state.services


def admin(request: Request, x_admin_key: str = Header(default='')):
    cfg = settings()
    if not cfg.admin_ingest_key or not hmac.compare_digest(x_admin_key, cfg.admin_ingest_key):
        raise HTTPException(403, 'Local administration key required')
    # Do not trust forwarded headers. Admin endpoints only accept a loopback client.
    if not request.client or request.client.host not in ('127.0.0.1', '::1', 'testclient'):
        raise HTTPException(403, 'Ingestion is available only from the local machine')


@app.get('/api/health')
async def health(request: Request):
    return {'status': 'ok', 'configured': bool(request.app.state.services),
            'prototype': True, 'delivery': 'progress_then_validated_answer'}


@app.get('/api/policies')
async def policies(s=Depends(services)):
    return await s['repo'].policies()


@app.get('/api/knowledge')
async def knowledge(s=Depends(services)):
    from .services.knowledge import list_knowledge
    return await list_knowledge(s['repo'])


@app.post('/api/threads', status_code=201)
async def create_thread(s=Depends(services)):
    return await s['repo'].create_thread()


@app.get('/api/threads/{thread_id}/messages')
async def history(thread_id: UUID, s=Depends(services)):
    if not await s['repo'].thread_exists(thread_id):
        raise HTTPException(404, 'Conversation not found')
    return await s['repo'].history(thread_id)


@app.post('/api/threads/{thread_id}/chat')
async def chat(thread_id: UUID, payload: ChatRequest, s=Depends(services)):
    if not payload.message.strip():
        raise HTTPException(422, 'Enter a question')
    if not await s['repo'].thread_exists(thread_id):
        raise HTTPException(404, 'Conversation not found')
    return StreamingResponse(chat_events(s['graph'], s['repo'], thread_id, payload),
        media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.post('/api/admin/ingestions', dependencies=[Depends(admin)])
async def ingest(file: UploadFile = File(...), metadata: str = Form(...), s=Depends(services)):
    try:
        meta = PolicyMetadata.model_validate_json(metadata)
    except ValidationError:
        raise HTTPException(422, 'Invalid policy metadata')
    if file.content_type != 'application/pdf' or not (file.filename or '').lower().endswith('.pdf'):
        raise HTTPException(415, 'Upload a PDF')
    data = await file.read(settings().max_pdf_mb * 1024 * 1024 + 1)
    from .services.documents import PDFValidationError
    try:
        return await s['ingestion'].ingest(data, meta)
    except PDFValidationError as exc:
        raise HTTPException(422, str(exc))
    except Exception:
        raise HTTPException(502, 'Ingestion failed. Inspect local ingestion status and configuration.')


@app.get('/api/admin/ingestions', dependencies=[Depends(admin)])
async def jobs(s=Depends(services)):
    return await s['repo'].rows('select * from ingestion_jobs order by created_at desc limit 50')


@app.get('/api/admin/ingestions/{job_id}', dependencies=[Depends(admin)])
async def ingestion_status(job_id: UUID, s=Depends(services)):
    result = await s['ingestion'].status(job_id)
    if result is None:
        raise HTTPException(404, 'Ingestion job not found')
    return result


if __name__ == '__main__':
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=8000,
                                          loop='asyncio', proxy_headers=False))
    if sys.platform == 'win32':
        import selectors
        asyncio.run(server.serve(), loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(server.serve())
