# Repository guidance

## Layout and boundaries
- InsureOps AI: Python 3.12 FastAPI backend in backend/app/; React 19, Vite, Tailwind and CSS frontend in frontend/src/.
- Policy workflow: agents/policy.py, tools/retrieval.py, services/generation.py, services/policy_cache.py, api/streaming.py; Supabase PostgreSQL hybrid retrieval and private storage, optional Upstash Redis cache and rate limiting. Migrations are in supabase/migrations/.
- Synthetic P&C catalogs are in pc_insurance_demo_datasets/; claims demo data is in demo_data/. Tests are in tests/; frontend SSE tests are in frontend/src/sse.test.js.
- Legacy ShopLedger POS: server.js, config.js, routes/, lib/, public/ and data/db.json. Do not change or reset its data incidentally. For invoice changes, inspect checkout, pricing, tax and reconciliation together; preserve historical invoice meaning unless directed otherwise.
- README.md contains historical InsureOps information; check current code and tests before relying on its implementation/status claims. Do not touch credentials in .env, live Supabase data, generated assets or unrelated app code unless the task requires it.

## Commands (PowerShell; repository root unless noted)
- Backend install: uv venv --python 3.12 .venv; uv pip sync backend/requirements.lock --python .venv/Scripts/python.exe.
- Frontend install: cd frontend; npm ci.
- Backend dev: .venv/Scripts/python.exe -m backend.app.main (127.0.0.1:8000). Frontend dev: cd frontend; npm run dev (127.0.0.1:5173; Vite proxies /api).
- Frontend build: cd frontend; npm run build. Frontend tests: cd frontend; npm test.
- Backend tests: .venv/Scripts/python.exe -m pytest tests -q; select focused tests where appropriate. Integration/live tests may need separate credentials and services.
- Legacy POS: npm install then npm start at root. Root npm test is a failing placeholder, not a suite. No lint script or backend build command is configured.
- Cache demo questions: .venv/Scripts/python.exe -m backend.warm_policy_cache (requires configured external services; writes Redis, TTL 24 hours).

## Conventions and verification
- Follow existing Python, React and CSS patterns; keep UI in frontend, HTTP endpoints in backend API, retrieval/data access and business logic in backend services and repositories. Legacy POS uses CommonJS, two-space indentation and single quotes.
- Keep secrets server-side and out of logs, diffs and output. Do not run tests that write to the checked-in POS database; use isolated fixtures or a dedicated test database. Treat migrations and external data changes as deliberate operations.
- Before completion, run focused tests and applicable frontend build; check live services only when relevant and authorized. Report what passed, what was not run, and any material limitations. Measure actual answer latency when claiming speed, distinguishing progress events from answer text.
