import React from 'react';
import './landing.css';

/** Render actual workflow stages. Callers own state; no activity is simulated. */
export default function AgentWorkflow({ steps = [], label = 'Agent workflow' }) {
  const states = new Set(['pending', 'processing', 'completed', 'failed', 'awaiting-human-review']);
  return <ol className="agent-workflow" aria-label={label}>{steps.map((step, index) => {
    const state = states.has(step.status) ? step.status : 'pending';
    return <li className={'is-' + state} key={step.id || index}><span className="agent-workflow-dot" aria-hidden="true"/><span>{step.label}<span className="sr-only">: {state.replaceAll('-', ' ')}</span></span></li>;
  })}</ol>;
}
