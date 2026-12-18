# Current handoff

- Goal: fast, concise fictional P&C policy recommendations; no follow-up questions. Claims Review remains a separate team workspace.
- Recently changed: policy agent/generation and services/demo_answers.py; retrieval/cache and backend/warm_policy_cache.py; SSE streaming and frontend chat progress components; architecture/knowledge view and Home navigation.
- Six exact demo questions are listed in backend/warm_policy_cache.py. Their retrieved policy evidence is cached in Upstash Redis for 24 hours; exact demo questions use an extractive, cited fast path.
- The UI streams already-validated answer chunks; it does not stream model tokens as they are generated. Redis failure falls back to direct retrieval. Azure model and Supabase availability affect other questions.
- Latest local live test: all six demo questions produced answers; first answer text 1.55–3.07 seconds and completed response 1.85–3.66 seconds. Results vary; no 2-second guarantee.
- Previous checks: frontend build and focused backend tests passed; verify again after changes. Credentials are in local environment; never reproduce them. README includes stale historical status.
- Next: before a recruiter demo, run .venv/Scripts/python.exe -m backend.warm_policy_cache, start backend and frontend using AGENTS.md, then test all six exact questions in new conversations and check citations and latency.
