# InsureOps AI — Phase 1

Backend-first health-insurance policy intelligence portfolio prototype. This is
not an official Star Health product. The existing ShopLedger application and
`data/db.json` are unchanged; its original `npm start` still runs the POS app.

## Implemented

- One LangGraph agent: input guardrail → query understanding → hybrid retrieval
  → FlashRank reranking → grounded generation → output guardrail.
- PDF validation, private Supabase Storage, PyMuPDF4LLM conversion, page-aware
  Markdown chunking, content-hash deduplication, OCR/manual-review flags.
- OpenAI 1536-dimensional embeddings; one PostgreSQL RPC for filtered dense and
  keyword retrieval with reciprocal rank fusion; CPU reranking.
- Exact citation/quote checks plus an LLM grounding review. Unsupported answers
  abstain; synthetic sources are explicitly labeled.
- AsyncPostgresSaver checkpoints, database conversation history, per-thread
  PostgreSQL advisory locks, fetch-based SSE progress and validated answers.
- Minimal React/Vite/Tailwind portal, browser-local thread list, policy/version
  selection, two-policy comparisons, effective-date filters, expandable sources.
- Claims Copilot is a Phase 2 placeholder. No second agent is implemented.

## Local setup

Use Python 3.12, Node 20.17+, and a Supabase project. Keep at least 1 GB of free
disk space for dependencies and model downloads. Run from the repository root:

```powershell
uv venv --python 3.12 .venv
uv pip sync backend/requirements.lock --python .venv/Scripts/python.exe
Copy-Item .env.example .env
```

Fill in `.env` locally. Never commit secrets:

| Variable | Purpose |
| --- | --- |
| OPENAI_API_KEY | Backend embeddings and chat model |
| OPENAI_BASE_URL | Optional OpenAI-compatible v1 URL; configure this for Azure |
| OPENAI_CHAT_MODEL | Chat model or Azure deployment name; takes precedence over OPENAI_MODEL |
| OPENAI_MODEL | Backward-compatible chat model setting; default gpt-4.1-mini |
| OPENAI_EMBEDDING_MODEL | Embedding model or Azure deployment name; default text-embedding-3-small |
| SUPABASE_URL | Project URL |
| SUPABASE_SECRET_KEY | Backend-only private storage access; accepts sb_secret keys |
| SUPABASE_SERVICE_ROLE_KEY | Optional legacy service-role JWT alternative |
| DATABASE_URL | Supabase direct or session-mode PostgreSQL URL with sslmode=require |
| ADMIN_INGEST_KEY | Local admin endpoint secret; empty disables HTTP ingestion |
| STORAGE_BUCKET | Private bucket, default policy-documents |
| FRONTEND_ORIGIN | Default http://localhost:5173 |
| CHUNK_SIZE / CHUNK_OVERLAP | Default 1400 / 200 characters |
| HYBRID_CANDIDATES / CONTEXT_CHUNKS | Default 20 candidates per policy / 5 final chunks |
| RRF_K / MIN_RERANK_SCORE | Default 60 / 0.25; calibrate on your corpus |
| MAX_PDF_MB | Default 20; align the storage bucket size if changed |

For Azure, set `OPENAI_BASE_URL` to your resource's `/openai/v1/` URL,
`OPENAI_CHAT_MODEL` to the chat deployment, and `OPENAI_EMBEDDING_MODEL` to a
deployment of `text-embedding-3-small`. The shared endpoint is used by both chat
and embeddings. The backend requests 1536-dimensional vectors. Deployment names
may differ from the underlying model names. See Microsoft's
[Azure v1 endpoint guide](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/api-version-lifecycle?tabs=key).

Run `supabase/migrations/001_insureops.sql` once in the Supabase SQL editor.
The migration creates tables, indexes, RLS, the hybrid RPC and a private storage
bucket. No Supabase Auth is used. Use a dedicated backend database role with
access to these tables; the direct database connection is privileged. Use the
session pooler or direct endpoint, not transaction pooling on port 6543.

```powershell
.venv/Scripts/python.exe -m backend.cli setup-checkpoints
.venv/Scripts/python.exe -m backend.app.main
```

The server listens on `127.0.0.1:8000`; API docs are at
<http://127.0.0.1:8000/docs>. Windows startup explicitly creates the selector event
loop required by psycopg, avoiding Uvicorn's Proactor loop. Checkpoint setup is
explicit, not run on each startup.

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Select **Launch Demo → Customer Portal**. The Vite
development server proxies `/api` to FastAPI. No login or registration exists.

## Ingest a policy

A two-page **invented, clearly labeled synthetic policy** is included. It is not
evidence of actual Star Health coverage. Generate it again if needed, then ingest:

