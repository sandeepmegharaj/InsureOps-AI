"""Extract short, cited answers for the six prototype demonstration prompts."""
import re
from ..schemas import Claim, GroundedAnswer


def demo_answer(query, candidates):
    q = ' '.join(query.casefold().split())
    questions = {
        'what does comprehensive motor insurance cover?': 'coverage',
        'what does liability-only motor insurance cover?': 'liability',
        'which policy can i consider for a new car worth 10 lakh rupees?': 'recommend',
        'which motor policy covers theft and flood damage?': 'theft',
        'what exclusions apply to comprehensive car insurance?': 'exclusions',
        'what does the motor policy say about deductibles?': 'deductible',
    }
    kind = questions.get(q)
    if not kind:
        return None
    code = 'MOT-001' if kind == 'liability' else 'MOT-002'
    row = next((r for r in candidates if (r.get('clause') or '').upper() == code), None)
    if not row:
        return None
    fields = {}
    for line in row['content'].splitlines():
        if ': ' in line:
            k, v = line.split(': ', 1)
            fields[k.casefold()] = v.strip()
    name = fields.get('policy name')
    if not name:
        return None
    def claim(field, text):
        quote = next((line for line in row['content'].splitlines() if line.casefold().startswith(field + ': ')), '')
        if len(quote) < 12:
            return None
        return Claim(source_id=str(row['id']), quote=quote, text=text)
    claims = []
    if kind in ('coverage', 'liability', 'theft', 'recommend'):
        coverage = fields.get('coverage')
        if not coverage:
            return None
        lead = f'{name} covers {coverage}.'
        if kind == 'recommend':
            lead = f'You could consider {name}. Its coverage includes {coverage}.'
        claims.append(claim('coverage', lead))
    if kind in ('recommend',):
        limit = fields.get('property limit inr per event')
        if not limit or not limit.isdigit():
            return None
        claims.append(claim('property limit inr per event', f'Its own-damage limit is INR {int(limit):,} per event, less than the car value; it is a fictional example.'))
    if kind == 'exclusions':
        exclusion = fields.get('exclusions')
        if not exclusion:
            return None
        claims.append(claim('exclusions', f'{name}: {exclusion}'))
    if kind == 'deductible':
        deductible, conditions = fields.get('deductible inr per event'), fields.get('conditions and sublimits')
        if not deductible or not deductible.isdigit() or not conditions:
            return None
        claims.append(claim('deductible inr per event', f'{name} lists an INR {int(deductible):,} deductible per event.'))
        claims.append(claim('conditions and sublimits', conditions))
    if any(c is None for c in claims):
        return None
    return GroundedAnswer(insufficient=False, claims=claims)
