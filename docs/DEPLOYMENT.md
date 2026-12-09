# Deployment, cost and production readiness

MarketMinds runs as one Django service (API, server pages and the built React app) plus one AI worker, with text generation on Groq. At class scale it costs nothing on free tiers. At 10,000 daily users we estimate about **$1,380 a month**, three-quarters of it Groq tokens, so AI usage, not servers, is the cost and the main bottleneck.

Prices were checked on **December 8, 2026**; sources are at the end. Groq raised `gpt-oss-120b` prices on December 1, 2026, and the estimates use the new prices.

## 1. Deployment

> **Aagam to complete this section** from his Render deployment (team plan tasks A1–A6): the live URL, the exact build and start commands, the environment variables set in Render, and the measured cold-start time and memory use. The plan below is what the team agreed in `docs/TEAM_PLAN.md`; replace "planned" with what was actually done.

Planned setup on Render (free web service):

1. **Build:** a `Dockerfile` installs Python requirements, runs `npm ci && npm run build`, and collects static files; Django serves the React build with WhiteNoise.
2. **Start:** the container runs `migrate`, `seed_demo` and `seed_nexora`, then `gunicorn` for the web app and `manage.py run_ai_worker` in the same container (free Render has no separate worker).
3. **Production settings from environment variables:** `DEBUG=False`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, secure cookies and HSTS; checked with `python manage.py check --deploy`.
4. **AI keys as Render secrets:** `AI_CHAT_PROVIDER=groq`, `GROQ_API_KEY`, and Cloudflare credentials for hosted embeddings, because Render cannot run Ollama.

Free-tier behaviour to expect: the service sleeps after 15 minutes without traffic, so the first request takes longer; the disk resets on restart, so the database and uploads are re-created from the seed commands.

**Current state of `main` (December 8):** `settings.py` still has `DEBUG = True`, a development `SECRET_KEY` and local-only `ALLOWED_HOSTS`. Item 3 must land before the site is public.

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
| Rate limiting | AI generation: one active job per business and at most 5 new requests a minute. Login and signup throttling is planned (team plan A5) |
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
