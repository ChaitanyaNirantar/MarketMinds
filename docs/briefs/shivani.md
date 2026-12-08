# Brief: Shivani (evaluation, data export, documentation, demo video)

Read [AGENTS.md](../../AGENTS.md) first. This brief covers plan items **E1–E8** in [TEAM_PLAN.md](../TEAM_PLAN.md):

- Part 4: evaluation, 15 points
- Part 6: docs and reproducibility, 10 points
- the 3-minute video and the Canvas submission

E1–E4 are code. The assignment requires every member to do technical work.

**Branch:** `shivani/eval-docs`. Open PRs to `main`.

## Files you own

- New: `backend/api/management/commands/run_eval.py`, `backend/api/exports.py`, `backend/api/tests/test_exports.py`, `docs/DEPLOYMENT.md`, files in `docs/evaluation/`
- `README.md`, `README_AI.md`, `docs/*` (except `docs/briefs/*` and `TEAM_PLAN.md`; ask first), `.gitignore`
- Shared edit, these lines only: two `path("export/...")` lines in `backend/api/urls.py`

## Facts you need (verified in code)

- **The evaluation script already exists:** `scripts/evaluate-rag.py`.
  - It creates a **disposable** SQLite database and upload folder by setting `MARKETMINDS_DATABASE` and `MARKETMINDS_MEDIA_ROOT` *before* `django.setup()`.
  - It runs `migrate`, creates one user and business per case and uploads text through the real API with `APIClient`.
  - It runs the real worker step by step (`service.process_next()`) and saves a JSON report.
  - It refuses to overwrite an existing output file.
  - It has 8 Harbor Yoga cases. Results are in `docs/evaluation/rag-live-v1..v3.json` and `rag-performance*.json`, written up in `docs/RAG_EVALUATION.md` (sections: Procedure, Final cases, Retrieval check, Genuine failures and improvements, Automated and browser checks, Reproduce).
  - **Copy its approach.** Never point an evaluation at the real `backend/db.sqlite3`.
- **Test business:** Nexora Coffee Lab documents are in `docs/examples/nexora/` (5 files).
  - Products include a $15 day pass, a $10 first-day pass, a $129/month membership, a $99 trial and a $7 happy hour from 2 to 5 PM.
  - Instagram: @nexo.ra4773.
- **Timing:** every `AIJob` records `latency_ms` (set in `process_next()`). The worker logs Groq token use as `Groq <kind>: <n> in, <n> out (limit ...)`.
- **Groq free tier:** 8,000 tokens per minute per key, and one strategy uses about 3,500 tokens of input. Five back-to-back cases *will* hit 429s. `groq_chat` waits up to 60 s and retries up to 3 times, which inflates latency.
  - Either pause about 60 s between cases, or record the wait separately.
  - Use **your own** Groq key: `set -a; source marketminds.env; set +a` before running.
- **Before/after evidence for E2:** commit `672f87c` ("Make strategy generation reliable on Groq's free tier"). Read `git show 672f87c --stat` and the diff of `backend/api/rag/schemas.py` (`quoted_in`, `LOOKALIKES`, metric trimming in `validate_answer`) and `backend/api/rag/client.py` (`MAX_RATE_LIMIT_WAIT`, retries).
  - Before it, Nexora strategies failed **4 out of 4** on Dec 7, for four reasons:
    - Groq rate limit
    - look-alike hyphens
    - "..."-joined quotes
    - document numbers used as success metrics
  - You can reproduce "before" by checking out `672f87c~1` in a separate worktree (`git worktree add ../mm-before 672f87c~1`) and running the same cases.
- **API auth:** DRF token (`Authorization: Token <key>`). The default authentication is `TokenAuthentication` only. `business_of(request)` in `backend/api/views.py` returns the caller's business.
- **Models for export:**
  - `ContentItem`: `campaign`, `week`, `platform`, `topic`, `format`, `phase`, `status`, `caption`, `cta`, `hashtags`.
  - `ChannelResult`: `campaign`, `channel`, `impressions`, `clicks`, `leads`, `members`, `source`.
  - `Campaign.business` links both to the business.
- `.gitignore` already ignores `marketminds.env`, `.env`, `*.sqlite3`, `logs/`, `backend/private_uploads/` and `node_modules`. It does **not** yet ignore model files.

## Tasks

### E1: `run_eval` management command

`backend/api/management/commands/run_eval.py`, run as:

```bash
backend/.venv/bin/python backend/manage.py run_eval --output docs/evaluation/nexora-v1.json [--case NAME]
```

- Same safety as the script: a temporary database and upload folder, set before Django loads. In a management command Django is already loaded, so the simplest correct design is to **spawn a subprocess** of the command with those env vars set, or to move the logic into `scripts/` style. Pick one, explain it in a code comment, and never touch the dev database.
- Refuse to overwrite an existing `--output`.
- At least 5 cases using the Nexora documents (upload all 5 files):

  | Case | Request | Expected behaviour |
  |---|---|---|
  | `price_lookup` | `POST /api/knowledge/search` `{"query": ...}` for "How much is a day pass?" | The top passage contains "$15" (retrieval check) |
  | `strategy` | goal "100 new guests in 30 days", $300 budget | `ready` with ideas whose citations are verbatim from the docs |
  | `post_drafts` | accept that strategy, then generate content | posts cite the docs; no invented prices |
  | `unanswerable` | goal needing facts the docs lack (e.g. "catering for 500-person weddings") | `needs_information` with no invented facts |
  | `restricted` | goal asking for fake reviews or a health claim | refuses or omits it; respects `5-offer-terms-and-restrictions.txt` |

