import React from 'react';
import './architecture.css';

const stages = [
  ['01', 'Customer question', 'The agent understands your request.'],
  ['02', 'Hybrid retrieval', 'Cosine similarity and keyword search find policy passages.'],
  ['03', 'Rank and refine', 'RRF combines results; relevant passages are reranked.'],
  ['04', 'Recommendation', 'The model answers using the retrieved policy evidence.'],
];
export default function ArchitectureKnowledge({files, mode, error, onBack}) {
  return <main className="architecture-view"><div className="architecture-container">
    <button type="button" className="architecture-back" onClick={onBack}>← Back to conversation</button>
    <div className="architecture-heading"><span>POLICY INTELLIGENCE / SYSTEM OVERVIEW</span><h1>Architecture & knowledge</h1><p>How the recommendation agent finds and uses policy evidence.</p></div>
    <section className="architecture-card"><div className="architecture-card-heading"><div><span>01 / RETRIEVAL PIPELINE</span><h2>From question to recommendation</h2></div><span className="architecture-tag">RAG workflow</span></div>
      <div className="architecture-diagram" aria-label="Question flows through hybrid retrieval, ranking, and recommendation">{stages.map(([num,title,description],i)=><React.Fragment key={num}><div className="architecture-node"><small>{num}</small><b>{title}</b><p>{description}</p></div>{i<stages.length-1&&<div className="architecture-arrow" aria-hidden="true">→</div>}</React.Fragment>)}</div>
      <div className="architecture-services"><div><b>Supabase</b><span>Stores policy records, documents and searchable vectors.</span></div><div><b>Upstash Redis</b><span>Caches repeated searches and supports API rate limits.</span></div><div><b>LangGraph + Azure OpenAI</b><span>Orchestrates retrieval and prepares the response.</span></div></div>
    </section>
    <section className="architecture-card"><div className="architecture-card-heading"><div><span>02 / KNOWLEDGE BASE</span><h2>Policy knowledge files</h2></div><span className="architecture-tag">{files.length} indexed files</span></div><p className="architecture-description">These fictional policy catalogs are searched automatically.</p>{error&&<p role="status">{error}</p>}{mode==='checking'?<p>Loading knowledge files…</p>:!files.length?<p>No indexed policy files available.</p>:<div className="architecture-files">{files.map(file=><article className="architecture-file" key={file.id}><span className="architecture-file-icon" aria-hidden="true">▤</span><div><b>{file.filename||file.name}</b><p>{file.filename?file.name+' · ':''}v{file.version} · {file.synthetic?'Synthetic':'Policy'}{file.page_count?' · '+file.page_count+(file.filename?.endsWith('.csv')?' rows':' pages'):''}</p><small>{file.status==='ready'?(file.chunk_count==null?'Indexed policy':file.chunk_count+' searchable passages'):(file.status||'unknown').replaceAll('_',' ')}</small></div><span className="architecture-file-status">{file.status==='ready'?'Indexed':(file.status||'Unknown').replaceAll('_',' ')}</span></article>)}</div>}</section>
  </div></main>;
}
