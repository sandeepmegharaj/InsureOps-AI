import asyncio
import re
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.config import get_stream_writer
from ..schemas import GroundedAnswer
from ..services.safety import REFUSAL, INSUFFICIENT, suspicious, verify_claims, render_answer


class PolicyState(TypedDict, total=False):
    question: str
    filters: dict
    history: list
    blocked: bool
    query: str
    intent: str
    candidates: list
    evidence: list
    draft: dict
    answer: str
    sources: list


def build_agent(retrieval, generation, safety, checkpointer, fast_mode=False, semantic_review=False):
    async def input_guardrail(state):
        blocked = suspicious(state['question']) if fast_mode else not await safety.check_input(state['question'])
        return {'blocked': blocked, 'candidates': [], 'evidence': [], 'draft': {},
                'answer': '', 'sources': [], 'query': '', 'intent': ''}

    async def query_understanding(state):
        question = state['question']
        # A first-turn question with no unresolved references can be searched directly.
        ambiguous = re.search(r'\b(it|its|they|them|their|those|these|that|this|same|above|previous|both)\b', question, re.I)
        if fast_mode and not state.get('history') and not ambiguous:
            comparison = bool(re.search(r'\b(compare|comparison|versus|vs|difference|differ|better)\b', question, re.I))
            return {'query': question, 'intent': 'comparison' if comparison else 'question', 'blocked': False}
        plan = await generation.understand(question, state.get('history', []))
        return {'query': plan.query, 'intent': plan.intent, 'blocked': plan.intent == 'out_of_scope'}

    async def policy_retrieval(state):
        ids = state['filters'].get('policy_ids', [])
        # Empty selection means search all ready policy documents. Explicit filters remain scoped.
        if ids:
            rows = await retrieval.search_many(state['query'], state['filters'], ids)
        else:
            rows = await retrieval.search(state['query'], state['filters'])
        return {'candidates': [c for c in rows if not suspicious(c['content'])]}

    async def reranking(state):
        evidence = await retrieval.rerank(state['query'], state['candidates'], state['filters'].get('policy_ids'))
        required = set(state['filters'].get('policy_ids', []))
        if required - {c['policy_id'] for c in evidence}:
            evidence = []
        return {'evidence': evidence}

    async def response_generation(state):
        from ..services.demo_answers import demo_answer
        demo = demo_answer(state['query'], state.get('candidates', []))
        if demo is not None:
            cited = {claim.source_id for claim in demo.claims}
            selected = [c for c in state.get('candidates', []) if str(c['id']) in cited]
            return {'draft': demo.model_dump(), 'evidence': selected}
        if not state['evidence']:
            return {'draft': {}}
        answer = await generation.generate(state['query'], state['evidence'])
        return {'draft': answer.model_dump()}

    async def output_guardrail(state):
        answer, sources = (REFUSAL if state['blocked'] else INSUFFICIENT), []
        if state.get('draft') and not state['blocked']:
            draft = GroundedAnswer.model_validate(state['draft'])
            cited_ids = {claim.source_id for claim in draft.claims}
            cited = [c for c in state['evidence'] if c['id'] in cited_ids]
            cited_policies = {c['policy_id'] for c in cited}
            # Catalog CSV rows use category-level policy IDs and product codes
            # such as MOT-001 in clause. Distinct clauses from other document
            # families do not imply different policies.
            options = {(c['policy_id'], c.get('clause')) if re.fullmatch(
                r'(?:MOT|HOM|BUS|LIA)-[0-9]+', c.get('clause') or '')
                else (c['policy_id'], None) for c in cited}
            ids = state['filters'].get('policy_ids') or []
            complete_comparison = (state['intent'] != 'comparison' or
                                   (len(options) >= 2 and (not ids or set(ids) <= cited_policies)))
            if complete_comparison and verify_claims(draft, state['evidence']):
                candidate, refs = render_answer(draft, state['evidence'])
                if fast_mode:
                    # Exact citations are checked, but semantic entailment is only
                    # verified if the caller opts in to the slower second model call.
                    accepted = not semantic_review or await generation.grounded(state['query'], draft, state['evidence'])
                else:
                    grounded, safe = await asyncio.gather(
                        generation.grounded(state['query'], draft, state['evidence']),
                        safety.check_output(state['question'], candidate))
                    accepted = grounded and safe
                if accepted:
                    answer, sources = candidate, refs
        return {'answer': answer, 'sources': sources,
                'history': (state.get('history', []) + [
                    {'role': 'user', 'content': state['question']},
                    {'role': 'assistant', 'content': answer}])[-16:],
                'draft': {}, 'candidates': [], 'evidence': []}

    if fast_mode:
        async def fast_workflow(state):
            # One checkpoint avoids a database round trip after every stage.
            # Drafts and candidates never leave this node.
            writer = get_stream_writer()
            current = {**state, **await input_guardrail(state)}
            if not current['blocked']:
                current.update(await query_understanding(current))
            if not current['blocked']:
                writer({'stage': 'policy_retrieval'})
                current.update(await policy_retrieval(current))
                writer({'stage': 'reranking'})
                current.update(await reranking(current))
                writer({'stage': 'response_generation', 'count': len(current['evidence'])})
                current.update(await response_generation(current))
            result = await output_guardrail(current)
            return {**result, 'blocked': current['blocked'], 'query': current['query'], 'intent': current['intent']}

        graph = StateGraph(PolicyState)
        graph.add_node('output_guardrail', fast_workflow)
        graph.add_edge(START, 'output_guardrail')
        graph.add_edge('output_guardrail', END)
        return graph.compile(checkpointer=checkpointer)

    graph = StateGraph(PolicyState)
    for name, fn in [('input_guardrail', input_guardrail), ('query_understanding', query_understanding),
                     ('policy_retrieval', policy_retrieval), ('reranking', reranking),
                     ('response_generation', response_generation), ('output_guardrail', output_guardrail)]:
        graph.add_node(name, fn)
    graph.add_edge(START, 'input_guardrail')
    graph.add_conditional_edges('input_guardrail', lambda s: 'output_guardrail' if s['blocked'] else 'query_understanding')
    graph.add_conditional_edges('query_understanding', lambda s: 'output_guardrail' if s['blocked'] else 'policy_retrieval')
    graph.add_edge('policy_retrieval', 'reranking')
    graph.add_edge('reranking', 'response_generation')
    graph.add_edge('response_generation', 'output_guardrail')
    graph.add_edge('output_guardrail', END)
    return graph.compile(checkpointer=checkpointer)
