import asyncio
import json
import re


def sse(event, data):
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n'


async def chat_events(graph, repo, thread_id, payload):
    yield sse('status', {'stage': 'started', 'delivery': 'validated_answer'})
    try:
        async with repo.thread_lock(thread_id) as acquired:
            if not acquired:
                yield sse('error', {'message': 'This conversation already has a running request.'})
                yield sse('done', {'ok': False})
                return
            # DB transcript is authoritative, including after an interrupted graph run.
            history = await repo.history(thread_id)
            initial = {'question': payload.message,
                       'history': [{'role': m['role'], 'content': m['content']} for m in history[-16:]],
                       'filters': payload.model_dump(mode='json', exclude={'message'})}
            result = None
            async with asyncio.timeout(180):
                async for mode, update in graph.astream(initial,
                    config={'configurable': {'thread_id': str(thread_id)}}, stream_mode=['updates', 'custom']):
                    if mode == 'custom':
                        yield sse('status', update)
                        continue
                    for node, value in update.items():
                        yield sse('status', {'stage': node})
                        if node == 'reranking':
                            yield sse('retrieval', {'count': len(value.get('evidence', []))})
                        if node == 'output_guardrail':
                            result = value
            if result is None:
                raise RuntimeError('Agent did not produce a validated result')
            # Deliver the validated answer promptly while persisting it before completion.
            yield sse('sources', result['sources'])
            # Stream validated text, not provisional model tokens. Joining every
            # delta reproduces the final answer exactly, including whitespace.
            for delta in re.findall(r'\S+\s*|\s+', result['answer']):
                yield sse('token', {'text': delta})
            yield sse('answer', {'text': result['answer']})
            try:
                await repo.save_turn(thread_id, payload.message, result['answer'], result['sources'])
            except Exception:
                yield sse('error', {'message': 'The answer was generated, but the conversation could not be saved.'})
                yield sse('done', {'ok': False})
                return
            yield sse('done', {'ok': True})
    except asyncio.CancelledError:
        raise
    except Exception:
        # Never return provider exceptions, connection strings, or raw drafts.
        yield sse('error', {'message': 'The workflow could not complete. Check backend configuration and try again.'})
        yield sse('done', {'ok': False})
