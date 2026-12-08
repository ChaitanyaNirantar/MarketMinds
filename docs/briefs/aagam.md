# Brief: Aagam (deployment, production settings, hosted embeddings)

Read [AGENTS.md](../../AGENTS.md) first. This brief covers plan items **A1–A7** in [TEAM_PLAN.md](../TEAM_PLAN.md) (Part 5 of the rubric, 15 points).

**Goal:** one public URL on Render's free plan where the whole workflow works: sign up → upload document → AI strategy → campaign → AI posts → approve → schedule → results. It must survive restarts: the data resets, but the demo seeds itself again.

**Branch:** `aagam/deploy`. Open small PRs to `main`, the first one by Tue Dec 8, 12 PM.

## Files you own

- New: `Dockerfile`, `.dockerignore`, `render.yaml`, `scripts/start-production.sh`, `backend/api/throttles.py`
- `backend/config/settings.py` (after Chaitanya's tiny PR adds `"web"` to `INSTALLED_APPS` and the `LOGIN_*` settings; keep those)
- `backend/config/urls.py`: **only** the React catch-all, which must be the **last** entry
- `backend/api/rag/client.py`, `backend/requirements.txt`, `scripts/`
- Shared edits you may make, these lines only: replace `settings.OLLAMA_EMBED_MODEL` with `settings.EMBED_MODEL` in
  - `backend/api/rag/service.py` (lines ~23 and ~138)
  - `backend/api/rag_views.py` (~67 and ~105)
  - `backend/api/management/commands/seed_nexora.py` (~72)
  - `scripts/evaluate-rag.py` (~55)
- Shared edits you may make, these lines only: add `@throttle_classes([...])` decorators on `login`, `signup` in `backend/api/views.py` and `generations` in `backend/api/rag_views.py`.

## Current state (verified in code)

- `requirements.txt`: Django 5.1.7, djangorestframework 3.15.2, django-cors-headers 4.6.0, pypdf 7.1.0, pydantic 2.14.3. **No gunicorn or whitenoise yet.**
- `settings.py`:
  - Hardcoded: `SECRET_KEY = "dev-only-marketminds-not-for-production"`, `DEBUG = True`, `ALLOWED_HOSTS = ["127.0.0.1", "localhost"]`, `STATIC_URL = "static/"`, no `STATIC_ROOT`.
  - From the environment: `MARKETMINDS_DATABASE`, `MARKETMINDS_MEDIA_ROOT`, `OLLAMA_*`, `AI_CHAT_PROVIDER`, `GROQ_*`, `INSTAGRAM_*`, `PUBLIC_APP_URL`, `CLOUDFLARE_IMAGE_MODEL`.
  - `LOGGING` sends the `api` logger to the console at INFO.
- `config/urls.py` has only `admin/` and `api/`.
- The React app builds with `npm run build` (`tsc -b && vite build`) into `dist/`; its asset URLs are under `/assets/`. React routes: `/login`, `/dashboard`, `/business/new`, `/knowledge`, `/goals/...`, `/campaigns/...`, `/schedule`, `/settings`.
- Two embedding paths, both needed:
  - `client.embed(texts)` calls Ollama `/api/embed` and then L2-normalises the vectors. Keep the normalisation for every provider.
  - `client.request()` refuses any Ollama URL that isn't loopback, on purpose, so Ollama can't run on Render.
- The Cloudflare call pattern already exists in `backend/api/post_images.py` (`CLOUDFLARE_URL`, `urllib.request.Request` with a Bearer token). Copy it.
- `AIJob` processing: `manage.py run_ai_worker` loops `service.process_next()`.

## Tasks

### A1: Docker image and Render service

1. Add `gunicorn` and `whitenoise` (pinned versions) to `backend/requirements.txt`.
2. `Dockerfile`, multi-stage:
   - `node:20-slim`: `npm ci && npm run build`.
   - `python:3.12-slim`: `pip install -r backend/requirements.txt`, copy `backend/` and `dist/`, run `collectstatic --noinput`.
   - `CMD ["scripts/start-production.sh"]`.
   - `.dockerignore`: `node_modules`, `backend/.venv`, `*.sqlite3`, `backend/private_uploads`, `marketminds.env`, `logs`, `.git`.
3. `scripts/start-production.sh`:
   ```sh
   set -e; cd backend
   python manage.py migrate --noinput
   python manage.py seed_demo
   python manage.py seed_nexora          # reads NEXORA_LOGIN_EMAIL / NEXORA_LOGIN_PASSWORD from env
   python manage.py run_ai_worker &      # free Render has no separate worker
   exec gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 --timeout 60
   ```
   Run `seed_demo` once locally first to see what it resets. It's fine on a fresh disk.
4. Serve React from Django with WhiteNoise:
   - In settings:
     - `"whitenoise.middleware.WhiteNoiseMiddleware"` right after `SecurityMiddleware`
     - `STATIC_ROOT = BASE_DIR / "staticfiles"`
     - `WHITENOISE_ROOT = BASE_DIR.parent / "dist"`, which serves `/assets/...` and the other root files
   - In `config/urls.py`, the **last** pattern:
     ```python
     re_path(r"^(?!api/|admin/|static/).*$", spa)
     ```
     where `spa` returns `dist/index.html` as an `HttpResponse`. If `dist/index.html` is missing (local dev), return a short 404 text telling the developer to use `npm run dev`.
   - Chaitanya's `""`, `accounts/` and `reports/` routes come **before** it, so `/` stays the Django landing page. React has no `/` route, so nothing is lost.
5. `render.yaml`:
   - one `type: web`, `runtime: docker`, `plan: free`, `healthCheckPath: /api/health`
   - `envVars`:
     - `DJANGO_SECRET_KEY` with `generateValue: true`
     - `DJANGO_DEBUG=0`
     - `AI_CHAT_PROVIDER=groq`
     - `EMBED_PROVIDER=cloudflare`
     - `sync: false` for `GROQ_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `NEXORA_LOGIN_PASSWORD`, `INSTAGRAM_*` and `PUBLIC_APP_URL`. Your human types these in Render's dashboard; **never put their values in the repo.**

**Done when:** `https://<name>.onrender.com/api/health` returns `{"ok": true, ...}`, `/login` loads the React app and a deep link like `/schedule` reloads without a 404.

### A2: Hosted embeddings (Cloudflare Workers AI)

Render can't run Ollama.

1. In settings:
   ```python
   EMBED_PROVIDER = os.environ.get("EMBED_PROVIDER", "ollama")
   CLOUDFLARE_EMBED_MODEL = os.environ.get("CLOUDFLARE_EMBED_MODEL", "@cf/baai/bge-base-en-v1.5")
   EMBED_MODEL = CLOUDFLARE_EMBED_MODEL if EMBED_PROVIDER == "cloudflare" else OLLAMA_EMBED_MODEL
   CLOUDFLARE_ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
   CLOUDFLARE_API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "")
   ```
   Then replace `settings.OLLAMA_EMBED_MODEL` with `settings.EMBED_MODEL` at the lines listed above. `client.embed` keeps using `OLLAMA_EMBED_MODEL` in its Ollama branch. The `embedding_model` filter in `active_sources()` is why this matters: documents indexed with one model are ignored when another is configured.
2. In `client.embed`, when `EMBED_PROVIDER == "cloudflare"`:
   - POST `{"text": texts}` to `https://api.cloudflare.com/client/v4/accounts/<id>/ai/run/<model>` with `Authorization: Bearer <token>`.
   - Vectors are in `result.data`. Send at most 100 texts per call.
   - Then run the **same** validation and normalisation loop.
   - Raise `AIError` with a generic message on failure; never include the token or the response body.
3. Check the chunk size in `backend/api/rag/extract.py` (`chunks()`) against the model's input limit (bge-base: 512 tokens). Shorten chunks only if needed and mention it in the PR.
4. Tests in `backend/api/tests/test_embed_provider.py`: patch the HTTP opener the way `test_groq.py` does. Check that the Cloudflare branch normalises vectors, sends the Bearer header and raises `AIError` on a bad response. Check that the default provider is still Ollama.

**Done when:** on the live site, uploading `docs/examples/nexora/1-business-brief.txt` reaches "Indexed", and generating a strategy cites it.

### A3: Production settings

Driven by the environment, with defaults that keep local development unchanged:

- `SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-...")`
- `DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"`
- `ALLOWED_HOSTS` from a comma list, with the default kept. Add `.onrender.com` in Render.
- `CSRF_TRUSTED_ORIGINS` from env
- When not `DEBUG`:
  - `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE`
  - `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`
  - `SECURE_SSL_REDIRECT`
  - `SECURE_HSTS_SECONDS = 3600`
- `CORS`: none is needed in production because it's the same origin. Keep the dev setting.

**Done when:** `DJANGO_DEBUG=0 DJANGO_SECRET_KEY=x ALLOWED_HOSTS=localhost backend/.venv/bin/python backend/manage.py check --deploy` has no warnings you can't explain in the docs.

### A4: Seed on boot

This is done by `start-production.sh`. Render's free disk is ephemeral, so the SQLite database and uploads reset on every deploy and restart. Write that down as a known limitation.

### A5: Throttling and logging

- `backend/api/throttles.py`: `LoginThrottle(AnonRateThrottle)` with `scope = "login"`, and `AIThrottle(UserRateThrottle)` with `scope = "ai"`.
- In settings: `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {"login": "10/min", "ai": "20/hour"}`.
- Apply `LoginThrottle` to `views.login` and `views.signup`, and `AIThrottle` to `rag_views.generations`.
- The test suite logs in many times and DRF throttles use the shared cache, so make sure `manage.py test api` still passes. If not, call `django.core.cache.cache.clear()` in `setUp` or raise the rates under tests.
- Logging already goes to the console (stdout), and Render collects it. Add `"django"` at WARNING.

**Done when:** an 11th login within a minute returns 429 (a test proves it), and all other tests pass.

### A6: Deployment notes for Shivani

Send them **by Tue 2 PM**:

- the exact deploy steps
- the env-variable table (names only)
- Render plan facts: 512 MB RAM, sleeps after about 15 min idle, the ephemeral disk
- **measured** numbers: cold start in seconds, idle memory from Render metrics, one strategy's latency (`AIJob.latency_ms`, shown in the admin once Chaitanya registers `AIJob`)

### A7 (optional, needs Prathamesh for 2 minutes)

Set `PUBLIC_APP_URL=https://<name>.onrender.com` in Render. Ask Prathamesh to add `https://<name>.onrender.com/api/instagram/callback` to the Meta app.

## Stop and ask your human for

- the Render account
- the Cloudflare account ID and API token (Workers AI permission)
- a Groq key for the server
- `NEXORA_LOGIN_PASSWORD`
- anything in a web dashboard
