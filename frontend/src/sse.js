export async function readEvents(body, onEvent) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let completed = false;
  function dispatch(frame) {
    let event = 'message';
    const lines = [];
    for (const line of frame.split(/\r?\n/)) {
      if (line.startsWith('event:')) event = line.slice(6).trim();
      if (line.startsWith('data:')) lines.push(line.slice(5).trimStart());
    }
    if (lines.length) {
      const data = JSON.parse(lines.join('\n'));
      onEvent(event, data);
      if (event === 'done') completed = true;
    }
  }
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      let separator;
      while ((separator = /\r?\n\r?\n/.exec(buffer))) {
        dispatch(buffer.slice(0, separator.index));
        buffer = buffer.slice(separator.index + separator[0].length);
      }
      if (done) break;
    }
    if (!completed) throw new Error('Connection ended before the response completed. Reload this thread before retrying.');
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}
