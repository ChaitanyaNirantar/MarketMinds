# MarketMinds

**Live URL:** Not deployed yet. Render deployment configuration and verification steps are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#1-live-service-and-render-setup-aagam). Replace this status with the verified HTTPS URL after launch.

**AI Marketing Manager for small businesses.** Turn a plain-language marketing goal into a strategy, a campaign, and approved posts, then measure it by leads and members instead of likes and use what you learn to plan the next campaign.

```
Goal → Strategy → Campaign → Content → Approval → Publish or export → Results → Learn → Next goal
```

The example business is **Iron Peak Fitness**, a strength-training studio in Champaign, IL.

## Stack

| Concern | Choice |
| --- | --- |
| UI | React 18 + TypeScript + Vite 5 + Tailwind CSS 3 |
| API | Django 5.1 + Django REST Framework 3.15 |
| Database | SQLite (`backend/db.sqlite3`, created on first run) |
| Auth | DRF token auth |

The React app talks to Django at `/api`. In development Vite proxies that to `http://127.0.0.1:8000`.

## Quick start for teammates (macOS)

Everything runs on your own machine with your own keys; nothing secret is in the repo.

1. Install **Python 3.10+**, **Node.js 18.18+** and **[Ollama](https://ollama.com)**, and get a free Groq key at https://console.groq.com/keys.
2. One-time setup in the repo folder:

   ```bash
   python3 -m venv backend/.venv
   backend/.venv/bin/pip install -r backend/requirements.txt
   npm install
   cp .env.example marketminds.env
   ```

3. In `marketminds.env` set `AI_CHAT_PROVIDER=groq` and paste your key after `GROQ_API_KEY=`. `marketminds.env` is Git-ignored; never commit it.
4. Start everything (Ollama, API, AI worker, website) with one command, or double-click the file in Finder:

   ```bash
   ./start-marketminds.command
   ```

   Open http://localhost:5173 and sign up. Your data lives in your own `backend/db.sqlite3`. Close that terminal window to stop. Logs are in `logs/`.

5. Optional: load the team's test business, **Nexora Coffee Lab** (a café and coworking space; its documents are in `docs/examples/nexora/`). Put `NEXORA_LOGIN_PASSWORD=<any 8+ characters>` in `marketminds.env` (or use the file the team shares), then, with the app running so its worker indexes the documents:

   ```bash
   set -a; source marketminds.env; set +a
   backend/.venv/bin/python backend/manage.py seed_nexora
   ```

   Log in as `nexora@nexoracoffee.test`. To post as the team's Instagram test account, set up Instagram connect (below) and press Connect on the Schedule page with the account's login from the team.

Optional extras (the app works without them and tells you what's missing):

| Extra | What you need |
| --- | --- |
| AI post photos | Your own Cloudflare account ID and Workers AI API token, entered in the app on the Content page (Post image). |
| Instagram connect | A Meta app (ask the owner to add you as a tester on the team's app, or create your own), its App ID, App secret and Unified login Configuration ID in `marketminds.env`, and a public HTTPS address: run `cloudflared tunnel --url http://localhost:5173`, put the address it prints in `PUBLIC_APP_URL`, register `<that address>/api/instagram/callback` as a redirect URL in the Meta app (Instagram > API setup with Unified login, and Facebook Login for Business > Settings > Valid OAuth Redirect URIs), then restart. A new tunnel gets a new address, so repeat this each time. |

## Run locally (two terminals)

Requirements: **Python 3.10+** and **Node.js 18.18+**.

**Terminal 1 — Django API**

```bash
chmod +x scripts/start-backend.sh scripts/start-frontend.sh
./scripts/start-backend.sh
```

That migrates SQLite and serves **http://127.0.0.1:8000**.

Or by hand:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo         # reset demo data any time
python manage.py runserver 8000
```

**Terminal 2 — React app**

```bash
./scripts/start-frontend.sh
```

Or: `npm install && npm run dev`

Open **http://localhost:5173** and sign up for an empty workspace. To create the optional demo account, run `python backend/manage.py seed_demo` with the backend environment active (this resets its workspace). Demo credentials:

| | |
| --- | --- |
| Email | `you@business.com` |
| Password | `password123` |

There is also a **Use demo account** link on the login screen. Sign up creates a real (empty) account in SQLite.

Check the API is up: http://127.0.0.1:8000/api/health

Django admin: http://127.0.0.1:8000/admin/ (create a superuser with `python manage.py createsuperuser` if you want it).

## What the backend stores

Approving a post, connecting Facebook, retrying a failed publish, saving results, editing the business profile, and accepting a recommendation all persist in SQLite. Restarting the servers keeps your changes until you run `python manage.py seed_demo` again, which resets the demo account.

PDF/TXT indexing and semantic retrieval use local Ollama by default, or Cloudflare Workers AI with `EMBED_PROVIDER=cloudflare`. Chat uses Ollama or Groq. Hosted embeddings send document chunks and search queries to Cloudflare; Groq receives retrieved passages and business context. See [README_AI.md](README_AI.md) for the local workflow and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the hosted configuration, required worker and data-loss limitations. Instagram connect is a real Meta login; publishing and the other social connections are still simulated.

## Local AI workflow

Follow [README_AI.md](README_AI.md) to install `embeddinggemma` and `qwen3:4b`, start `run_ai_worker` in a separate terminal, and upload a PDF/TXT business brief. The included fictional `docs/examples/harbor-yoga.txt` is a starting example. Review citations and assumptions, then explicitly accept a strategy to create a campaign.

## Screens

| # | Screen | Route |
| --- | --- | --- |
| 1 | Log in / Sign up | `/login` |
| 2 | Business Profile onboarding | `/business/new` |
| 3 | Knowledge Base | `/knowledge` |
| 4 | Goal Entry | `/goals/new` |
| 5 | Strategy Review | `/goals/12/strategy` |
| 6 | Campaign Plan | `/campaigns/7` |
| 7 | Content Approval Queue | `/campaigns/7/content` |
| 8 | Schedule and Publishing | `/schedule` |
| 9 | Enter or Import Results | `/campaigns/7/results` |
| 10 | Dashboard | `/dashboard` |
| 11 | Campaign Analytics | `/campaigns/7/analytics` |
| 12 | AI Recommendation | `/campaigns/7/recommendation` |

## Project structure

```
backend/                 Django project
  requirements.txt     pinned Python deps
  config/              Django settings and URLs
  api/                 models, views, seed data
src/                   React app
  api.ts               fetch wrapper (Token auth)
  store/AppStore.tsx   loads /api/workspace
scripts/
  start-backend.sh
  start-frontend.sh
```

## Other commands

```bash
npm run build       # type-check and production build
npm run preview     # serve dist/ (still needs Django on :8000)
npm run typecheck
python backend/manage.py seed_demo
```

## Not in this prototype yet

- OCR, DOCX/website ingestion, or live social-platform OAuth and publishing
- Durable hosted storage and a full production security review. The Render demo uses environment-driven production settings, but its free SQLite/upload storage resets on sleep or restart. Local development retains debug defaults; production requires a private secret.
