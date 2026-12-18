"""Simulated Guidewire ClaimCenter adapter for bundled synthetic claims."""
import json
from uuid import UUID, uuid4
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from ..agents.motor_claims import PACK, Decision, claim_files
from .streaming import sse

router = APIRouter(prefix='/api/motor-demo', tags=['simulated Guidewire'])

def services(request: Request):
    if not request.client or request.client.host not in ('127.0.0.1','::1','testclient'):
        raise HTTPException(403,'Local demo only')
    if not request.app.state.services:
        raise HTTPException(503,'Backend unavailable')
    return request.app.state.services

@router.get('/claims')
async def claims(s=Depends(services)):
    data=json.loads((PACK/'manifest.json').read_text(encoding='utf-8'))
    return [{'id': x['claim_id'], 'documents':len(x['documents']), 'source':'Simulated Guidewire ClaimCenter'} for x in data['claims']]

@router.get('/claims/{claim_id}')
async def claim(claim_id: str, s=Depends(services)):
    try: docs=claim_files(claim_id)
    except ValueError: raise HTTPException(404,'Demo claim not found')
    return {'id':claim_id,'documents':docs,'source':'Simulated Guidewire ClaimCenter'}

@router.post('/claims/{claim_id}/review')
async def review(claim_id: str, s=Depends(services)):
    try: claim_files(claim_id)
    except ValueError: raise HTTPException(404,'Demo claim not found')
    workflow_id=str(uuid4())
    async def events():
        config={'configurable':{'thread_id':'motor-review-'+workflow_id}}
        yield sse('workflow',{'workflow_id':workflow_id,'claim_id':claim_id})
        try:
            async for mode, update in s['motor_graph'].astream(
                {'claim_id':claim_id}, config=config, stream_mode=['updates', 'custom']):
                if mode == 'custom':
                    if isinstance(update, dict) and update.get('stage') in {
                        'load_claim', 'extract_details', 'check_policy', 'prepare_report', 'human_review'
                    } and update.get('status') == 'started':
                        yield sse('stage', update)
                else:
                    for name,value in update.items():
                        if name=='__interrupt__': yield sse('interrupt',value[0].value)
                        else: yield sse('stage',{'stage':name, 'status':'completed'})
            yield sse('done',{'ok':True})
        except Exception:
            yield sse('error',{'message':'Review could not complete. Please try again.'})
            yield sse('done',{'ok':False})
    return StreamingResponse(events(),media_type='text/event-stream',headers={'Cache-Control':'no-cache'})

@router.get('/reviews/{workflow_id}')
async def get_review(workflow_id: UUID,s=Depends(services)):
    snapshot=await s['motor_graph'].aget_state({'configurable':{'thread_id':'motor-review-'+str(workflow_id)}})
    if not snapshot.values: raise HTTPException(404,'Review not found')
    return {'claim_id':snapshot.values.get('claim_id'),'report':snapshot.values.get('report'),
            'decision':snapshot.values.get('decision'),'pending':bool(snapshot.interrupts)}

@router.post('/reviews/{workflow_id}/decision')
async def decide(workflow_id: UUID, decision: Decision,s=Depends(services)):
    key='motor-review-'+str(workflow_id); config={'configurable':{'thread_id':key}}
    async with s['repo'].thread_lock(key) as acquired:
        if not acquired: raise HTTPException(409,'Review is busy')
        snapshot=await s['motor_graph'].aget_state(config)
        if not snapshot.values: raise HTTPException(404,'Review not found')
        existing=snapshot.values.get('decision')
        if existing:
            if existing != decision.model_dump(): raise HTTPException(409,'Decision already recorded')
            return {'recorded':True,'decision':existing}
        if not snapshot.interrupts: raise HTTPException(409,'No human review pending')
        result=await s['motor_graph'].ainvoke(Command(resume=decision.model_dump()),config=config)
        return {'recorded':True,'decision':result['decision']}


class Followup(BaseModel):
    message: str = Field(min_length=1, max_length=1000)

@router.post('/reviews/{workflow_id}/question')
async def question(workflow_id: UUID, payload: Followup, s=Depends(services)):
    snapshot=await s['motor_graph'].aget_state({'configurable':{'thread_id':'motor-review-'+str(workflow_id)}})
    if not snapshot.values or not snapshot.values.get('report'):
        raise HTTPException(404,'Review not found')
    report=snapshot.values['report']
    sources=report.get('citations',[])
    if not sources: raise HTTPException(409,'Policy evidence is unavailable')
    policy_id=str(sources[0]['policy_id'])
    question='Synthetic claim review context: '+report['reason']+' Employee question: '+payload.message
    result=await s['graph'].ainvoke({'question':question,'history':[],
        'filters':{'policy_ids':[policy_id],'version':'1.0'}},
        config={'configurable':{'thread_id':'motor-question-'+str(uuid4())}})
    return {'answer':result['answer'],'sources':result['sources']}
