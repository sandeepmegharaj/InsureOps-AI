from backend.app.services.demo_answers import demo_answer
from backend.app.services.safety import verify_claims

ROW = {'id': 'one', 'clause': 'MOT-002', 'content': '''Policy Name: DEMO Private car Comprehensive
Coverage: Theft and flood damage
Exclusions: Wear and tear is excluded.
Property Limit Inr Per Event: 800000
Deductible Inr Per Event: 5000
Conditions And Sublimits: Deductible applies to each insured vehicle damage or theft claim.'''}

def test_demo_recommendation_is_cited_and_mentions_limit():
    result = demo_answer('Which policy can I consider for a new car worth 10 lakh rupees?', [ROW])
    assert verify_claims(result, [ROW])
    assert '800,000' in result.claims[1].text
    assert '?' not in ' '.join(c.text for c in result.claims)

def test_demo_does_not_invent_missing_evidence():
    assert demo_answer('Which motor policy covers theft and flood damage?', []) is None
    assert demo_answer('A different question', [ROW]) is None
