import React from 'react';
import './chat-progress.css';

export function Thinking({stage}) {
  const ranking = stage === 'reranking';
  const generating = ['response_generation', 'output_guardrail'].includes(stage);
  return <div className="chat-progress" role="status" aria-live="polite">
    {ranking ? <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 5h11v13H5zM8 2h11v13" stroke="currentColor" strokeWidth="1.4"/><path className="page-shimmer" d="M7 9h7M7 12h7" stroke="currentColor" strokeWidth="1.4"/></svg> : generating ? <svg className="generating-sparkle" width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 2.5 13.9 9l6.6 2-6.6 2L12 19.5 10.1 13l-6.6-2 6.6-2L12 2.5Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"/><path d="M18.5 16v4M16.5 18h4" stroke="currentColor" strokeWidth="1.2"/></svg> : <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 3h10l4 4v14H5zM15 3v5h4" stroke="currentColor" strokeWidth="1.4"/><path className="scan-beam" d="M7 12h10" stroke="currentColor" strokeWidth="1.5"/></svg>}
    <span>{ranking ? 'Ranking top matches...' : generating ? 'Generating...'  : 'Searching docs...'}</span>
  </div>;
}
export function CheckedSources({count, seconds}) {
  const [open, setOpen] = React.useState(false);
  return <div className="checked-wrap"><button type="button" className="checked-pill" aria-expanded={open} onClick={()=>setOpen(!open)}>Checked {count} {count === 1 ? 'source' : 'sources'} · {seconds.toFixed(1)}s <span aria-hidden="true">{open ? '−' : '+'}</span></button>{open && <div className="checked-detail">Searched documents · Ranked matches · Prepared response</div>}</div>;
}
