import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readEvents } from './sse.js';

test('parses split UTF-8 and CRLF boundaries without losing events', async () => {
  const bytes = new TextEncoder().encode('event: answer\r\ndata: {"text":"₹ policy"}\r\n\r\nevent: done\ndata: {"ok":true}\n\n');
  const body = new ReadableStream({ start(controller) { for (const byte of bytes) controller.enqueue(Uint8Array.of(byte)); controller.close(); } });
  const events = [];
  await readEvents(body, (event, data) => events.push([event, data]));
  assert.deepEqual(events, [['answer', { text: '₹ policy' }], ['done', { ok: true }]]);
});

test('reports a disconnected incomplete response', async () => {
  const body = new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode('event: status\ndata: {}\n\n')); c.close(); } });
  await assert.rejects(readEvents(body, () => {}), /before the response completed/);
});