```powershell
.venv/Scripts/python.exe tests/fixtures/make_policy.py
.venv/Scripts/python.exe -m backend.cli ingest tests/fixtures/synthetic-policy.pdf --metadata tests/fixtures/synthetic-policy.json
```

Select the fixture in the portal and ask “What is the initial waiting period?”
The answer should cite page 1 and identify the synthetic source. Test a real
public policy only after manually verifying its source URL and version; set
`synthetic: false` and provide `source_url` in its metadata JSON. The service
does not download arbitrary URLs or certify source authenticity.

Files must be valid, unencrypted PDFs, no larger than the configured limit or
500 pages. Any nearly textless page flags the entire document for manual/OCR
review; OCR itself is not implemented. Repeated hashes are not reindexed. Failed
ingestions can be retried with the same PDF. Review-required documents need a
corrected PDF. Documents interrupted during ingestion can remain `processing`;
inspect and reset those administratively before retrying. Raw PDFs remain in
private storage for review. Chunk inserts and the ready status commit together.

HTTP administration is loopback-only and requires `X-Admin-Key`. POST
`/api/admin/ingestions` with multipart `file` and a JSON-string `metadata` field.
This endpoint completes ingestion inline. GET `/api/admin/ingestions` lists the
latest jobs; GET `/api/admin/ingestions/{id}` returns status. Prefer the CLI for
large PDFs. Do not expose these endpoints through a public reverse proxy.

## API and delivery

- GET `/api/health`: liveness and configured state.
- GET `/api/policies`: versions with successfully indexed documents.
- POST `/api/threads`: new thread.
- GET `/api/threads/{id}/messages`: saved transcript.
- POST `/api/threads/{id}/chat`: `{message, policy_ids, version?, effective_date?}`.

SSE events are `status`, `retrieval`, `sources`, `answer`, `error`, and `done`.
The answer is buffered until full output and grounding checks pass. No simulated
token streaming is used. The API persists the validated turn before releasing it.
Reload a thread after a disconnected stream to check whether it was saved.
Provider errors are redacted. No credentials are sent to the browser.

Threads have random IDs, but **this is not secure user isolation**. Anyone with a
thread ID can access it. Never enter real customer or medical data. Public hosting
also needs infrastructure rate/spend limits. Guardrails are not tool authorization:
the policy agent only receives read-only retrieval, with parameterized SQL filters.

