# Deployment

## 1. Live service and Render setup (Aagam)

**Live URL:** https://marketminds-showcase.onrender.com — live and verified December 8, 2026 (CST). Health JSON, React login page, JavaScript and CSS returned HTTP 200.

Service: `srv-dccaccu8bjmc73dv1k2g`, My Workspace, Ohio, free plan. [Render dashboard](https://dashboard.render.com/web/srv-dccaccu8bjmc73dv1k2g). The showcase currently deploys `aagamshah15/MarketMinds`, branch `codex/main-deployment`, with automatic deployment on commits. This branch starts from team main and adds the deployment changes below. After review and merge, switch Render to the team repository/main. The checked-in Blueprint targets that final main setup. Set the service health-check path to `/api/health` in Render Settings; direct service creation did not expose that option.

Local validation: 85 Django tests and seven deployment regression tests passed; frontend build, migration drift check, and production subprocess smoke check passed. Local startup to health was 2.521 seconds; this is **not** a Render cold-start measurement. Render Docker image build succeeded. Live AI inference remains unverified; measured Render memory and cold-start evidence is below.

### Source and architecture

This deployment change starts from the team's `main` commit `7b6df4bfccf7ccb45c7c5b661c64dfe571156e9f` in `ChaitanyaNirantar/MarketMinds`. It retains the React application and Django server-rendered pages. It does not include the separate experimental application.

One Docker web service runs Gunicorn and one AI worker with shared SQLite and private uploads. A supervisor stops both processes if either exits, allowing Render to restart the service. React assets and Django static files are served by WhiteNoise. `/` remains the Django landing page; `/login` and `/schedule` load React. Files in `private_uploads` are never exposed as static files.

The hosted profile uses Groq for chat and Cloudflare Workers AI for embeddings. **Document chunks and search queries are sent to Cloudflare; retrieved passages and business context are sent to Groq.** Local development still defaults to Ollama. Changing embedding models requires re-uploading/re-indexing documents; the retrieval filter prevents mixing model indexes.

### Build and start commands

Render runtime: **Docker**, repository root, `Dockerfile` at `./Dockerfile`, health path `/api/health`. Use the free plan explicitly. Docker builds use the Dockerfile rather than separate native-runtime Build Command and Start Command fields.

| Stage | Exact command |
| --- | --- |
| Frontend build in Node stage | `npm ci --no-audit --no-fund` then `npm run build` |
| Backend installation in Python stage | `pip install --no-cache-dir -r backend/requirements.txt` |
| Static collection in image build | `DJANGO_DEBUG=1 python backend/manage.py collectstatic --noinput` |
| Container startup | `sh scripts/start-production.sh` |
| Startup preparation, from `backend/` | `python manage.py check`, `python manage.py migrate --noinput`, `python manage.py seed_demo --keep`, `python manage.py seed_nexora` |
| AI worker | `python manage.py run_ai_worker` |
| Web process, from `backend/` | `python -m gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60 --access-logfile - --error-logfile -` |

`PORT` defaults to 8000 outside Render. The build-time debug setting is for static collection only; the final image sets `DJANGO_DEBUG=0` and refuses to start without a strong runtime secret. Do not use `runserver` or Vite's preview server as the public server.

To build locally with Docker running: `docker build -t marketminds-showcase .`. The image contains no API keys, databases or uploads.

### Render environment variables

Enter secret values in Render's Environment settings, never in source control or this table. The Blueprint prompts for required secrets. Django does not automatically load `marketminds.env`.

| Name | Setting / purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required. Blueprint-generated private random value of at least 50 characters. Development fallback and weak values are rejected when debug is off. |
| `DJANGO_DEBUG` | `0` on Render. |
| `RENDER_EXTERNAL_HOSTNAME` | Provided by Render; settings add this exact hostname to `ALLOWED_HOSTS`. |
| `ALLOWED_HOSTS` | Optional comma-separated additional hosts; use exact custom domains, without a scheme. No wildcard is needed. |
| `PUBLIC_APP_URL` | Exact public HTTPS origin assigned to this service. Also used for Instagram redirects. |
| `CSRF_TRUSTED_ORIGINS` | The same HTTPS origin, or comma-separated HTTPS origins if using a custom domain. |
| `AI_CHAT_PROVIDER` | `groq`. |
| `GROQ_API_KEY` | Required secret for hosted text generation. Use a server key with sufficient quota for the demo. |
| `GROQ_CHAT_MODEL` | Optional; defaults to `openai/gpt-oss-120b`. |
| `EMBED_PROVIDER` | `cloudflare`. |
| `CLOUDFLARE_ACCOUNT_ID` | Required Cloudflare account identifier (32 hexadecimal characters). |
| `CLOUDFLARE_API_TOKEN` | Required secret with Workers AI access for embeddings. |
| `CLOUDFLARE_EMBED_MODEL` | Optional; defaults to `@cf/baai/bge-base-en-v1.5`. |
| `AI_TIMEOUT_SECONDS` | Optional; defaults to `120`. AI inference runs in the separate worker. |
| `NEXORA_LOGIN_PASSWORD` | Required private sample-workspace password, at least 8 characters. Never print it or store it in the repo. |
| `NEXORA_LOGIN_EMAIL` | Optional; defaults to `nexora@nexoracoffee.test`. |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_CONFIG_ID` | Optional. Set only for the team's Meta app and register the exact `/api/instagram/callback` URL there. |
| `CLOUDFLARE_IMAGE_MODEL` | Optional image model. Image-generation credentials are separately entered by each owner in the app. |
| `MARKETMINDS_DATABASE`, `MARKETMINDS_MEDIA_ROOT` | Optional paths, defaulting to SQLite and private uploads under `backend/`. A different local path does not make Render's free disk persistent. |
| `PORT` | Set by Render. Startup binds to `0.0.0.0` on this port. |

The production settings enable secure session/CSRF cookies, HTTPS redirects and one-hour HSTS. The forwarded-protocol header is trusted only behind Render's TLS proxy. Do not expose this setup directly on an untrusted network that can supply that header. Production CORS is disabled because the frontend and API use the same origin. Login/signup share a 10/minute anonymous-IP quota; generation POSTs have a 20/hour user quota. GET polling does not consume generation quota. These in-memory limits reset on restart and are not a complete abuse-prevention system.

### Launch steps and verification

1. Review and merge this deployment change into the team's `main`. For a temporary preview, select the reviewed feature branch explicitly. Do not deploy the experimental repository.
2. In Render, create a **Blueprint** from the team repository and choose the **Free** plan. Alternatively create a Docker web service with the configuration above. Enter server keys privately. Start the deployment.
3. Copy the service's actual HTTPS URL. Set `PUBLIC_APP_URL` and `CSRF_TRUSTED_ORIGINS` to it, and redeploy. Confirm the exact hostname is in the effective allowed-host list.
4. Verify `/api/health` returns HTTP 200 with `ok: true`; load `/`, `/login`, `/schedule`, `/accounts/login/` and a campaign deep link. Verify `/static/web/site.css` and React `/assets/...` load. Unknown API paths and private-upload paths must return 404, not the SPA.
5. Sign up with a disposable account. Upload `docs/examples/nexora/1-business-brief.txt`; wait for **Indexed**. Generate a strategy, inspect its citations, accept it, generate posts, approve and schedule one, then save results. A health check alone does not verify AI or the worker.
6. Check logs for worker errors and provider quota failures. Record a successful strategy job's `latency_ms`; keep it separate from cold-start time. Do not publish access tokens, passwords or documents in evidence.
7. Update the live URL at the top of this section and `README.md`; fill the measured fields below from this exact deployed commit.

### Cold start and memory

| Item | Current evidence |
| --- | --- |
| Render plan allocation | Free web service: **512 MB RAM, 0.1 CPU**. This is the plan allowance, not measured application usage. |
| Idle sleep | Render documents sleep after **15 minutes** without inbound traffic. |
| Provider startup guidance | Render estimates about **one minute** to wake. This is not a MarketMinds measurement. Startup migrations, sample seeding and re-indexing can add time. |
| Measured cold start | **66.911 seconds** from first wake request to valid application health JSON; **68.376 seconds** to React login HTML. One trial, started `2026-12-09T01:21:08.054738Z` (December 8 CST). Login HTML check does not measure browser rendering or AI readiness. |
| Measured idle memory | **124.9–125.4 MiB** (130,969,600–131,497,980 bytes), 11 Render samples at 60-second resolution from `2026-12-09T01:08:00Z` through `01:18:00Z`. Approximately 24.4–24.5% of the reported 512 MiB limit. |
| Measured peak memory during indexing/generation | **Not measured under a controlled indexing/generation workload.** Idle samples are not a workload peak. |
| Measured hosted strategy latency | **Not measured: live strategy run required.** Server variable names are present, but that alone does not validate provider credentials. |

Measurement evidence: deployed commit `71bc5d85fabd2c9ebeffb3d0e7f94ab70a82a097`, free plan, Ohio. Idle samples came from instance ending `p2wjx`. Its last logged inbound request was `01:04:43Z`; Gunicorn received SIGTERM at `01:19:42Z` and shut down at `01:19:43Z`. The first timed request was sent after this confirmed idle shutdown; four health attempts were needed. The wake created a new instance ending `qtqb8`. Timing used a monotonic client clock, 20-second per-request timeout and two-second retry gaps, so it measures observed user wait rather than exact process-ready time. No secrets were captured.

Measurement procedure: record the deployed commit, plan, UTC timestamp and sample count. Let the service sleep without polling it. Time from the first request until `/api/health` returns the application's JSON, not Render's loading page. Also record when a real browser can use the app. In Render Metrics, record the stable idle memory after startup and the peak during a TXT/PDF indexing and strategy run. Report these separately. Do not substitute the plan's 512 MB limit, local Mac RSS or model-inference time for actual Render measurements.

### Persistence and showcase limits

Render's free filesystem is ephemeral: SQLite, uploaded documents and account-entered integration tokens are lost on redeploy, restart or idle spin-down. The startup script recreates the public Iron Peak demo and the private Nexora sample workspace, then queues sample documents for indexing. `seed_demo --keep` avoids resetting that demo's workspace when the database still exists. `seed_nexora` refreshes the sample profile/products; use separate accounts for non-sample work. Seeding is not backup or recovery of users' data.

For the **December 11, 2026 showcase**, open the site early, wait for Nexora's documents to finish indexing, and test one strategy before presenting. Keep the original demo inputs and a local demonstration available if the service sleeps, quota is exhausted or a provider is unavailable. Persistent customer use requires durable storage and a broader security review.

The app intentionally retains the public demo login and `/api/seed` behavior from `main`. Anyone can use/reset that demo. Do not enter real customer information or private provider credentials into the public demo account. Use the password-protected Nexora workspace or a new account for showcase setup. The existing Django 5.1.7 dependency also needs a separately tested upgrade to a supported release before real production use.

Cloudflare's embedding model has a 512-token input limit. Existing chunks are up to 1,200 characters, which is not a guaranteed token bound, especially for unusual text or languages. Validate the showcase documents after deployment; oversized inputs may require shorter documents/chunks. Provider credentials and real hosted quality have not been validated by offline tests.

### Sources and local validation

- [Render free-instance behavior and ephemeral storage](https://render.com/docs/free)
- [Render compute plans](https://render.com/docs/compute-plans)
- [Render Django deployment](https://render.com/docs/deploy-django)
- [Cloudflare embedding model and input limit](https://developers.cloudflare.com/workers-ai/models/bge-base-en-v1.5/)
- [Django deployment checklist](https://docs.djangoproject.com/en/5.1/howto/deployment/checklist/)

Run from the repository root:

```sh
npm ci
npm run build
backend/.venv/bin/python backend/manage.py collectstatic --noinput
backend/.venv/bin/python backend/manage.py test api web
backend/.venv/bin/python -m unittest discover -s scripts -p test_deployment.py
backend/.venv/bin/python backend/manage.py makemigrations --check --dry-run
```

For `manage.py check --deploy`, export `DJANGO_DEBUG=0` and a generated secret privately, together with the deployment host/origin settings. HSTS subdomain/preload warnings are intentional: a demo hostname should not opt other domains into HSTS or preload. No weak-key or debug-enabled warning should remain.
