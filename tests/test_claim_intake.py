import unittest
from unittest.mock import AsyncMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.app.api.claims import router

POLICY='00000000-0000-0000-0000-000000000001'

class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.app=FastAPI()
        self.app.include_router(router)
        self.repo=AsyncMock()
        self.graph=AsyncMock()
        self.app.state.services={'repo':self.repo,'graph':self.graph}
        self.client=TestClient(self.app)

    def test_reject_non_synthetic_claim(self):
        response=self.client.post('/api/claims',json={'id':'C999','policy_id':POLICY,'customer_name':'Demo test',
            'policy_number':'DEMO-1','requested_amount':100,'synthetic_confirmed':False})
        self.assertEqual(response.status_code,422)
        self.repo.rows.assert_not_called()

    def test_reject_invalid_document_type_before_upload(self):
        response=self.client.post('/api/claims/C999/documents',data={'document_type':'unknown'},files={'file':('test.pdf',b'%PDF-fake','application/pdf')})
        self.assertEqual(response.status_code,422)
        self.repo.rows.assert_not_called()

    def test_chat_scopes_to_claim_policy_and_version(self):
        self.repo.rows.return_value=[{'policy_id':POLICY,'policy_version':'1.0'}]
        self.graph.ainvoke.return_value={'answer':'Guidance','sources':[]}
        response=self.client.post('/api/claims/C999/chat',json={'message':'What is covered?'})
        self.assertEqual(response.status_code,200)
        filters=self.graph.ainvoke.call_args.args[0]['filters']
        self.assertEqual(filters,{'policy_ids':[POLICY],'version':'1.0'})

    def test_reject_real_customer_name(self):
        response=self.client.post('/api/claims',json={'id':'C999','policy_id':POLICY,'customer_name':'Real Customer',
            'policy_number':'DEMO-1','requested_amount':100,'synthetic_confirmed':True})
        self.assertEqual(response.status_code,422)