## Verification

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -v
node --test frontend/src/sse.test.js
cd frontend
npm run build
```

All 116 backend packages in `backend/requirements.lock` are now installed in
`.venv`; `uv pip check` confirms their declared dependencies are compatible.
Earlier attempts ran out of disk space; installation succeeded after more space
became available. The backend starts successfully in this environment.
Frontend installation completed with disk-space warnings; its lockfile is valid
and the production build subsequently passed. Run `npm ci` to ensure a clean
frontend install when setting up a new checkout.

Initial checks using already-installed Python packages: **22 backend tests
passed, 7 integration/PDF tests skipped; 2 frontend SSE parser tests passed**.
The Vite production build and backend Python compilation passed.
The real FastAPI server was started and `/api/health`
returned HTTP 200 with `configured: false`, then the process was stopped.
These tests use the real LangGraph with deterministic fake external services.

After installing the pinned environment, six configuration/API tests and both
real NeMo compatibility tests passed. Colang now uses the built-in self-check
flows, avoiding conflicting custom action flows. Whole-answer validation remains
the delivery mode.

Supabase project `qwujlsqcbdupaxivcnyd` is configured. Backend secret-key access
was verified and the private `policy-documents` bucket was created and checked.
Codex MCP registration and OAuth login succeeded. No secret is stored in source.
The six policy/chat tables and the hybrid-search RPC have now been migrated.
All four LangGraph checkpoint tables were initialized with public access disabled.
Hybrid fusion, version/date filtering, RLS, the live SSE workflow, transcript
ordering and checkpoint persistence passed checks. Temporary verification data
was removed. Supabase security/performance/health checks returned no warnings.

The local backend connects through the verified IPv4 session pooler on port 5432
because the supplied direct database hostname is IPv6-only. The original direct
URL is retained only in the local environment as `SUPABASE_DIRECT_DATABASE_URL`.
Both application servers are running; `/api/health` reports `configured: true`.

Azure `gpt-4o` and `text-embedding-3-small` (1536 dimensions) are verified live.
Both supplied synthetic policy PDFs are indexed: DEMO Family Shield and DEMO
Essential Care, version 1.0, effective 2026-01-01 (eight chunks, four pages total).
A live comparison returned the correct room caps and co-payments with page citations.
The 17 synthetic claim PDFs are stored privately under `synthetic-demo/claims/`;
they are supporting fixtures for Phase 2 and are not included in policy retrieval.
The complete supplied pack is retained locally in ignored `demo_data/star_health/`,
including a storage manifest. Evaluation answers are excluded from model context.

The native Microsoft C++ runtime is unavailable on this machine. PDF extraction
therefore uses the page-preserving pypdf fallback, and reranking uses the configured
Azure chat model. PyMuPDF4LLM and FlashRank remain the preferred native paths.
Text fallback does not infer section/clause labels from layout. Model reranking
adds an API call and uses model-assessed relevance scores. No OCR is performed;
sparse or unreadable pages still require review. Thirty-three focused workflow,
configuration, API and fallback tests pass. Native FlashRank inference remains
unverified on this machine.

Optional database integration checks use `INSUREOPS_TEST_DATABASE_URL`, pointing
to a **dedicated** Supabase test project with the migration and checkpoint setup
already applied. They validate RRF, policy/version/date filters, and persistence
across checkpoint reconnections. Policy fixture inserts are rolled back and test
checkpoint threads are deleted. With all packages installed, PDF, FlashRank and
NeMo compatibility tests run automatically; FlashRank's first run downloads its
small CPU model. NeMo tests use a deterministic fake chat model, not OpenAI.

## Design references

See the official [AsyncPostgresSaver reference](https://reference.langchain.com/python/langgraph.checkpoint.postgres/aio/AsyncPostgresSaver)
and [NVIDIA RunnableRails guide](https://docs.nvidia.com/nemo/guardrails/latest/integration-with-third-party-libraries/langchain/runnable-rails).
Whole-answer validation is intentional; model-based safety and grounding checks
remain probabilistic. The SQL creates an HNSW index, but its filtered materialized
CTE may use an exact scan on small corpora; benchmark and tune for larger datasets.


## Frontend workspaces

The landing page links to a policy conversation workspace and a synthetic claims team workspace. The policy workspace displays progress events and buffers answers until backend validation; source excerpts are expandable. The claims interface reflects available API data and does not imply completed coverage or payout verification. Some intake and chat endpoints may require the backend to be restarted after updating the source. No backend behavior was changed for this UI phase.

The frontend uses React, Vite, Tailwind and custom CSS/SVG with reduced-motion support. Set VITE_API_BASE_URL to the backend origin when the frontend and backend are hosted separately; leave it empty to use the local Vite proxy. See UI_DESIGN.md for the source review and design decisions.


## Policy knowledge in the workspace

The policy sidebar lists available knowledge documents and their status, page counts and indexed passages. Questions automatically search all ready policy documents; no manual selection is required. The knowledge inventory exposes metadata without storage paths or secrets. When an older backend is running, the frontend can automatically scope up to two policies using its existing API; restart the backend to enable the full inventory and automatic search across more policies. Synthetic policy PDFs remain marked as demonstrations.

A single in-memory-checkpoint run against the configured Azure and Supabase services produced a cited answer in 7.9 seconds. The previous live SSE request took 9.7 seconds and included database checkpointing and transcript persistence; these results are not directly comparable. There is no sub-two-second guarantee. Native FlashRank is unavailable on this Windows system, so the configured chat-model reranking fallback is in use.


## Faster policy workflow

Fast mode is enabled by default. It searches directly for straightforward first-turn questions, uses hybrid retrieval, and falls back to RRF ranking when the native FlashRank dependency cannot load. It batches transcript persistence and checkpoints the fast graph once per turn. Exact source IDs and quoted text are checked, but separate model-based safety and semantic entailment reviews are disabled. A matching quotation does not establish that the generated claim is correct or complete; review the cited text. Set POLICY_SEMANTIC_REVIEW=true to restore a separate semantic review, or POLICY_FAST_MODE=false to restore the original NeMo checks. RERANK_FALLBACK=model enables model reranking when FlashRank is unavailable. The response is delivered only after source-quote checks; progress is limited to start and completion in fast mode.

In three local in-process API tests with live Azure, Supabase, persistent checkpoints and transcripts, cold-to-warm responses took 6.40, 4.33 and 3.44 seconds. This is not a guarantee; provider and database latency vary.


## Fictional P&C recommendation data

The knowledge base contains four synthetic CSV catalogs (motor, home/renters, commercial/business and general/umbrella liability), twelve policy records each. They replace the old health policy documents. Existing health claim rows still reference historical policy metadata but no longer have health wording available for retrieval. Premiums describe fixed fictional example profiles and are not personalized quotes. CSV row numbers and policy codes identify source records.

The agent can ask for a missing recommendation preference and cite policy evidence. Fast mode uses an embedding cache, same-clause deduplication and lexical reranking if native FlashRank is unavailable; keyword retrieval is PostgreSQL full-text ranking, not BM25. No semantic review runs by default. These are fictional prototypes and recommendations should be reviewed against cited conditions.
