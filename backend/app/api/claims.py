"""Local-only synthetic claim endpoints with durable human review."""
import asyncio
import logging
import re
import httpx
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, Field
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from psycopg.types.json import Jsonb
from langgraph.types import Command
from ..tools.claims import ReviewDecision
from .streaming import sse

router = APIRouter(prefix='/api/claims', tags=['synthetic claims'])
logger = logging.getLogger(__name__)


def get_services(request: Request):
    if not request.client or request.client.host not in ('127.0.0.1', '::1', 'testclient'):
        raise HTTPException(403, 'Local synthetic demo only')
    if not request.app.state.services:
        raise HTTPException(503, 'Backend not configured')
    return request.app.state.services


@router.get('')
async def claims(s=Depends(get_services)):
    return await s['repo'].rows('select id,customer_name,policy_number,requested_amount,status,updated_at from demo_claims order by id')


class NewDemoClaim(BaseModel):
    id: str = Field(pattern=r'^C[0-9]{3}$')
    policy_id: UUID
    customer_name: str = Field(min_length=1, max_length=100, pattern=r'^Demo ')
    policy_number: str = Field(min_length=1, max_length=100, pattern=r'^DEMO-')
    requested_amount: Decimal = Field(ge=0, le=100000000)
    synthetic_confirmed: bool


