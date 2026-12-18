"""Opt-in live regression for waiting-period scope; uses configured Azure model."""
import os
import unittest
from backend.app.config import settings
from backend.app.schemas import Claim, GroundedAnswer
from backend.app.services.generation import Generation
from backend.app.services.llm import create_chat_model


@unittest.skipUnless(os.getenv('INSUREOPS_LIVE_POLICY_CHECK') == '1', 'Live model check is opt-in')
class WaitingPeriodScopeTests(unittest.IsolatedAsyncioTestCase):
    async def test_illness_period_is_not_all_coverage(self):
        model = Generation(create_chat_model(settings()))
        content = ('Initial illness waiting period: 30 calendar days from the coverage start date '
                   '(accidental injury is exempt from this initial waiting period only).')
        evidence = [{'id':'example', 'policy_id':'p', 'policy_name':'Synthetic Example',
                     'version':'1.0', 'content':content}]
        incorrect = GroundedAnswer(insufficient=False, claims=[Claim(
            text='Health insurance coverage begins after a 30-day waiting period.', source_id='example',
            quote='Initial illness waiting period: 30 calendar days from the coverage start date')])
        correct = GroundedAnswer(insufficient=False, claims=[Claim(
            text='The initial illness waiting period is 30 calendar days; accidental injury is exempt from this initial period.',
            source_id='example', quote=content)])
        self.assertFalse(await model.grounded('What is the initial waiting period?', incorrect, evidence))
        self.assertTrue(await model.grounded('What is the initial waiting period?', correct, evidence))
