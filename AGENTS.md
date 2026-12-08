# AGENTS.md: instructions for AI coding agents

Read this whole file before changing anything, then read your person's brief:

| Person | Brief | Area |
|---|---|---|
| Aagam | [docs/briefs/aagam.md](docs/briefs/aagam.md) | Deployment, production settings, hosted embeddings |
| Chaitanya | [docs/briefs/chaitanya.md](docs/briefs/chaitanya.md) | Django templates and forms, admin, React UX |
| Shivani | [docs/briefs/shivani.md](docs/briefs/shivani.md) | Evaluation, CSV export, docs, video |

The full team plan, deadlines and grading rubric are in [docs/TEAM_PLAN.md](docs/TEAM_PLAN.md). **Deadline: Tue Dec 8, 2026, code freeze 5 PM, submission 10 PM.** Prefer small, working, tested changes over ambitious ones.

## What MarketMinds is

An AI marketing assistant for small local businesses. The owner uploads business documents. The app indexes them (RAG), writes a goal-driven marketing strategy with citations quoted from those documents, drafts posts, schedules them, records results and recommends next steps. Every AI claim must be backed by a verbatim quote from the owner's documents, and the server rejects answers that are not.

## Architecture

```
React SPA (src/, Vite, TypeScript, Tailwind)  --/api proxy-->  Django + DRF (backend/)
                                                              |-- api/views.py, rag_views.py, account.py, instagram.py  (function views)
                                                              |-- api/models.py      (all models, one app: "api")
                                                              |-- api/payload.py     (workspace_json: the one big JSON the SPA renders)
                                                              |-- api/rag/           (extract.py, client.py, schemas.py, service.py)
                                                              '-- run_ai_worker      (separate process; processes AIJob rows)
```

- **Auth (API):** DRF `TokenAuthentication`. The SPA stores the token in `localStorage["mm_token"]` (`src/api.ts`). The default permission is `IsAuthenticated`.
- **Tenancy:** one `Business` per `User` (`Business.user` is a `OneToOneField`, `related_name="business"`). **Every query must be scoped to the request's business.** In API views use `business_of(request)` from `api/views.py`. In Django template views filter by `business__user=request.user`.
- **AI jobs are asynchronous.** Views create an `AIJob` row; `backend/manage.py run_ai_worker` picks it up (`process_next()` in `api/rag/service.py`). If the worker isn't running, nothing gets indexed or generated.
- **Models used by the AI:**
  - Chat: Groq `openai/gpt-oss-120b` when `AI_CHAT_PROVIDER=groq`, otherwise local Ollama `qwen3:4b`.
  - Embeddings: local Ollama `embeddinggemma` (`client.embed`).
  - Images: Cloudflare Workers AI FLUX.2. Each owner enters their own key in the app.
- **Validation:** `api/rag/schemas.py` (`validate_answer`, `validate_posts`, `quoted_in`) checks every citation against the retrieved passages. Don't weaken it.
- **Key model relations:**
  - `Goal.business`
  - `Strategy.goal` (one-to-one)
  - `Campaign.business` and `Campaign.goal`
  - `ContentItem.campaign`
  - `ScheduledPost.business`
  - `ChannelResult.campaign`: fields `channel`, `impressions`, `clicks`, `leads`, `members`, `source`
  - `KnowledgeSource.business`, then `KnowledgeChunk.source`
  - `SocialAccount.business`
  - `AIJob.business`
  - Helpers in `api/payload.py`: `current_campaign(business)` and `workspace_json(business)`.

## Run it locally (macOS)

One-time setup:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
npm install
cp .env.example marketminds.env   # then set AI_CHAT_PROVIDER=groq and GROQ_API_KEY=<your own free key>
```

Start everything (Ollama, API on :8000, AI worker, website on :5173):

```bash
./start-marketminds.command
```

Load the team's test business. It needs `NEXORA_LOGIN_PASSWORD=<8+ chars>` in `marketminds.env`, and the app must be running so the worker indexes the documents:

```bash
set -a; source marketminds.env; set +a
backend/.venv/bin/python backend/manage.py seed_nexora
```

Log in at http://localhost:5173 as `nexora@nexoracoffee.test`. `seed_demo` loads the older "Iron Peak" demo workspace.

**Settings come from environment variables only.** Django does not read `marketminds.env` by itself. Run `set -a; source marketminds.env; set +a` in any shell before running `manage.py` commands that need AI keys.

## Checks to run before every commit

```bash
backend/.venv/bin/python backend/manage.py test api      # add your app too, e.g. "api web"
backend/.venv/bin/python backend/manage.py makemigrations --check --dry-run
npx tsc -b                                                # only if you touched src/
npm run build                                             # only if you touched src/ or the build
```

All tests must pass (68 at the time of writing). Tests use an in-memory database and never call real AI services; fake them the way `backend/api/tests/test_groq.py` and `test_rag.py` do.

## Pitfalls that cost us hours

- **The worker doesn't reload code.** After editing anything under `backend/api/rag/` or `run_ai_worker`, restart the app (close and rerun `./start-marketminds.command`).
- **Ollama must be running** for indexing (`ollama serve`; `ollama pull embeddinggemma` once).
- **Groq free tier: 8,000 tokens per minute and 1,000 requests per day per key.** One strategy uses about 3,500 tokens of input. Use your own key; sharing one key causes 429s. `client.groq_chat` already waits and retries.
- `ALLOWED_HOSTS` is `127.0.0.1` and `localhost`. Django test clients that pass other hosts get a 400.
- Never edit an old migration. Add a new one with `makemigrations api` (or `web`).
- Uploaded files live in `backend/private_uploads/` and are private. Never serve that folder publicly.

## Rules (non-negotiable)

1. **Both GitHub repos are public.** Never commit `marketminds.env`, API keys, tokens, passwords, database files or uploads. Never print secret values in logs or chat. Secrets go in your local `marketminds.env` and in Render's dashboard.
2. **Edit only the files your brief says you own.** For a shared file, change only the lines your brief names. If you need something else, stop and ask your human.
3. Work on your own branch, then open a PR to `main` on `ChaitanyaNirantar/MarketMinds`. Prathamesh reviews every PR. Do not push to `main` directly.
4. **Report real results only.** Never invent evaluation numbers, latencies, screenshots or test outcomes; the assignment forbids it. If something can't be measured, say so.
5. Keep the existing behaviour working: sign up → upload document → strategy → campaign → posts → approve → schedule → results. Run the checks above.
6. Match the existing code style: function-based DRF views, short functions, no new dependencies unless your brief lists them.

## Stop and ask your human when

- A task needs a secret, an account sign-up, a paid plan or a dashboard click (Render, Cloudflare, Meta, Canvas).
- You would need to change a file you don't own, delete data, rewrite git history or force-push.
- Tests fail for reasons outside your change, or a migration conflicts.
- The brief and the code disagree. Trust the code, and mention the difference.
