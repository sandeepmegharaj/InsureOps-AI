"""Synthetic motor claim review with a simulated Guidewire source."""
import json
import logging
import re
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.config import get_stream_writer
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from typing import Literal

PACK = Path(__file__).resolve().parents[3] / 'demo_data' / 'pc_motor_claims'
logger = logging.getLogger(__name__)

class Decision(BaseModel):
    action: Literal['approve_recommendation', 'change_decision', 'request_information']
    reason: str = Field(min_length=1, max_length=1000)

class State(TypedDict, total=False):
    claim_id: str
    docs: dict
    findings: dict
    policy: dict
    report: dict
    decision: dict


def claim_files(claim_id):
    manifest = json.loads((PACK / 'manifest.json').read_text(encoding='utf-8'))
    item = next((x for x in manifest['claims'] if x['claim_id'] == claim_id), None)
    if item is None:
        raise ValueError('Unknown synthetic claim')
    docs = {}
    for d in item['documents']:
        file = (PACK / d['path']).resolve()
        if not file.is_relative_to(PACK.resolve()) or file.suffix != '.md':
            raise ValueError('Invalid demo document')
        docs[d['type']] = file.read_text(encoding='utf-8')
    return docs


def build_motor_graph(policy_graph, repo, checkpointer):
    async def load_claim(state):
        return {'docs': claim_files(state['claim_id'])}

    async def extract_details(state):
        docs = state['docs']
        required = ['claim_form','policy_schedule','damage_report','repair_estimate']
        missing = [x for x in required if not docs.get(x)]
        estimate = docs.get('repair_estimate','')
        if 'Total repair estimate: NOT PROVIDED' in estimate or 'Itemized parts and labour: NOT PROVIDED' in estimate:
            missing.append('complete repair estimate')
        cause = docs.get('damage_report','')
        return {'findings': {'missing': missing, 'racing': bool(re.search(r'\bracing\b', cause, re.I)),
                             'collision': bool(re.search(r'\bcollision\b|\bstruck\b', cause, re.I))}}

    async def check_policy(state):
        rows = await repo.rows("""select c.id,c.content,c.clause,c.page_number,c.section_heading,
            p.id as policy_id,p.name as policy_name,p.version,p.synthetic,d.source_url
            from document_chunks c join policy_documents d on d.id=c.document_id
            join policies p on p.id=d.policy_id where d.status='ready' and c.clause=%s
            and p.version=%s""", ('MOT-002','1.0'))
        if len(rows) != 1:
            return {'policy': {'answer':'Matching policy record is unavailable.', 'sources': []}}
        row = rows[0]
        try:
            result = await policy_graph.ainvoke({'question': 'What collision coverage and racing exclusions apply to MOT-002?',
                'history': [], 'filters': {'policy_ids':[str(row['policy_id'])], 'version':'1.0'}},
                config={'configurable': {'thread_id':'motor-policy-'+state['claim_id']}})
        except Exception:
            # The rule-based review can still cite the exact catalog record if
            # optional policy-agent generation is temporarily unavailable.
            logger.warning('Policy summary unavailable; using the exact catalog record')
            result = {'answer': 'Policy summary unavailable; review the cited record.', 'sources': []}
        sources = [x for x in result.get('sources',[]) if x.get('clause') == 'MOT-002']
        # Use the exact catalog record as evidence, not an unrelated policy agent result.
        source = {k: str(v) if k in ('id','policy_id') else v for k,v in row.items()}
        return {'policy': {'answer': result.get('answer',''), 'sources': sources or [source], 'content': row['content']}}

    async def prepare_report(state):
        f, policy = state['findings'], state['policy']
        content = policy.get('content','').lower()
        supported = 'racing' in content and 'collision' in content and bool(policy.get('sources'))
        if not supported:
            recommendation, reason = 'Needs review', 'The exact collision and exclusion terms could not be verified.'
        elif f['racing']:
            recommendation, reason = 'Not eligible - review required', 'The damage report mentions racing and the demo policy lists racing as excluded.'
        elif f['missing']:
            recommendation, reason = 'More information needed', 'The claim packet is missing required information: ' + ', '.join(f['missing']).replace('_', ' ') + '.'
        elif f['collision']:
            recommendation, reason = 'Potentially eligible - review required', 'The report describes a collision and the demo policy lists accidental collision damage.'
        else:
            recommendation, reason = 'Needs review', 'The reported cause needs further verification.'
        return {'report': {'claim_id':state['claim_id'], 'recommendation':recommendation, 'reason':reason,
            'missing':f['missing'], 'citations':policy.get('sources',[]), 'policy_answer':policy.get('answer',''),
            'documents':list(state['docs']), 'note':'Fictional demonstration. Human review required; no payment or real decision.'}}

    def human_review(state):
        value = interrupt(state['report'])
        return {'decision': Decision.model_validate(value).model_dump()}

    # Emit the start from inside the node so progress reflects actual work.
    def tracked_async(name, fn):
        async def run(state):
            get_stream_writer()({'stage': name, 'status': 'started'})
            return await fn(state)
        return run

    def tracked_human(state):
        get_stream_writer()({'stage': 'human_review', 'status': 'started'})
        return human_review(state)

    graph = StateGraph(State)
    for name, fn in [('load_claim',load_claim),('extract_details',extract_details),('check_policy',check_policy),('prepare_report',prepare_report)]:
        graph.add_node(name, tracked_async(name, fn))
    graph.add_node('human_review', tracked_human)
    graph.add_edge(START,'load_claim'); graph.add_edge('load_claim','extract_details'); graph.add_edge('extract_details','check_policy'); graph.add_edge('check_policy','prepare_report'); graph.add_edge('prepare_report','human_review'); graph.add_edge('human_review',END)
    return graph.compile(checkpointer=checkpointer)
