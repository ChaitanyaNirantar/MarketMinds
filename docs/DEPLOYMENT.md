# Deployment

## 1. Live service and Render setup (Aagam)

**Hosted showcase:** https://marketminds-showcase.onrender.com. The following live measurements were recorded by the deployment PR on December 8, 2026 (CST). They describe that deployment commit, not a fresh measurement of this submission branch. Hosted inference still needs a credentialed end-to-end check.

Service: `srv-dccaccu8bjmc73dv1k2g`, My Workspace, Ohio, free plan. [Render dashboard](https://dashboard.render.com/web/srv-dccaccu8bjmc73dv1k2g). The showcase currently deploys `aagamshah15/MarketMinds`, branch `codex/main-deployment`, with automatic deployment on commits. This branch starts from team main and adds the deployment changes below. After review and merge, switch Render to the team repository/main. The checked-in Blueprint targets that final main setup. Set the service health-check path to `/api/health` in Render Settings; direct service creation did not expose that option.

Historical deployment-PR validation: 85 Django tests and seven deployment regression tests passed; frontend build, migration drift check, and production subprocess smoke check passed. Local startup to health was 2.521 seconds; this is **not** a Render cold-start measurement. Render Docker image build succeeded. Live AI inference remains unverified; measured Render memory and cold-start evidence is below.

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
| Startup preparation, from `backend/` | `python manage.py check`, `python manage.py migrate --noinput`; sample seeding runs only with `MARKETMINDS_SEED_SAMPLES=1` |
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
| `MARKETMINDS_SEED_SAMPLES` | `0` by default. Set to `1` only for optional disposable showcase workspaces. Normal signup and uploads never need seeds. |
| `NEXORA_LOGIN_PASSWORD` | Needed only for optional Nexora seeding; private password of at least 8 characters. Never print it or store it in the repo. |
| `DJANGO_TRUST_PROXY` | `1` only behind a trusted HTTPS reverse proxy; Render is detected via its service hostname. |
| `NEXORA_LOGIN_EMAIL` | Optional; defaults to `nexora@nexoracoffee.test`. |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_CONFIG_ID` | Optional. Set only for the team's Meta app and register the exact `/api/instagram/callback` URL there. |
| `CLOUDFLARE_IMAGE_MODEL` | Optional image model. Image-generation credentials are separately entered by each owner in the app. |
| `MARKETMINDS_DATABASE`, `MARKETMINDS_MEDIA_ROOT` | Optional paths, defaulting to SQLite and private uploads under `backend/`. A different local path does not make Render's free disk persistent. |
| `PORT` | Set by Render. Startup binds to `0.0.0.0` on this port. |

The production settings enable secure session/CSRF cookies, HTTPS redirects and one-hour HSTS. The forwarded-protocol header is trusted only behind Render's TLS proxy. Do not expose this setup directly on an untrusted network that can supply that header. Production CORS is disabled because the frontend and API use the same origin. Login has a 10/minute IP quota; signup has a separate 5/hour IP quota; generation POSTs have a 20/hour user quota. GET polling does not consume generation quota. These in-memory limits reset on restart and are not a complete abuse-prevention system.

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

Render's free filesystem is ephemeral: SQLite, uploaded documents and account-entered integration tokens are lost on redeploy, restart or idle spin-down. With the default `MARKETMINDS_SEED_SAMPLES=0`, startup creates no sample accounts. Optional `MARKETMINDS_SEED_SAMPLES=1` creates the public Iron Peak demo and private Nexora sample workspace and queues their documents for indexing. `seed_demo --keep` avoids resetting that demo's workspace when the database still exists. `seed_nexora` refreshes the sample profile/products; use separate accounts for non-sample work. Seeding is not backup or recovery of users' data.

For the **December 11, 2026 showcase**, open the site early, wait for Nexora's documents to finish indexing, and test one strategy before presenting. Keep the original demo inputs and a local demonstration available if the service sleeps, quota is exhausted or a provider is unavailable. Persistent customer use requires durable storage and a broader security review.

This submission upgrades Django to 5.2, disables `/api/seed` whenever debug is off and hides the local demo-login shortcut in production builds. The reset API also needs explicit local opt-in (`MARKETMINDS_DEMO_RESET=1`). Optional `seed_demo` still creates an intentionally public, known-password sample account: use fictional data only. Create your own account for integration credentials and private work.

Cloudflare's embedding model has a 512-token input limit. Existing chunks are up to 1,200 characters, which is not a guaranteed token bound, especially for unusual text or languages. Validate the showcase documents after deployment; oversized inputs may require shorter documents/chunks. Provider credentials and real hosted quality have not been validated by offline tests.

### Sources and local validation

- [Render free-instance behavior and ephemeral storage](https://render.com/docs/free)
- [Render compute plans](https://render.com/docs/compute-plans)
- [Render Django deployment](https://render.com/docs/deploy-django)
- [Cloudflare embedding model and input limit](https://developers.cloudflare.com/workers-ai/models/bge-base-en-v1.5/)
- [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)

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


## 2. Infrastructure requirements

| Resource | Class demo (now) | Notes |
| --- | --- | --- |
| CPU | 0.1–0.5 vCPU | Django mostly waits on Groq; no model runs on the server |
| RAM | 512 MB | Django + gunicorn + worker in one container; no local model is loaded |
| GPU | None | Text generation is on Groq; embeddings on Cloudflare (production) or local Ollama (development) |
| Storage | Under 1 GB | SQLite file plus private uploads (10 MB per file, 20 files per business) |
| Database | SQLite | Fine for one container and a handful of users; Postgres for anything larger |
| AI inference | Groq API (text), Cloudflare Workers AI or Ollama `embeddinggemma` (embeddings) | Measured per generation: about 3,800 input and 1,000 output tokens |

Development machine (local Ollama): `embeddinggemma` is about 622 MB on disk; the optional local text model `qwen3:4b` is about 2.5 GB and took 40–55 s per answer on a MacBook Air in our evaluation.

## 3. Cost comparison

These are the team’s recorded planning estimates and provider-price assumptions, not a new benchmark or a current billing quote. Recheck the linked provider pricing before purchasing infrastructure.

Two realistic ways to run the AI part, compared for MarketMinds:

| Factor | Self-hosted AI (Ollama on a GPU VM) | Hosted AI APIs (Groq + Cloudflare): **our choice** |
| --- | --- | --- |
| Model | `qwen3:4b` (the model we can run on one A10G) | `openai/gpt-oss-120b` on Groq; `bge-base-en-v1.5` embeddings on Cloudflare |
| Hardware | AWS `g5.xlarge`: 1 NVIDIA A10G (24 GB), 4 vCPU, 16 GiB RAM | None to manage |
| Monthly cost, class scale (about 100 generations a day) | About **$734** for one GPU VM on demand, running all month ($1.006/hour), even when idle | **$0** on free tiers; about **$7** of Groq tokens at paid prices |
| Monthly cost, 10,000 daily users | $734 per GPU before load testing; several GPUs likely needed at peak | About **$1,060** of Groq tokens plus about **$20** for embeddings (section 4) |
| Latency | Not measured on a GPU; 40–55 s per answer on a laptop CPU | Measured: 1.1–3.9 s per strategy answer; 22 s for post drafting including rate-limit waits |
| Quality (our evaluation) | Invented a catering offer; changed offer terms in posts | Refused unanswerable and restricted requests correctly; post drafting failed validation once |
| Maintenance | Patching the VM, drivers, model updates, monitoring GPU memory | API keys and rate limits only |
| Scalability | Add GPUs by hand; capacity is fixed per VM | Pay per token; needs a paid tier above the free 8,000 tokens per minute |
| Privacy | Documents and prompts never leave our servers | Retrieved passages, profile, goal and results are sent to Groq for each generation |

**Decision:** hosted APIs. They give better answers in our evaluation, cost far less at our scale, and need no GPU. The privacy trade-off is stated in the app's AI documentation, and the local Ollama option remains for owners who need everything on their own machine.

## 4. Scaling to 10,000 daily active users

### Assumptions

- Each active user starts **1.5 AI generations a day** (strategy, post drafts or recommendation): 15,000 generations a day.
- Each generation uses **3,800 input and 1,000 output tokens per model call**, the average of the five Groq calls we measured, and **1.2 calls** on average because invalid answers get one automatic correction (post drafting needed 2 calls in our run). That is 4,560 input and 1,200 output tokens per generation.
- **20% of the day's generations happen in the busiest hour.**
- 10% of users upload one document a day of about 6,500 tokens.
- Groq paid prices: $0.33 per million input tokens and $0.71 per million output tokens.

### What it adds up to

| Item | Estimate | How |
| --- | --- | --- |
| Groq tokens | 68.4 M input + 18.0 M output a day | 15,000 × 4,560 and 15,000 × 1,200 |
| Groq cost | **about $35 a day, $1,060 a month** | 68.4 × $0.33 + 18.0 × $0.71 |
| Peak load | 50 generations a minute, about 288,000 tokens a minute | 15,000 × 20% ÷ 60; 36 times the free tier's 8,000 tokens per minute |
| Embeddings | about 8.8 M tokens a day, **about $18 a month** + $5 Workers Paid minimum | uploads plus 3 short queries per generation, at $0.067 per million tokens |
| Web service | 2 × Render 2 CPU / 4 GB: **$170 a month** | Django and gunicorn behind Render's load balancer |
| AI workers | 3 × Render 1 CPU / 2 GB: **$75 a month** | Workers mostly wait on Groq, so a few small workers handle many jobs |
| Database | Render Postgres 1 CPU / 4 GB: **$55 a month** + $0.30 per GB of storage | Replaces SQLite |
| **Total** | **about $1,380 a month** | AI tokens are about 77% of it |

### Primary bottleneck

**AI generation: tokens per minute and cost.** Peak demand is 36 times the free tier's limit, so a paid Groq tier with higher limits is required, and every extra correction call adds 20% to the token bill. Second is the app's own design: one worker, SQLite (one writer at a time) and retrieval that scans every chunk of a business in Python.

### How inference cost changes

It grows linearly with generations: about $0.0024 per generation at today's prices. Under the old prices ($0.15/$0.60) the same month would have cost about $630, so provider price changes matter more than server sizing. Ways to cut it: send fewer passages (input is 79% of tokens), fix the post-drafting validation failures that cause second calls, cache results when the documents and goal have not changed, or use `gpt-oss-20b` for simpler tasks.

### Architecture changes needed

- **Postgres instead of SQLite**, with a vector index (for example pgvector) so retrieval does not scan every chunk.
- **A real job queue** (for example Redis with Celery or RQ) and several workers; the current worker supports one process.
- **Object storage** (S3 or Cloudflare R2) for uploads, instead of the container's disk, which resets on restart.
- **Rate limits per user and per business** on AI endpoints, plus a monthly token budget per business.
- **Monitoring:** generation latency, failure rate, tokens per business and Groq 429s, from the `AIJob` records and worker logs.

## 5. Security and reliability

| Area | What MarketMinds does |
| --- | --- |
| Passwords | Django's validators: minimum 8 characters, not similar to the email, not common, not all numbers |
| Logout and password change | Logout deletes the user's API token, so every device is signed out; changing the password issues a new token and invalidates the old one |
| Sensitive actions | Changing email or password and deleting the account all require the current password |
| Account deletion | Removes the user, business, documents, posts, results and Instagram token, then deletes the private files after the database change commits |
| Data isolation | Every API query, the CSV exports, the Django report pages and AI retrieval filter by the signed-in owner's business; tests check that one owner cannot see another's data |
| Input validation | Upload type and size limits (PDF/TXT, 10 MB, 100 pages); text extraction runs in a separate process with time and CPU limits; goal and results forms validate every field |
| AI safety | Documents are treated as data, not instructions; every fact must quote a document word for word; invented numbers, links, guarantees and health claims are rejected; nothing is accepted or scheduled without the owner |
| API keys | Only in environment variables (`marketminds.env` locally, Render secrets in production); `marketminds.env` is Git-ignored; the Groq key is never written to errors or job records; each owner's Cloudflare key is entered in the app |
| CSV exports | Cells starting with `=`, `+`, `-` or `@` are escaped so spreadsheet apps cannot run them as formulas |
| Rate limiting | AI generation: one active job per business and at most 5 new requests a minute. Login: 10 requests/minute/IP; signup: 5/hour/IP; production generation POSTs: 20/hour/user. Limits use process-local cache |
| Error handling | AI failures (timeouts, rate limits, invalid answers) end as a clear job error with nothing saved; stuck jobs are marked failed after 12 minutes |
| Logging | Django and worker logs, including Groq token use per call; on Render these go to the service log |
| Privacy | Passages, profile, goal and results go to Groq when generating; documents are never used to train a model; local Ollama keeps everything on the machine |

## Sources (checked December 8, 2026)

- Groq `openai/gpt-oss-120b` price, $0.33 / $0.71 per million tokens: [Groq model page](https://console.groq.com/docs/model/openai/gpt-oss-120b); change from $0.15 / $0.60 on December 1, 2026: [PricingSaaS](https://pricingsaas.com/news/article/groq-raised-gpt-oss-120b-and-20b-token-prices)
- Render compute ($7, $25, $85 a month), Postgres ($6, $19, $40, $55 a month) and storage ($0.30 per GB): [Render pricing](https://render.com/pricing)
- Render free web services sleep after 15 minutes of inactivity: [Render hosting costs](https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses)
- Cloudflare Workers AI, $0.011 per 1,000 neurons, 10,000 free neurons a day, `bge-base-en-v1.5` at $0.067 per million input tokens: [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/); $5 Workers Paid minimum: [UsagePricing](https://www.usagepricing.com/blueprint/cloudflare-workers-ai)
- AWS `g5.xlarge` (1 A10G, 24 GB) at $1.006 per hour on demand in us-east-1, about $734 a month: [Holori](https://calculator.holori.com/aws/ec2/g5.xlarge/us-east-1), [Vantage](https://instances.vantage.sh/aws/ec2/g5.xlarge)
- Token counts and latencies: `docs/evaluation/nexora-v2-groq.json` and `nexora-v1-local-qwen3.json`
