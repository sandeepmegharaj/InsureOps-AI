import React, { useState } from 'react';
import './landing.css';

const Icon = ({ name, size = 18 }) => {
  const common = { width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true };
  const icons = {
    arrow: <><path d="M5 12h14M13 6l6 6-6 6"/></>,
    document: <><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h4M9 12h6M9 16h6"/></>,
    search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></>,
    spark: <><path d="M12 3l1.8 5.8L20 11l-6.2 2.2L12 19l-1.8-5.8L4 11l6.2-2.2L12 3z"/><path d="M19 16v4M17 18h4"/></>,
    layers: <><path d="m12 3 9 5-9 5-9-5 9-5z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/></>,
    check: <><circle cx="12" cy="12" r="9"/><path d="m8 12 2.5 2.5L16 9"/></>,
    shield: <><path d="M12 3 20 6v5c0 5-3 8-8 10-5-2-8-5-8-10V6l8-3z"/><path d="m9 12 2 2 4-4"/></>,
    people: <><circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M17 5a3 3 0 0 1 0 6M18 14a5 5 0 0 1 3 5v1"/></>,
  };
  return <svg {...common}>{icons[name]}</svg>;
};

const architecture = [
  { icon: 'document', name: 'Policy documents', description: 'Versioned source material' },
  { icon: 'search', name: 'Hybrid retrieval', description: 'Semantic + keyword search' },
  { icon: 'spark', name: 'Policy RAG Agent', description: 'Evidence-backed answers' },
  { icon: 'layers', name: 'Claims Copilot', description: 'Structured claim review' },
  { icon: 'people', name: 'Human review', description: 'Decisions stay with people' },
];

function Architecture() {
  const [active, setActive] = useState(2);
  return <div className="landing-architecture">
    <div className="architecture-top"><div><span className="architecture-kicker">THE INTELLIGENCE LAYER</span><h3>From documents to decisions</h3></div><span className="architecture-label"><span className="architecture-dot"/>ILLUSTRATIVE FLOW</span></div>
    <div className="architecture-grid" role="group" aria-label="Illustration of the platform architecture">
      {architecture.map((node, i) => <React.Fragment key={node.name}>
        <button type="button" className={'architecture-node' + (active === i ? ' is-active' : '')} onClick={() => setActive(i)} aria-pressed={active === i} aria-label={node.name + ': ' + node.description}>
          <span className="architecture-icon"><Icon name={node.icon}/></span><span className="architecture-node-name">{node.name}</span>
        </button>
        {i < architecture.length - 1 && <span className="architecture-connector" aria-hidden="true"><span/></span>}
      </React.Fragment>)}
    </div>
    <div className="architecture-bottom" aria-live="polite"><span className="architecture-step">0{active + 1} / 05</span><span><strong>{architecture[active].name}</strong><span className="architecture-divider"> / </span>{architecture[active].description}</span><span className="architecture-note">Select a stage to explore <Icon name="arrow" size={14}/></span></div>
  </div>;
}

export default function Landing() {
  return <div className="landing"><header className="landing-nav"><a href="#" className="brand"><span className="brand-mark">i</span><span>insureops<span className="brand-ai"> / AI</span></span></a><nav aria-label="Main navigation"><a href="#capabilities">Platform</a><a href="#customer">Customer portal</a><a href="#team" className="landing-nav-action">Team workspace <span>↗</span></a></nav></header>
    <section className="landing-hero" aria-labelledby="landing-title">
      <div className="landing-hero-copy"><p className="landing-eyebrow"><span/> INTELLIGENCE FOR INSURANCE OPERATIONS</p>
        <h1 id="landing-title">Insurance intelligence,<br/><em>made clearer.</em></h1>
        <p className="landing-lede">From complex policy wording to thoughtful claim review — give your team the context to move forward with confidence.</p>
        <div className="landing-actions"><a href="#customer" className="landing-primary">Explore policy intelligence <Icon name="arrow"/></a><a href="#team" className="landing-secondary">Open team workspace <Icon name="arrow" size={16}/></a></div>
        <p className="landing-hero-foot"><Icon name="shield" size={15}/> Independent prototype · Synthetic examples only</p>
      </div>
      <div className="landing-hero-index" aria-hidden="true"><span>01 / INTELLIGENCE</span><span>DESIGNED FOR CLARITY</span></div>
    </section>
    <Architecture/>
    <section className="landing-section" id="capabilities"><div className="landing-section-heading"><div><p className="landing-eyebrow">BUILT FOR THE WORKFLOW</p><h2>Less searching.<br/><em>More understanding.</em></h2></div><p>Two focused agents bring policy context and claims review together, with people in control at every decision.</p></div>
      <div className="landing-capabilities"><article><span className="landing-feature-index">01 / POLICY INTELLIGENCE</span><span className="landing-feature-icon"><Icon name="search"/></span><h3>Answers with a trail.</h3><p>Explore coverage, waiting periods and exclusions in the context of a selected policy. Follow citations back to the source.</p><a href="#customer">Ask the Policy Agent <Icon name="arrow" size={15}/></a></article>
        <article><span className="landing-feature-index">02 / CLAIMS COPILOT</span><span className="landing-feature-icon"><Icon name="layers"/></span><h3>Review with context.</h3><p>Bring synthetic claim documents and relevant policy guidance into one workspace for a clearer human review.</p><a href="#team">Explore the team workspace <Icon name="arrow" size={15}/></a></article></div>
    </section>
    <section className="landing-method"><div className="landing-method-intro"><p className="landing-eyebrow">THE APPROACH</p><h2>Intelligence you<br/><em>can follow.</em></h2><p>Grounded in documents. Designed around people. Built to make the next step clear.</p></div>
      <div className="landing-method-list"><div><span>01</span><div><h3>Find the right context</h3><p>Hybrid search combines meaning and keywords to retrieve relevant policy passages.</p></div><Icon name="search"/></div><div><span>02</span><div><h3>See the evidence</h3><p>Policy answers include citations so the supporting source is always within reach.</p></div><Icon name="document"/></div><div><span>03</span><div><h3>Keep a person in the loop</h3><p>Claim recommendations are preliminary; a human reviews the assessment and decision.</p></div><Icon name="check"/></div></div>
    </section>
    <section className="landing-final"><div><p className="landing-eyebrow">START EXPLORING</p><h2>Choose your workspace.</h2><p>Two ways to work with the same policy intelligence.</p></div><div className="landing-final-links"><a href="#customer"><span><small>FOR CUSTOMERS</small><strong>Policy workspace</strong><span>Ask questions and review sources</span></span><Icon name="arrow"/></a><a href="#team"><span><small>FOR INSURANCE TEAMS</small><strong>Claims workspace</strong><span>Review synthetic claim assessments</span></span><Icon name="arrow"/></a></div></section>
    <footer className="landing-footer"><span>InsureOps AI <i/> Independent prototype</span><span>Synthetic examples · Not an insurance service</span><a href="#landing-title">Back to top ↑</a></footer>
  </div>;
}
