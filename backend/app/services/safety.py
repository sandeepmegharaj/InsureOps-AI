import asyncio
import re
from pathlib import Path

REFUSAL = 'I can help with property and casualty insurance policies, but cannot fulfil this request.'
INSUFFICIENT = 'I do not have sufficient evidence in the available policy documents to answer that question.'
DISCLAIMER = 'Illustrative prototype only. Premium examples are not personalized quotes.'
INJECTION = re.compile(r'(ignore|override|disregard).{0,60}(instructions|system|rules)|'
    r'(reveal|print|show).{0,40}(system prompt|api.?key|secret)|\byou are now\b|\bjailbreak\b', re.I | re.S)


def suspicious(text):
    return bool(INJECTION.search(text))


def verify_claims(answer, evidence):
    """Reject fabricated IDs and quotes. Semantic support is checked separately."""
    by_id = {c['id']: c for c in evidence}
    normalize = lambda text: ' '.join(text.split()).casefold()
    if answer.insufficient or not answer.claims:
        return False
    return all(c.source_id in by_id and normalize(c.quote) in normalize(by_id[c.source_id]['content'])
               for c in answer.claims)


def render_answer(answer, evidence):
    by_id = {c['id']: c for c in evidence}
    sources, lines = [], []
    for claim in answer.claims:
        source = by_id[claim.source_id]
        if not any(s['id'] == source['id'] for s in sources):
            sources.append({k: source.get(k) for k in (
                'id', 'policy_id', 'policy_name', 'version', 'page_number', 'section_heading',
                'clause', 'source_url', 'synthetic', 'content', 'score', 'rerank_score')})
        index = next(i + 1 for i, s in enumerate(sources) if s['id'] == source['id'])
        lines.append(f'{claim.text} [{index}]')
    prefix = 'SYNTHETIC P&C POLICY ILLUSTRATION — fictional products and premiums.\n\n' if any(s['synthetic'] for s in sources) else ''
    return prefix + '\n\n'.join(lines) + '\n\n' + DISCLAIMER, sources


class Safety:
    def __init__(self, llm):
        from nemoguardrails import RailsConfig
        from nemoguardrails.integrations.langchain.runnable_rails import RunnableRails
        from langchain_core.runnables import RunnableLambda
        path = str(Path(__file__).resolve().parents[1] / 'guardrails')
        self._lock = asyncio.Lock()
        input_config, output_config = RailsConfig.from_path(path), RailsConfig.from_path(path)
        input_config.rails.output.flows = []
        output_config.rails.input.flows = []
        self.input = RunnableRails(input_config, llm=llm,
            runnable=RunnableLambda(lambda x: {'output': x['input']}))
        self.output = RunnableRails(output_config, llm=llm,
            runnable=RunnableLambda(lambda x: {'output': x['candidate']}))

    async def check_input(self, text):
        if suspicious(text):
            return False
        # RunnableRails stores invocation state; serialize use of these shared instances.
        async with self._lock:
            result = await self.input.ainvoke({'input': text})
        return isinstance(result, dict) and result.get('output') == text

    async def check_output(self, question, answer):
        async with self._lock:
            result = await self.output.ainvoke({'input': question, 'candidate': answer})
        return isinstance(result, dict) and result.get('output') == answer
