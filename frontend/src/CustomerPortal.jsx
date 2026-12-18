import ArchitectureKnowledge from './ArchitectureKnowledge.jsx';
import React, { useEffect, useRef, useState } from 'react';
import { api } from './api.js';
import { readEvents } from './sse.js';
import { Thinking, CheckedSources } from './ChatProgress.jsx';

const suggestions = ['Recommend insurance for my car.', 'What could protect a rented home?', 'Compare business coverage options.', 'How does umbrella liability work?'];

function Inline({text, onSource}) {
  return text.split(/(\[\d+\]|\*\*[^*]+\*\*)/g).map((piece, i) => {
    if (/^\[\d+\]$/.test(piece)) return <button className="inline-citation" key={i} type="button" onClick={() => onSource(Number(piece.slice(1,-1)))} aria-label={`Show source ${piece.slice(1,-1)}`}>{piece}</button>;
    if (/^\*\*[^*]+\*\*$/.test(piece)) return <strong key={i}>{piece.slice(2,-2)}</strong>;
    return piece;
  });
}
function Answer({text, onSource}) {
  const lines = text.split('\n'); const blocks = [];
  for (let i=0; i<lines.length;) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (line.includes('|') && i+1<lines.length && /^\s*\|?\s*:?-+/.test(lines[i+1])) {
      const cells = row => row.replace(/^\s*\||\|\s*$/g,'').split('|').map(c=>c.trim());
      const header=cells(line); i+=2; const rows=[];
      while(i<lines.length && lines[i].includes('|') && lines[i].trim()) rows.push(cells(lines[i++]));
      blocks.push(<div className="table-scroll" key={i}><table><thead><tr>{header.map((c,j)=><th key={j}>{c}</th>)}</tr></thead><tbody>{rows.map((r,j)=><tr key={j}>{r.map((c,k)=><td key={k}><Inline text={c} onSource={onSource}/></td>)}</tr>)}</tbody></table></div>); continue;
    }
    if (/^#{1,3}\s/.test(line)) { blocks.push(<h3 key={i}><Inline text={line.replace(/^#{1,3}\s+/,'')} onSource={onSource}/></h3>); i++; continue; }
    blocks.push(<p key={i}><Inline text={line.replace(/^[-*]\s+/,'• ')} onSource={onSource}/></p>); i++;
  }
  return <div className="answer-text">{blocks}</div>;
}
function Sources({sources=[], active}) {
  if (!sources.length) return null;
  return <div className="source-list" aria-label="Policy sources"><div className="source-label">REFERENCES <span>{sources.length}</span></div>{sources.map((s,i)=><details key={s.id} open={active===i+1 || undefined} className="source-card"><summary><span className="source-number">{String(i+1).padStart(2,'0')}</span><span><b>{s.policy_name}</b><small>Version {s.version} · {s.section_heading?.toLowerCase().endsWith('.csv') ? 'CSV row' : 'Page'} {s.page_number}{s.synthetic && ' · Synthetic'}</small></span><span className="source-plus">+</span></summary><div className="source-content"><p>{s.section_heading}</p><blockquote>{s.content}</blockquote>{s.source_url && /^https?:\/\//.test(s.source_url) && <a href={s.source_url} target="_blank" rel="noreferrer">View document ↗</a>}</div></details>)}</div>;
}
export default function CustomerPortal() {
  const [policies,setPolicies]=useState([]), [knowledge,setKnowledge]=useState([]), [knowledgeError,setKnowledgeError]=useState(''), [mode,setMode]=useState('checking');
  const [threads,setThreads]=useState(()=>{try{return JSON.parse(localStorage.getItem('insureops-threads')||'[]');}catch{return [];}});
  const [thread,setThread]=useState(null),[messages,setMessages]=useState([]),[question,setQuestion]=useState('');
  const [busy,setBusy]=useState(false),[status,setStatus]=useState(''),[error,setError]=useState(''),[sidebar,setSidebar]=useState(()=>window.matchMedia('(min-width: 761px)').matches),[activeSource,setActiveSource]=useState({});
  const [knowledgeOpen,setKnowledgeOpen]=useState(false), [streamText,setStreamText]=useState('');
  const controller=useRef(null), end=useRef(null);
  useEffect(()=>{let live=true; Promise.all([api('/policies').then(r=>r.json()),api('/knowledge').then(r=>r.json()).catch(()=>null)]).then(([items,files])=>{if(!live)return;setPolicies(items);if(files){setKnowledge(files);setMode('automatic');}else{setKnowledge(items.map(p=>({...p,status:'ready',filename:null,chunk_count:null,page_count:null})));setMode('legacy');if(items.length>2)setKnowledgeError('Restart the backend to search all indexed policies.');}}).catch(e=>{if(live){setError(e.message);setMode('unavailable');}}); return ()=>{live=false;controller.current?.abort();};},[]);
  useEffect(()=>{try{localStorage.setItem('insureops-threads',JSON.stringify(threads));}catch{}},[threads]);
  useEffect(()=>{if(messages.length || status)end.current?.scrollIntoView({block:'nearest'});},[messages,status,streamText]);
  async function openThread(id){setBusy(true);setError('');try{setMessages(await(await api(`/threads/${id}/messages`)).json());setThread(id);}catch(e){setError(e.message);}finally{setBusy(false);}}
  async function send(text){
    if(!text.trim()||busy||!policies.length||mode==='checking'||(mode==='legacy'&&policies.length>2))return; setBusy(true);setError('');setStreamText('');setStatus('started');let id=thread;const startedAt=performance.now();
    try{
      if(!id){const created=await(await api('/threads',{method:'POST'})).json();id=created.id;setThread(id);setThreads(old=>[{id,title:text.slice(0,45)},...old]);}
      setMessages(old=>[...old,{role:'user',content:text}]);setQuestion('');controller.current=new AbortController();
      const response=await api(`/threads/${id}/chat`,{method:'POST',headers:{'Content-Type':'application/json'},signal:controller.current.signal,body:JSON.stringify({message:text,policy_ids:mode==='legacy'?policies.map(p=>p.id):[]})});
      let sources=[], checkedCount=null;
      await readEvents(response.body,(event,data)=>{if(event==='status'){setStatus(data.stage);if(typeof data.count==='number')checkedCount=data.count;} if(event==='sources')sources=data; if(event==='token')setStreamText(old=>old+data.text); if(event==='answer'){setStreamText('');setMessages(old=>[...old,{role:'assistant',content:data.text,sources,checkedCount:checkedCount ?? sources.length,elapsed:(performance.now()-startedAt)/1000}]);}if(event==='error')setError(data.message);});
    }catch(e){setError(e.name==='AbortError'?'Response stopped. Reload the conversation to check its saved history.':e.message);}finally{setBusy(false);setStatus('');setStreamText('');controller.current=null;}
  }
  return <div className={`workspace ${sidebar?'':'sidebar-collapsed'}`}>
    <aside className="chat-sidebar" aria-label="Conversation sidebar"><div className="sidebar-head"><a href="#" className="brand"><span className="brand-mark">i</span><span>insureops<span className="brand-ai"> / AI</span></span></a><button className="icon-button sidebar-toggle" onClick={()=>setSidebar(!sidebar)} aria-label="Collapse sidebar">☰</button></div>
      <button className="new-chat" disabled={busy} onClick={()=>{setKnowledgeOpen(false);setThread(null);setMessages([]);setError('');}}><span>＋</span> New conversation</button><div className="sidebar-label">RECENT CONVERSATIONS</div><div className="thread-list">{threads.length===0&&<p className="sidebar-empty">Your conversations will appear here.</p>}{threads.map(t=><button className={`thread-item ${thread===t.id?'active':''}`} key={t.id} disabled={busy} onClick={()=>{setKnowledgeOpen(false);openThread(t.id);}}><span>◷</span>{t.title}</button>)}</div>
      <section className="knowledge-section" aria-label="File exploration"><div className="knowledge-heading"><span>FILE EXPLORER</span></div><button type="button" className={'architecture-nav '+(knowledgeOpen?'active':'')} onClick={()=>setKnowledgeOpen(true)}>▤ &nbsp; Architecture & knowledge files <span className="knowledge-count">{knowledge.length}</span></button></section>
      <div className="sidebar-bottom"><a href="#" className="sidebar-home">← &nbsp; Home</a><a href="#team">↗ &nbsp; Insurance team portal</a><p>Independent prototype<br/>Synthetic examples only</p></div>
    </aside>
    <div className="chat-main"><header className="workspace-header"><div><button className="icon-button menu-reopen" onClick={()=>setSidebar(true)} aria-label="Open sidebar">☰</button><span className="workspace-crumb">WORKSPACE <span>/</span> P&C RECOMMENDATIONS</span></div><a className="header-link" href="#">← Back to overview</a></header>
      {knowledgeOpen ? <ArchitectureKnowledge files={knowledge} mode={mode} error={knowledgeError} onBack={()=>setKnowledgeOpen(false)}/> : <><div className="chat-scroller"><div className="chat-inner"><div className="chat-title"><div className="eyebrow"><span className="live-dot"/> P&C POLICY INTELLIGENCE</div><h1>P&C insurance recommendation agent.</h1></div>
      <div className="conversation" aria-live="polite">{!messages.length&&<div className="empty-state"><span className="empty-icon">✳</span><h2>Start with a question</h2><p>Ask about the knowledge files. Answers include citations to policy source passages.</p><div className="suggestions">{suggestions.map(q=><button key={q} disabled={busy} onClick={()=>setQuestion(q)}>{q}<span>↗</span></button>)}</div></div>}
      {messages.map((m,i)=><article className={`message ${m.role==='user'?'user-message':'agent-message'}`} key={m.id||i}><div className="message-avatar">{m.role==='user'?'Y':'i'}</div><div className="message-body"><div className="message-heading">{m.role==='user'?'You':'Policy intelligence'}<span>{m.role==='assistant'?(m.sources?.length?'CITED RESPONSE':'FOLLOW-UP'):''}</span></div><Answer text={m.content||''} onSource={n=>setActiveSource(old=>({...old,[i]:n}))}/>{m.role==='assistant'&&<>{m.elapsed != null && <CheckedSources count={m.checkedCount ?? m.sources?.length ?? 0} seconds={m.elapsed}/>}<Sources sources={m.sources} active={activeSource[i]}/><button className="copy-button" onClick={()=>navigator.clipboard?.writeText(m.content).catch(()=>setError('Unable to copy the response.'))}>Copy response</button></>}</div></article>)}{streamText&&<article className="message agent-message streamed-answer"><div className="message-avatar">i</div><div className="message-body"><div className="message-heading">Policy intelligence <span>RESPONSE</span></div><Answer text={streamText} onSource={()=>{}}/></div></article>}<div ref={end}/></div>
      {busy&&status&&!streamText&&<Thinking stage={status}/>}{error&&<div className="error-notice" role="alert">{error}<button onClick={()=>setError('')} aria-label="Dismiss error">×</button></div>}
      </div></div><div className="composer-wrap"><form className="composer" onSubmit={e=>{e.preventDefault();send(question);}}><textarea aria-label="Ask a policy question" value={question} onChange={e=>setQuestion(e.target.value)} maxLength={4000} placeholder="Tell us what you want to protect and your priorities…" disabled={busy} rows={2}/><div className="composer-actions"><span>{policies.length ? `${policies.length} ${policies.length===1?'policy':'policies'} in knowledge` : 'No indexed policies available'}</span>{busy?<button type="button" className="send-button" onClick={()=>controller.current?.abort()}>Stop</button>:<button className="send-button" disabled={!policies.length||!question.trim()||mode==='checking'||(mode==='legacy'&&policies.length>2)} aria-label="Send question">↑</button>}</div></form><p className="composer-foot">Independent prototype · Synthetic examples only · Responses are not insurance advice</p></div>
    </>}
    </div>
  </div>;
}
