import unittest
from decimal import Decimal
from pydantic import ValidationError
from backend.app.tools.claims import EstimateInput, calculate_eligible_amount, check_required_documents, ReviewDecision


class ClaimsToolsTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(requested='106000', excluded='2500', room_excess='0', deductible='0',
                         copay_percent='10', available_sum='500000', policy_evidence_verified=True,
                         eligibility_verified=True, documentation_complete=True)

    def test_estimate(self):
        self.assertEqual(calculate_eligible_amount.invoke(self.data)['estimate'], '93150')

    def test_missing_evidence_abstains(self):
        self.data['policy_evidence_verified'] = False
        self.assertIsNone(calculate_eligible_amount.invoke(self.data)['estimate'])

    def test_inconsistent_deductions_rejected(self):
        self.data['excluded'] = '107000'
        with self.assertRaises(ValidationError):
            EstimateInput(**self.data)

    def test_document_gap(self):
        result = check_required_documents.invoke({'required': ['Diagnostic report'], 'received': []})
        self.assertEqual(result['missing'], ['Diagnostic report'])

    def test_no_requirements_is_uncertain(self):
        self.assertTrue(check_required_documents.invoke({'required': [], 'received': []})['uncertain'])

    def test_recommendation_rejection_is_distinct(self):
        self.assertEqual(ReviewDecision(action='reject_recommendation', reason='Needs work').action,
                         'reject_recommendation')

class ClaimsGraphTests(unittest.IsolatedAsyncioTestCase):
    async def test_policy_context_and_review_interrupt(self):
        from unittest.mock import AsyncMock
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.types import Command
        from backend.app.agents.claims import build_claims_review_graph
        policy = AsyncMock()
        policy.ainvoke.return_value = {'answer': 'Evidence', 'sources': [{'page_number': 1}]}
        graph = build_claims_review_graph(policy, InMemorySaver())
        config = {'configurable': {'thread_id': 'claim-test'}}
        state = {'claim_id': 'C001', 'policy_id': 'policy-id', 'policy_version': '1.0',
                 'policy_question': 'What documentation is required?', 'requested_amount': '106000'}
        result = await graph.ainvoke(state, config)
        self.assertEqual(result['__interrupt__'][0].value['claim_id'], 'C001')
        self.assertEqual(policy.ainvoke.call_args.args[0]['filters']['version'], '1.0')
        result = await graph.ainvoke(Command(resume={'action': 'request_information', 'reason': 'Missing report'}), config)
        self.assertEqual(result['review']['action'], 'request_information')