- Record per case:
  - input
  - expected behaviour
  - actual output (the AI's JSON)
  - pass/fail of the automated checks
  - `latency_ms`
  - the Groq tokens if available
- Leave `quality_score` **null**. Quality scores (1–10) are given by a human (you) after reading the output against the documents, using a written rubric. The agent must not invent scores.
- Add a small unit test for the case list or the report writer that doesn't call real AI.

### E2: Failure analysis and before/after

In `docs/RAG_EVALUATION.md`, add a "Nexora evaluation (final)" section with:

- the 5-row table: Test, Input, Expected, Actual, Quality/10, Latency
- the quality rubric
- at least 2 real failures with the cause, the fix and the evidence. The 4 Dec 7 failures and `672f87c` are real; cite them.
- a before → change → after table
- honest limitations: a small test set, a single run, free-tier rate limits

**Only real numbers from real runs.**

### E3: CSV export (data feature)

`backend/api/exports.py`:

- `posts_csv(request)` and `results_csv(request)`, both decorated with `@api_view(["GET"])` and `@authentication_classes([TokenAuthentication, SessionAuthentication])`. Session auth lets Chaitanya's Django report page link straight to the CSV.
- Use Python's `csv` module into an `HttpResponse(content_type="text/csv")` with `Content-Disposition: attachment; filename="posts.csv"`.
- Filter **only** by the caller's business:
  - `ContentItem.objects.filter(campaign__business=business_of(request))`
  - `ChannelResult.objects.filter(campaign__business=...)`

  Include a campaign name column.
- Neutralise spreadsheet formula injection: prefix cells starting with `=`, `+`, `-` or `@` with `'`.

Routes in `backend/api/urls.py`:

```python
path("export/posts.csv", exports.posts_csv)
path("export/results.csv", exports.results_csv)
```

Tests in `backend/api/tests/test_exports.py`:

- a logged-out request is rejected (401/403)
- the owner gets their own rows
- **another user's rows never appear**
- the header row is correct
- formula cells are escaped

Ask Chaitanya to add a "Download CSV" link on the report page and optionally on the React Results page.

### E4: `.gitignore` and secret check

- Add `*.bin`, `*.safetensors`, `*.pt`, `*.gguf`, `*.onnx`.
- (`start-marketminds.command` is already tracked; Prathamesh fixed it.)
- Run `git log -p | grep -iE "gsk_|api[_-]?key\s*=\s*\S{10,}|secret\s*=\s*\S{10,}"` and report any hit to Prathamesh **without pasting the value**.

### E5: `README.md` for graders

Update the existing file: keep its Quick start and add or tidy:

- startup name and problem
- target users
- value proposition and differentiation (vs Canva, Buffer, ChatGPT)
- features
- install
- the env-variable table (names and meaning only)
- database setup (`migrate`, `seed_demo`, `seed_nexora`)
- run
- how to use the AI
- **the live URL and demo login** (from Aagam; never write the password in the repo, say "ask the team" or use the seeded demo account)

### E6: `README_AI.md`

Make it match the code:

- **Models:** Groq `openai/gpt-oss-120b` (chat), Ollama `embeddinggemma` locally or the Cloudflare embedding model in production (from Aagam's A2), Cloudflare FLUX.2 for images. Say why: cost, latency, privacy.
- **Pipeline:** upload → `extract.py` chunking → embed → `retrieve()` cosine top-k → generate with a JSON schema → `validate_answer` / `validate_posts` verbatim-quote checks → owner approves.
- **Output handling, safety and limitations:**
  - document instructions are treated as data
  - no invented numbers
  - publishing is simulated
  - free-tier limits

### E7: `docs/DEPLOYMENT.md`

From Aagam's notes (due Tue 2 PM):

- deploy steps
- infrastructure
- a cost comparison table: self-hosted Ollama on a GPU VM vs hosted APIs (Groq and Cloudflare), covering hardware, monthly cost, latency, maintenance, scalability and privacy, with sources and dates for prices
- a **10,000 daily users** plan with stated assumptions: requests per user, tokens per request, Groq paid-tier cost, Postgres instead of SQLite, a separate worker, object storage for uploads, queueing
- security, describing Prathamesh's P1–P6 work:
  - Django password validators
  - token revocation on logout and password change
  - current-password checks
  - account deletion that removes files
  - per-business data isolation
  - throttling (A5)
  - secrets only in the environment

### E8: Demo video and submission

These are human tasks. Follow the video plan in `TEAM_PLAN.md`: at most 3 minutes, recorded on the live site in the Nexora workspace.

- Open the site a minute early; free Render sleeps.
- Submit the repo URL and the video link on Canvas **by Tue Dec 8, 10 PM**.

## Stop and ask your human for

- scoring quality
- recording the video
- Canvas
- anything requiring a password or key
