# MarketMinds

**An AI marketing manager for small businesses.** The owner states a goal in plain language. MarketMinds turns it into a strategy, a campaign and ready-to-approve posts, all grounded in the business's own documents, then measures the campaign by leads and members instead of likes, and uses what it learns to plan the next one.

```
Goal → Strategy → Campaign → Content → Approval → Publish or export → Results → Learn → Next goal
```

> **Hosted showcase:** [marketminds-showcase.onrender.com](https://marketminds-showcase.onrender.com). The deployment PR records a working site; it currently serves the teammate fork, not necessarily this submission commit. Free hosting sleeps and loses local data on restart. See [deployment evidence and limitations](docs/DEPLOYMENT.md).
> **Start here:** follow the local setup below, create your own account and upload the included fictional documents. No seeded business, fixed user ID or sample account is required. See the [submission checklist](docs/SUBMISSION.md).

## The problem

Small-business owners such as café, gym and studio owners do their own marketing between serving customers. They have no marketing team and little time, so planning, posting and reading results happen separately or not at all. Generic AI tools make it faster to write, but they invent prices, offers and results the business does not have.

## Target users

Owners and managers of small local businesses who run their own social media and promotions: cafés, fitness studios, barbershops, coworking spaces. Our test business is **Nexora Coffee Lab**, a café and coworking space in Champaign, IL.

## Value proposition and differentiation

MarketMinds plans **from the owner's own documents** and every AI suggestion shows the passage it came from, so the owner can check it before anything goes out.

| Alternative | What it does well | Where MarketMinds differs |
| --- | --- | --- |
| Canva | Designs posts and images | Canva does not decide *what* to say or *why*; MarketMinds plans the campaign from the goal and the documents, then drafts the posts |
| Buffer / Hootsuite | Schedules posts across channels | They publish what you give them; MarketMinds writes and checks the content first and learns from results |
| ChatGPT | Writes anything quickly | It has no access to the business's real prices and rules and can invent them; MarketMinds cites every fact from uploaded documents and rejects invented numbers |

It is also judged by business outcomes (leads, members, bookings), not likes.

## Main features

1. **Knowledge base:** upload PDF or TXT documents (brief, menu and prices, audience, brand guidelines, offer terms). They are split into passages and indexed for search.
2. **AI strategy:** a goal ("100 new guests in 30 days") becomes 2 strategy ideas, each with quoted evidence, assumptions, success metrics and risks. Accepting one creates a campaign.
3. **AI post drafting:** the accepted strategy becomes one cited post per channel (Instagram, Facebook, LinkedIn). The owner edits, approves and schedules them.
4. **Results and analytics:** enter or import results per channel; see the funnel from impressions to members and compare channels.
5. **AI recommendation:** the next step, based on the recorded results and the documents.
6. **Server-rendered reports:** a Django landing page, campaign reports and a results form at `/reports/` (session login).
7. **Data export:** download posts and results as CSV.
8. **Account settings:** change email or password, log out everywhere, delete the account and its files.

## Stack

| Concern | Choice |
| --- | --- |
| UI | React 18 + TypeScript + Vite 7 + Tailwind CSS 3 |
| Server pages | Django templates (`backend/web/`) |
| API | Django 5.2 + Django REST Framework 3.18, token authentication |
| Database | SQLite (`backend/db.sqlite3`, created on first run) |
| AI | Groq `openai/gpt-oss-120b` for text, `embeddinggemma` for search, Cloudflare Workers AI FLUX.2 for optional post images. See [README_AI.md](README_AI.md) |

## Quick start (macOS / Linux)

Everything runs on your own machine with your own keys; nothing secret is in the repository.

1. Install **Python 3.12**, **Node.js 22.12+** and **[Ollama](https://ollama.com)** (used for document search), then run `ollama pull embeddinggemma`. Get a free Groq key at https://console.groq.com/keys.
2. One-time setup in the repository folder:

   ```bash
   python3 -m venv backend/.venv
   backend/.venv/bin/pip install -r backend/requirements.txt
   npm ci
   cp .env.example marketminds.env
   ```

3. In `marketminds.env`, set `AI_CHAT_PROVIDER=groq` and paste your key after `GROQ_API_KEY=`. `marketminds.env` is Git-ignored; never commit it.
4. On macOS, start everything (Ollama, API, AI worker, website) with one command, or double-click the file in Finder. On Linux, use the manual commands below after running `backend/.venv/bin/python backend/manage.py migrate`:

   ```bash
   ./start-marketminds.command
   ```

   Open http://localhost:5173 and sign up. Close that terminal window to stop. Logs are in `logs/`.

5. Optional: load the team's test business, **Nexora Coffee Lab** (documents in `docs/examples/nexora/`). Put `NEXORA_LOGIN_PASSWORD=<any 8+ characters>` in `marketminds.env`, then, with the app running so its worker indexes the documents:

   ```bash
   set -a; source marketminds.env; set +a
   backend/.venv/bin/python backend/manage.py seed_nexora
   ```

   Log in as `nexora@nexoracoffee.test` with that password.

## Windows (PowerShell)

Install Python 3.12, Node.js 22.12+ and Ollama. From a fresh clone:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r requirements.txt
npm ci
Copy-Item .env.example marketminds.env
ollama pull embeddinggemma
```

Edit `marketminds.env`. For Groq, set `AI_CHAT_PROVIDER=groq` and your own `GROQ_API_KEY`. For fully local text generation, keep `AI_CHAT_PROVIDER=ollama` and run `ollama pull qwen3:4b`. Keep Ollama running, then run `./start-marketminds.ps1`.

Alternatively, open three PowerShell terminals in the repository root and dot-source `. ./scripts/load-env.ps1` in each. Run `backend/.venv/Scripts/python backend/manage.py migrate` once, then start these separately:

```powershell
backend/.venv/Scripts/python backend/manage.py runserver 127.0.0.1:8000
backend/.venv/Scripts/python backend/manage.py run_ai_worker
npm run dev
```

The launcher parses environment values without executing the file. It starts no sample accounts and keeps API/worker logs under the ignored `logs/` directory. Document extraction retains its wall timeout on Windows; Unix CPU limits and Linux memory limits are unavailable there.

## Environment variables

Set these in `marketminds.env` (copied from `.env.example`). The file is not loaded automatically: `start-marketminds.command` loads it, and for manual commands run `set -a; source marketminds.env; set +a` first.

| Variable | Meaning |
| --- | --- |
| `DJANGO_DEBUG`, `DJANGO_SECRET_KEY` | Local defaults are debug on and a development key. Production requires debug off and a strong, private key |
| `DJANGO_ALLOWED_HOSTS` / `ALLOWED_HOSTS` | Comma-separated hostnames; Render adds its exact service hostname automatically |
| `DJANGO_CSRF_TRUSTED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` | Trusted HTTPS origins for production forms |
| `DJANGO_TRUST_PROXY` | Set to `1` only behind a trusted TLS proxy; Render is detected automatically |
| `EMBED_PROVIDER`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Local Ollama by default; hosted Cloudflare embeddings require server credentials and send chunks/queries externally |
| `MARKETMINDS_SEED_SAMPLES` | Optional hosted sample accounts (`0` by default); unrelated to normal signup and uploads |
| `MARKETMINDS_DEMO_RESET` | Local reset API opt-in (`0` by default); always blocked with debug off |
| `AI_CHAT_PROVIDER` | `groq` (hosted, fast; the deployed setting) or `ollama` (local, private, slower) |
| `GROQ_API_KEY` | Your own Groq key; required when the provider is `groq` |
| `GROQ_CHAT_MODEL` | Groq model, default `openai/gpt-oss-120b` |
| `OLLAMA_BASE_URL` | Local Ollama address, default `http://127.0.0.1:11434` |
| `OLLAMA_EMBED_MODEL` | Embedding model for document search, default `embeddinggemma` |
| `OLLAMA_CHAT_MODEL` | Local text model when the provider is `ollama`, default `qwen3:4b` |
| `AI_TIMEOUT_SECONDS` | Time allowed for one AI generation, default 120 |
| `MARKETMINDS_DATABASE`, `MARKETMINDS_MEDIA_ROOT` | Optional paths for the database and private uploads |
| `NEXORA_LOGIN_PASSWORD` | Password for the Nexora test account created by `seed_nexora` |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_CONFIG_ID`, `PUBLIC_APP_URL` | Optional Instagram connect (Meta app details and the public address) |
| `CLOUDFLARE_IMAGE_MODEL` | Model for optional AI post images; each owner enters their own Cloudflare key in the app |

## Database setup

```bash
backend/.venv/bin/python backend/manage.py migrate        # create or update the SQLite database
backend/.venv/bin/python backend/manage.py seed_demo      # optional: reset the Iron Peak Fitness demo account
backend/.venv/bin/python backend/manage.py seed_nexora    # optional: create the Nexora test business
backend/.venv/bin/python backend/manage.py createsuperuser  # optional: for Django admin
```

`seed_demo` creates `you@business.com` / `password123` (a local demo account with sample data) and **resets** that account each time it runs.

## Run manually (three terminals)

Load the environment in each terminal first: `set -a; source marketminds.env; set +a`.

```bash
backend/.venv/bin/python backend/manage.py runserver 127.0.0.1:8000   # 1: API and Django pages
backend/.venv/bin/python backend/manage.py run_ai_worker              # 2: AI worker (indexing and generation)
npm run dev                                                           # 3: React app on http://localhost:5173
```

Without the worker, uploads and AI requests stay "queued".

| Page | Address (local) |
| --- | --- |
| React app | http://localhost:5173 |
| Landing page, reports, results form | http://127.0.0.1:8000/ and http://127.0.0.1:8000/reports/ |
| Django admin | http://127.0.0.1:8000/admin/ |
| Health check | http://127.0.0.1:8000/api/health |
| CSV exports (logged in) | `/api/export/posts.csv`, `/api/export/results.csv` |

## How to use the AI

1. **Knowledge Base:** upload documents with a category (start with a Business brief). Wait for "Indexed".
2. **Goals:** describe the goal; click **Generate strategy**.
3. **Strategy page:** read each idea's quoted evidence, assumptions and risks; edit if needed and **accept** one. This creates the campaign.
4. **Campaign → Content:** click **Draft posts**, review the cited drafts and add the ones you want to the queue; approve and schedule them.
5. **Results → Recommendation:** after entering results, generate a recommendation based on the recorded numbers.

Every AI answer is checked before you see it: quotes must be copied word for word from your documents, and invented numbers, links and claims such as "guaranteed" are rejected. See [README_AI.md](README_AI.md) for the pipeline and [docs/RAG_EVALUATION.md](docs/RAG_EVALUATION.md) for measured results.

## Tests and evaluation

```bash
backend/.venv/bin/python backend/manage.py test api web                  # automated tests (AI calls are mocked)
backend/.venv/bin/python -m unittest discover -s scripts -p test_deployment.py
backend/.venv/bin/python backend/manage.py makemigrations --check --dry-run
backend/.venv/bin/python backend/manage.py run_eval --output docs/evaluation/new-run.json   # real AI evaluation
npm run build                                                            # type-check and production build
```

On Windows, replace `backend/.venv/bin/python` with `backend/.venv/Scripts/python`. CI runs the offline checks on both Windows and Linux.

`run_eval` uses real models in a temporary database and never overwrites a report. Results and failure analysis: [docs/RAG_EVALUATION.md](docs/RAG_EVALUATION.md). Deployment, costs and scaling: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Project structure

```
backend/
  config/              Django settings and URLs
  api/                 models, REST API, AI pipeline (rag/), exports, management commands, tests
  web/                 server-rendered landing page, reports and results form
src/                   React app (pages, components, store)
docs/                  evaluation, deployment, team plan, example business documents
scripts/               start scripts, evaluation and browser test scripts
```

## Limitations

- Publishing to social platforms is simulated in `main`; Instagram connect (login) is real.
- No OCR, DOCX or website ingestion.
- The local setup uses SQLite and a single AI worker; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for what changes in production.
- Groq's free tier allows 8,000 tokens per minute, so back-to-back AI requests can wait for the rate limit.
