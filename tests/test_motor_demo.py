import unittest
import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from backend.app.agents.motor_claims import build_motor_graph, claim_files

class MotorReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_three_scenarios_pause_for_review(self):
        policy=AsyncMock(); policy.ainvoke.return_value={'answer':'Policy evidence', 'sources':[]}
        repo=AsyncMock(); repo.rows.return_value=[{'id':'source','policy_id':'policy','policy_name':'Demo motor','version':'1.0','clause':'MOT-002','page_number':1,'section_heading':'motor.csv','synthetic':True,'source_url':None,'content':'Accidental collision damage is covered; racing is excluded.'}]
        graph=build_motor_graph(policy,repo,InMemorySaver())
        for cid,expected in [('MCL-001','Potentially eligible'),('MCL-002','Not eligible'),('MCL-003','More information')]:
            config={'configurable':{'thread_id':cid}}
            result=await graph.ainvoke({'claim_id':cid},config=config)
            self.assertIn(expected,result['__interrupt__'][0].value['recommendation'])
            self.assertTrue(result['__interrupt__'][0].value['citations'])
            resumed=await graph.ainvoke(Command(resume={'action':'approve_recommendation','reason':'Reviewed synthetic evidence'}),config=config)
            self.assertEqual(resumed['decision']['action'],'approve_recommendation')
        self.assertEqual(policy.ainvoke.await_count,3)
    def test_unknown_claim_rejected(self):
        with self.assertRaises(ValueError):claim_files('../other')

    async def test_review_still_works_when_policy_summary_fails(self):
        policy=AsyncMock(); policy.ainvoke.side_effect=RuntimeError('provider unavailable')
        repo=AsyncMock(); repo.rows.return_value=[{'id':'source','policy_id':'policy','policy_name':'Demo motor','version':'1.0','clause':'MOT-002','page_number':1,'section_heading':'motor.csv','synthetic':True,'source_url':None,'content':'Accidental collision damage is covered; racing is excluded.'}]
        graph=build_motor_graph(policy,repo,InMemorySaver())
        result=await graph.ainvoke({'claim_id':'MCL-001'},config={'configurable':{'thread_id':'provider-failure'}})
        report=result['__interrupt__'][0].value
        self.assertIn('Potentially eligible',report['recommendation'])
        self.assertEqual(report['citations'][0]['clause'],'MOT-002')
        self.assertIn('summary unavailable',report['policy_answer'])

    async def test_missing_policy_requires_review(self):
        repo=AsyncMock(); repo.rows.return_value=[]
        graph=build_motor_graph(AsyncMock(),repo,InMemorySaver())
        result=await graph.ainvoke({'claim_id':'MCL-001'},config={'configurable':{'thread_id':'missing-policy'}})
        self.assertEqual(result['__interrupt__'][0].value['recommendation'],'Needs review')


class MotorEndpointTests(unittest.TestCase):
    def test_review_and_human_decision_endpoints(self):
        from backend.app.api.motor_demo import router
        policy=AsyncMock(); policy.ainvoke.return_value={'answer':'Policy evidence','sources':[]}
        repo=AsyncMock(); repo.rows.return_value=[{'id':'source','policy_id':'policy','policy_name':'Demo motor','version':'1.0','clause':'MOT-002','page_number':1,'section_heading':'motor.csv','synthetic':True,'source_url':None,'content':'Accidental collision damage is covered; racing is excluded.'}]
        @asynccontextmanager
        async def lock(_):
            yield True
        repo.thread_lock=lock
        graph=build_motor_graph(policy,repo,InMemorySaver())
        app=FastAPI(); app.include_router(router)
        with TestClient(app) as client:
                app.state.services={'repo':repo,'motor_graph':graph}
                response=client.post('/api/motor-demo/claims/MCL-001/review')
                self.assertEqual(response.status_code,200)
                events=[frame for frame in response.text.split('\n\n') if frame]
                progress=[json.loads(frame.split('data: ',1)[1]) for frame in events if frame.startswith('event: stage\n')]
                self.assertEqual(progress, [
                    {'stage': 'load_claim', 'status': 'started'}, {'stage': 'load_claim', 'status': 'completed'},
                    {'stage': 'extract_details', 'status': 'started'}, {'stage': 'extract_details', 'status': 'completed'},
                    {'stage': 'check_policy', 'status': 'started'}, {'stage': 'check_policy', 'status': 'completed'},
                    {'stage': 'prepare_report', 'status': 'started'}, {'stage': 'prepare_report', 'status': 'completed'},
                    {'stage': 'human_review', 'status': 'started'},
                ])
                frames={frame.split('\n',1)[0]:json.loads(frame.split('data: ',1)[1]) for frame in events}
                self.assertTrue(frames['event: done']['ok'])
                self.assertIn('Potentially eligible',frames['event: interrupt']['recommendation'])
                workflow=frames['event: workflow']['workflow_id']
                decision={'action':'approve_recommendation','reason':'Reviewed evidence'}
                self.assertEqual(client.post(f'/api/motor-demo/reviews/{workflow}/decision',json=decision).status_code,200)
                self.assertEqual(client.get(f'/api/motor-demo/reviews/{workflow}').json()['decision'],decision)
                self.assertEqual(client.post(f'/api/motor-demo/reviews/{workflow}/decision',json={'action':'change_decision','reason':'Different'}).status_code,409)
