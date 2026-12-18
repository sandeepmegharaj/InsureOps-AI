# InsureOps Phase 1 workflow

This is separate from the ShopLedger architecture diagram and POS application.
The policy agent supports the customer portal and is also called by the prototype claims workflow.

```mermaid
flowchart TD
  PDF[Local policy PDF + verified metadata] --> Validate[Type, size, integrity, text quality]
  Validate --> Review[OCR/manual review when needed]
  Validate --> Storage[Private Supabase Storage]
  Storage --> Split[PyMuPDF4LLM or pypdf fallback → page-aware chunks]
  Split --> Embed[OpenAI embeddings: 1536 dimensions]
  Embed --> DB[(Supabase PostgreSQL + pgvector + tsvector)]
  User[Customer question + optional policy filters] --> Input[Local input check]
  Input --> Understand[Direct search or follow-up query rewriting]
  Understand --> Search[One SQL RPC: dense + keyword → RRF]
  DB --> Search
  Search --> Rank[FlashRank or RRF-only fallback]
  Rank --> Generate[Structured claims + source IDs + quotes]
  Generate --> Verify[Exact source and quotation checks]
  Verify --> Persist[Persist validated transcript]
  Persist --> SSE[SSE sources + complete validated answer]
  Input -. node checkpoints .-> Checkpoints[AsyncPostgresSaver in Supabase]
  Verify -. node checkpoints .-> Checkpoints
```

The LLM cannot change SQL filters or invoke ingestion. Retrieval is read-only;
database authorization and local administration checks are enforced outside the
agent. Documents and user text are untrusted. No customer authentication or
secure tenant isolation is claimed. Only synthetic customer examples are allowed.

Fast mode combines these steps into one checkpointed graph node to reduce database round trips and emits only start and completion progress. Fast mode removes model-based input/output safety and semantic entailment reviews. Exact quote matching does not prove the generated claim is supported by that quote, and conditions can be omitted. Set POLICY_SEMANTIC_REVIEW=true for a separate grounding review, or POLICY_FAST_MODE=false for the original NeMo checks. RERANK_FALLBACK=model restores model-based reranking when native FlashRank is unavailable. Neither setting guarantees correctness.

The API emits progress throughout the graph but never exposes raw generation or
intermediate checkpoint state. Citation metadata comes from retrieved records,
not generated page numbers. Comparisons require evidence and citations for both
selected policies. Missing or rejected evidence produces an abstention.

The backend dependency set is installed and passes dependency compatibility
checks. Backend startup, the frontend production build, Azure embeddings and a
live two-policy comparison with page citations passed. Two synthetic policy PDFs
are indexed. Seventeen synthetic claim PDFs are stored privately for Phase 2;
evaluation answers remain outside retrieval and model context. The README records
the completed checks and native-library fallback limitations.