class ClaimQuestion(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post('', status_code=201)
async def create_claim(payload: NewDemoClaim, s=Depends(get_services)):
    if not payload.synthetic_confirmed:
        raise HTTPException(422, 'Only synthetic demo claims are permitted')
    policy = await s['repo'].rows('select id,version from policies where id=%s and synthetic=true', (payload.policy_id,))
    if not policy:
        raise HTTPException(422, 'Select a synthetic policy')
    rows = await s['repo'].rows("insert into demo_claims(id,policy_id,policy_version,customer_name,policy_number,requested_amount,documents) values (%s,%s,%s,%s,%s,%s,'[]'::jsonb) on conflict(id) do nothing returning id",
        (payload.id,payload.policy_id,policy[0]['version'],payload.customer_name,payload.policy_number,payload.requested_amount))
    if not rows: raise HTTPException(409, 'Claim ID already exists')
    await s['repo'].rows("insert into demo_claim_audit(claim_id,event) values (%s,'claim_created') returning id", (payload.id,))
    return rows[0]


@router.post('/{claim_id}/documents')
async def upload_document(claim_id: str, document_type: str = Form(...), file: UploadFile = File(...), s=Depends(get_services)):
    from ..config import settings
    from ..services.documents import extract_pdf, PDFValidationError
    allowed = {'policy_schedule','claim_form','discharge_summary','itemized_bill_receipt','prescription_expense_record','diagnostic_report'}
    if document_type not in allowed: raise HTTPException(422, 'Unsupported document type')
    if file.content_type != 'application/pdf' or not (file.filename or '').lower().endswith('.pdf'):
        raise HTTPException(415, 'A synthetic PDF is required')
    cfg = settings()
    data = await file.read(cfg.max_pdf_mb * 1024 * 1024 + 1)
    try: pages, warning = await asyncio.to_thread(extract_pdf, data, cfg.max_pdf_mb * 1024 * 1024)
    except PDFValidationError as exc: raise HTTPException(422, str(exc))
    if warning or not pages or not all('synthetic' in page['text'].lower() for page in pages):
        raise HTTPException(422, 'Every page must be readable and marked synthetic')
    async with s['repo'].thread_lock('claim:' + claim_id) as acquired:
        if not acquired: raise HTTPException(409, 'Claim is busy')
        rows = await s['repo'].rows('select status,documents from demo_claims where id=%s', (claim_id,))
        if not rows: raise HTTPException(404, 'Claim not found')
        if rows[0]['status'] not in ('Submitted','Needs Information'): raise HTTPException(409, 'Documents cannot be changed at this stage')
        key = f'synthetic-demo/uploads/{claim_id}/{uuid4()}.pdf'
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(f"{cfg.supabase_url.rstrip('/')}/storage/v1/object/{cfg.storage_bucket}/{key}", headers={**cfg.supabase_headers, 'Content-Type':'application/pdf'}, content=data)
            if response.status_code >= 300: raise HTTPException(502, 'Private storage upload failed')
        docs = rows[0]['documents'] + [{'claim_id':claim_id,'document_type':document_type,'storage_path':key}]
        async with s['repo'].pool.connection() as conn, conn.transaction():
            await conn.execute('update demo_claims set documents=%s,updated_at=now() where id=%s', (Jsonb(docs),claim_id))
            await conn.execute("insert into demo_claim_audit(claim_id,event,detail) values (%s,'document_uploaded',%s)", (claim_id,Jsonb({'document_type':document_type})))
    return {'document_type': document_type, 'uploaded': True}


@router.post('/{claim_id}/chat')
async def claim_chat(claim_id: str, payload: ClaimQuestion, s=Depends(get_services)):
    rows = await s['repo'].rows('select policy_id,policy_version from demo_claims where id=%s', (claim_id,))
    if not rows: raise HTTPException(404, 'Claim not found')
    row = rows[0]
    result = await s['graph'].ainvoke({'question': payload.message, 'history': [],
        'filters': {'policy_ids':[str(row['policy_id'])], 'version':row['policy_version']}},
        config={'configurable': {'thread_id':'claim-chat-' + str(uuid4())}})
    return {'answer':result['answer'], 'sources':result['sources'],
            'scope':'Policy guidance only; no claim-specific conclusions are inferred.'}


@router.get('/{claim_id}')
async def claim_detail(claim_id: str, s=Depends(get_services)):
    rows = await s['repo'].rows('select * from demo_claims where id=%s', (claim_id,))
    if not rows:
        raise HTTPException(404, 'Claim not found')
    row = rows[0]
    # A checkpoint can persist just before an interrupted HTTP stream disconnects.
    if row['status'] == 'Processing' and row['thread_id']:
        snapshot = await s['claims_graph'].aget_state({'configurable': {'thread_id': row['thread_id']}})
        if snapshot.interrupts:
            assessment = snapshot.interrupts[0].value
            updated = await s['repo'].rows("update demo_claims set status='Under Review',assessment=%s,updated_at=now() where id=%s and status='Processing' returning *", (Jsonb(assessment), claim_id))
            if updated: row = updated[0]
    row['decisions'] = await s['repo'].rows('select action,reason,created_at from demo_claim_decisions where claim_id=%s order by created_at', (claim_id,))
    row['audit'] = await s['repo'].rows('select event,created_at from demo_claim_audit where claim_id=%s order by id', (claim_id,))
    return row


@router.post('/{claim_id}/process')
async def process_claim(claim_id: str, s=Depends(get_services)):
    async def events():
        yield sse('tool_started', {'tool': 'load_claim'})
        async with s['repo'].thread_lock('claim:' + claim_id) as acquired:
            if not acquired:
                yield sse('error', {'message': 'Claim is already being processed.'}); return
            rows = await s['repo'].rows('select * from demo_claims where id=%s', (claim_id,))
            if not rows:
                yield sse('error', {'message': 'Claim not found.'}); return
            row = rows[0]
            if row['status'] in ('Processing', 'Under Review', 'Approved', 'Rejected'):
                yield sse('error', {'message': 'Claim already processing, pending review, or finalized.'}); return
            thread = 'claims-' + str(uuid4())
            await s['repo'].rows("update demo_claims set status='Processing',thread_id=%s,updated_at=now() where id=%s returning id", (thread, claim_id))
            await s['repo'].rows("insert into demo_claim_audit(claim_id,event) values (%s,'processing_started') returning id", (claim_id,))
            yield sse('tool_completed', {'tool': 'load_claim'})
            try:
                config = {'configurable': {'thread_id': thread}}
                initial = {'claim_id': claim_id, 'policy_id': str(row['policy_id']),
                           'policy_version': row['policy_version'], 'requested_amount': str(row['requested_amount']),
                           'documents': row['documents'], 'policy_question': 'What are the coverage, exclusions, waiting periods and required documents for inpatient reimbursement?'}
                yield sse('tool_started', {'tool': 'extract_documents'})
                async with asyncio.timeout(180):
                    async for update in s['claims_graph'].astream(initial, config=config, stream_mode='updates'):
                        for name, value in update.items():
                            if name == '__interrupt__':
                                assessment = value[0].value
                                await s['repo'].rows("update demo_claims set status='Under Review',assessment=%s,updated_at=now() where id=%s returning id", (Jsonb(assessment), claim_id))
                                await s['repo'].rows("insert into demo_claim_audit(claim_id,event) values (%s,'assessment_ready') returning id", (claim_id,))
                                yield sse('assessment_ready', assessment)
                                yield sse('interrupt', assessment)
                            else:
                                yield sse('tool_completed', {'tool': name})
                                if name == 'extract_documents': yield sse('tool_started', {'tool': 'consult_policy'})
                yield sse('done', {'ok': True})
            except asyncio.CancelledError:
                async def recover():
                    snapshot = await s['claims_graph'].aget_state({'configurable': {'thread_id': thread}})
                    if snapshot.interrupts:
                        await s['repo'].rows("update demo_claims set status='Under Review',assessment=%s,updated_at=now() where id=%s and status='Processing' returning id", (Jsonb(snapshot.interrupts[0].value), claim_id))
                    else:
                        await s['repo'].rows("update demo_claims set status='Submitted',updated_at=now() where id=%s and status='Processing' returning id", (claim_id,))
                await asyncio.shield(recover())
                raise
            except Exception:
                logger.exception('Synthetic claim processing failed')
                await s['repo'].rows("update demo_claims set status='Submitted',updated_at=now() where id=%s returning id", (claim_id,))
                yield sse('error', {'message': 'Claim processing failed; check backend logs and retry.'})
    return StreamingResponse(events(), media_type='text/event-stream')


@router.post('/{claim_id}/decision')
async def decide(claim_id: str, decision: ReviewDecision, s=Depends(get_services)):
    repo, graph = s['repo'], s['claims_graph']
    async with repo.thread_lock('claim:' + claim_id) as acquired:
        if not acquired:
            raise HTTPException(409, 'Claim is being processed')
        rows = await repo.rows('select * from demo_claims where id=%s', (claim_id,))
        if not rows: raise HTTPException(404, 'Claim not found')
        row = rows[0]
        if not row['thread_id']: raise HTTPException(409, 'No review pending')
        config = {'configurable': {'thread_id': row['thread_id']}}
        snapshot = await graph.aget_state(config)
        existing = await repo.rows('select action,reason from demo_claim_decisions where thread_id=%s', (row['thread_id'],))
        if existing:
            if existing[0] != decision.model_dump(): raise HTTPException(409, 'A different decision was already recorded')
        else:
            if row['status'] != 'Under Review' or not snapshot.interrupts:
                raise HTTPException(409, 'No review pending')
            status = {'approve_claim':'Approved','reject_claim':'Rejected','request_information':'Needs Information','reject_recommendation':'Needs Information'}[decision.action]
            async with repo.pool.connection() as conn, conn.transaction():
                await conn.execute('insert into demo_claim_decisions(claim_id,thread_id,action,reason) values (%s,%s,%s,%s)', (claim_id,row['thread_id'],decision.action,decision.reason))
                await conn.execute('update demo_claims set status=%s,updated_at=now() where id=%s', (status,claim_id))
                await conn.execute("insert into demo_claim_audit(claim_id,event,detail) values (%s,'human_decision',%s)", (claim_id,Jsonb(decision.model_dump())))
        if snapshot.interrupts:
            await graph.ainvoke(Command(resume=decision.model_dump()), config=config)
        return {'claim_id': claim_id, 'decision': decision.model_dump(), 'recorded': True}
