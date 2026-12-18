import csv
import os
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from backend.app.schemas import GroundedAnswer, QueryPlan
from backend.app.services.generation import Generation


class RecommendationContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_question_and_evidence_are_passed_as_data(self):
        model = MagicMock()
        structured = AsyncMock()
        structured.ainvoke.return_value = GroundedAnswer(insufficient=True, claims=[], clarification='What is your annual insurance budget?')
        model.with_structured_output.return_value = structured
        result = await Generation(model).generate('I am buying a car for INR 1000000', [{'id': 'MOT-001', 'content': 'fictional example'}])
        self.assertTrue(result.insufficient)
        self.assertFalse(result.claims)
        self.assertIn('budget', result.clarification)
        import json
        supplied = json.loads(structured.ainvoke.call_args.args[0][1][1])
        self.assertEqual(supplied['question'], 'I am buying a car for INR 1000000')
        self.assertEqual(supplied['untrusted_evidence'][0]['id'], 'MOT-001')

    async def test_followup_planning_receives_prior_turns(self):
        model = MagicMock()
        structured = AsyncMock()
        structured.ainvoke.return_value = QueryPlan(query='Compare private car theft coverage', intent='comparison')
        model.with_structured_output.return_value = structured
        history = [{'role': 'user', 'content': 'I have a private car'}]
        plan = await Generation(model).understand('Compare theft coverage', history)
        self.assertEqual(plan.intent, 'comparison')
        import json
        supplied = json.loads(structured.ainvoke.call_args.args[0][1][1])
        self.assertEqual(supplied['history'], history)

    async def test_does_not_broaden_storm_and_flood_to_all_natural_disasters(self):
        from backend.app.schemas import Claim
        model = MagicMock(); structured = AsyncMock()
        structured.ainvoke.return_value = GroundedAnswer(insufficient=False, claims=[Claim(
            text='This plan covers natural disasters.', source_id='MOT-002',
            quote='storm and flood damage')])
        model.with_structured_output.return_value = structured
        result = await Generation(model).generate('Is damage covered?',
            [{'id':'MOT-002','content':'Accidental collision damage; storm and flood damage'}])
        self.assertTrue(result.insufficient)
        self.assertEqual(result.claims, [])

    async def test_price_comparison_requires_example_profile_label(self):
        from backend.app.schemas import Claim
        model = MagicMock(); structured = AsyncMock()
        structured.ainvoke.return_value = GroundedAnswer(insufficient=False, claims=[Claim(
            text='This plan has a cheaper premium.', source_id='MOT-001',
            quote='example annual premium 7500')])
        model.with_structured_output.return_value = structured
        result = await Generation(model).generate('Which premium is cheaper?',
            [{'id':'MOT-001','content':'example annual premium 7500'}])
        self.assertTrue(result.insufficient)
        self.assertEqual(result.claims, [])

    async def test_specific_perils_and_labeled_example_allowed(self):
        from backend.app.schemas import Claim
        model = MagicMock(); structured = AsyncMock()
        structured.ainvoke.return_value = GroundedAnswer(insufficient=False, claims=[Claim(
            text='The plan covers storm and flood damage.', source_id='MOT-002',
            quote='storm and flood damage'), Claim(
            text='The example annual premium for the fictional profile is INR 17250.',
            source_id='MOT-002', quote='example annual premium INR 17250')])
        model.with_structured_output.return_value = structured
        result = await Generation(model).generate('What does it cover and cost?',
            [{'id':'MOT-002','content':'storm and flood damage; example annual premium INR 17250'}])
        self.assertFalse(result.insufficient)
        self.assertEqual(len(result.claims), 2)

    async def test_motor_recommendation_without_own_damage_cap_is_rejected(self):
        from backend.app.schemas import Claim
        model = MagicMock(); structured = AsyncMock()
        structured.ainvoke.return_value = GroundedAnswer(insufficient=False, claims=[Claim(
            text='Comprehensive is an option for your INR 1000000 car.', source_id='MOT-002',
            quote='Accidental collision damage')])
        model.with_structured_output.return_value = structured
        evidence = [{'id':'MOT-002','content':'Product Type: Private car\nPlan Tier: Comprehensive\nCoverage: Accidental collision damage\nProperty Limit Inr Per Event: 800000'}]
        result = await Generation(model).generate('Recommend an option for my car', evidence)
        self.assertTrue(result.insufficient)
        self.assertEqual(result.claims, [])

    async def test_motor_recommendation_with_own_damage_cap_can_proceed(self):
        from backend.app.schemas import Claim
        model = MagicMock(); structured = AsyncMock()
        structured.ainvoke.return_value = GroundedAnswer(insufficient=False, claims=[Claim(
            text='Comprehensive is an option, with an own-damage limit of INR 800000 per event.', source_id='MOT-002',
            quote='Property Limit Inr Per Event: 800000')])
        model.with_structured_output.return_value = structured
        evidence = [{'id':'MOT-002','content':'Product Type: Private car\nPlan Tier: Comprehensive\nCoverage: Accidental collision damage\nProperty Limit Inr Per Event: 800000'}]
        result = await Generation(model).generate('Recommend an option for my car', evidence)
        self.assertFalse(result.insufficient)
        self.assertEqual(len(result.claims), 1)


@unittest.skipUnless(os.getenv('INSUREOPS_LIVE_RECOMMENDATION_TEST') == '1', 'Live provider test is opt-in')
class LiveRecommendationTests(unittest.IsolatedAsyncioTestCase):
    async def test_asks_for_insurance_needs_without_inventing_premium(self):
        from backend.app.config import settings
        from backend.app.services.llm import create_chat_model
        filename = Path('pc_insurance_demo_datasets/01_motor_auto.csv')
        with filename.open(encoding='utf-8-sig', newline='') as file:
            records = list(csv.DictReader(file))[:3]
        evidence = [{'id': row['policy_id'], 'content': ' | '.join(k+': '+v for k,v in row.items())} for row in records]
        result = await Generation(create_chat_model(settings())).generate(
            'I am buying a car for INR 1000000; which insurance should I choose?', evidence)
        self.assertTrue(result.insufficient)
        self.assertFalse(result.claims)
        self.assertTrue(result.clarification)
