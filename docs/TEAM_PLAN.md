# MarketMinds: final sprint plan (P2-A4)

**Deadline:** Tuesday, December 8, 2026, 11:59 PM (GitHub `main` + 3-minute video on Canvas).
**Presentation:** Friday, December 11, 2026.
**Graded against:** the six parts of P2-A3 (100 points). The first draft scored 97/100; the TA's comment: *"The Django templates are missing (-3 points)"*. This plan closes that gap and every other one we found.

**Team:** Prathamesh Mulay, Aagam Shah, Chaitanya Nirantar, Shivani.

**Using an AI coding agent?** Point it at [AGENTS.md](../AGENTS.md) and your brief: [Aagam](briefs/aagam.md), [Chaitanya](briefs/chaitanya.md), [Shivani](briefs/shivani.md). They list the exact files, models, helpers and commands.

Nobody needs Prathamesh or the Instagram account to finish their part. Instagram connect is optional; publishing stays simulated and is listed as a limitation.

## Already completed (Prathamesh)

Most of the product is built and on `feature/ai-post-drafting` (PR #4): AI post drafting from the owner's documents with citation checks, per-industry goal wording, hook swaps, real calendar scheduling, AI post photos (Cloudflare FLUX.2, each owner's own key), copy-caption and image download, AI performance recommendations, one-click Instagram connect (Meta Unified login), the Nexora Coffee Lab test business with `seed_nexora`, and the Groq free-tier reliability fixes (commit `672f87c`). The work below is the final stretch.

## Prathamesh: account settings and security (Part 2.4, Part 5.5)

| # | Task | Status |
|---|---|---|
| P1 | **Account settings page** (`/settings`, in the sidebar and mobile menu): change email and change password, each requiring the current password. | ✅ Done |
| P2 | **Django password rules** (`AUTH_PASSWORD_VALIDATORS`: minimum length, common-password, all-numeric and similar-to-email checks), applied at sign-up and password change. They were switched off before. | ✅ Done |
| P3 | **Real logout:** `POST /api/auth/logout` deletes the token on the server; changing the password replaces the token so other devices are signed out. | ✅ Done |
| P4 | **Delete account:** type "DELETE" plus the current password; removes the user, business, documents, campaigns, posts, results, Instagram token and the private uploaded files. | ✅ Done |
| P5 | Removed the dead "Forgot password?" button (email resets need an email service: listed as a limitation). | ✅ Done |
| P6 | Tests in `backend/api/tests/test_account.py`: weak passwords rejected, logout revokes the token, wrong current password rejected, taken email rejected, deletion removes only that account and its files. | ✅ Done (68 tests pass) |
| P7 | Add Aagam as a Developer on the Meta app and register the live Render URL's `/api/instagram/callback` (pairs with A7). | After the live URL exists |
| P8 | Review and approve each teammate's PR before the 5 PM code freeze. | Tue Dec 8 |

Shivani: please describe P1–P6 in the security section of the docs (Part 5.5: authentication, input validation, user privacy).

---

## Step 0 (tonight, before anything else)

1. **Chaitanya:** merge PR #4 (`feature/ai-post-drafting`) into `main`. All recent work (Groq strategy fixes, Nexora test business, Unified Instagram login, real schedule dates) is only on that branch, and graders look at `main`.
2. **Everyone:** pull `main`, follow *Quick start for teammates* in `README.md`, run `backend/manage.py seed_nexora`, log in as Nexora and generate one strategy. Use **your own free Groq key**: the free tier allows 8,000 tokens per minute per key, so sharing one key makes everyone hit rate limits.
3. **Everyone:** work on your own branch and open a PR to `main`. Only edit the files you own (table below). If you must touch someone else's file, message them first.

---

## Who owns what

| Area | Owner | Files they own |
|---|---|---|
| Deployment, production security, hosted embeddings | **Aagam** | `Dockerfile`, `render.yaml`, `backend/config/settings.py`, `backend/api/rag/client.py`, `scripts/` |
| Django templates and forms, product UX | **Chaitanya** | new `backend/web/` app (views, forms, templates, urls), `backend/api/admin.py`, `backend/api/models.py` (only `get_absolute_url`), `src/pages/*`, `src/store/*` |
| Evaluation, data export, docs, demo video | **Shivani** | `README.md`, `README_AI.md`, `docs/*`, `backend/api/tests/*`, new `backend/api/exports.py`, new `backend/api/management/commands/run_eval.py`, `.gitignore` |

**Shared files, agreed up front so nobody blocks anyone:**

- `backend/config/urls.py`: Chaitanya adds the `web` app routes; Shivani adds one export route; Aagam adds the React catch-all **last**. Use this URL map:

  | Path | Served by |
  |---|---|
  | `/` (landing), `/accounts/login/`, `/accounts/logout/`, `/reports/...` | Django templates (Chaitanya) |
  | `/api/...` | Django REST API (existing) |
  | `/api/export/...` | CSV/JSON export (Shivani) |
  | `/admin/` | Django admin |
  | everything else (`/dashboard`, `/goal`, `/schedule`, ...) | React app, built and served by Django (Aagam) |

- `INSTALLED_APPS` in `settings.py`: Chaitanya adds `"web"` in his first small PR **tonight**; after that Aagam owns `settings.py`.

---

## Aagam: deployment and production readiness (Part 5, 15 pts)

Goal: one public URL where the full workflow works (sign up → upload document → AI strategy → campaign → AI posts → approve → schedule → results).

| # | Task | Done when |
|---|---|---|
| A1 | **Render web service (free)** via `Dockerfile` + `render.yaml`: build React (`npm ci && npm run build`), serve it from Django with WhiteNoise, run `gunicorn`, and run `manage.py run_ai_worker` in the same container (free Render has no separate worker). | `https://<name>.onrender.com` loads and `/api/health` returns OK |
| A2 | **Hosted embeddings.** Render cannot run Ollama. Add `EMBED_PROVIDER=cloudflare` to `rag/client.py` using Cloudflare Workers AI (check the model list for `embeddinggemma`; otherwise `@cf/baai/bge-base-en-v1.5`). Keep Ollama as the local default. Cloudflare account ID and token are **app-level** secrets in Render's dashboard. | Upload + indexing works on the live site |
| A3 | **Production settings** from environment variables: `DEBUG=False`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, secure cookies, HSTS. | `python manage.py check --deploy` has no serious warnings |
| A4 | **Seed on boot:** the container runs `migrate`, `seed_demo` and `seed_nexora` at start, so a fresh deploy always has the Iron Peak demo and Nexora. (Free Render disk resets on restart; say so in the docs.) | Fresh deploy shows both workspaces |
| A5 | **Rate limiting** with DRF throttling (login, signup, AI generation) and **logging** to stdout (Render collects it). | Hammering login returns 429 |
| A6 | Write the **deployment section** for Shivani's docs: steps to deploy, the environment variables list, the infrastructure needs (CPU/RAM/storage), and real numbers from Render (cold start time, memory use). | Sent to Shivani by Dec 8, 2 PM |
| A7 | *Optional, needs Prathamesh for 2 minutes:* set `PUBLIC_APP_URL` to the Render URL and have Prathamesh add `<url>/api/instagram/callback` in the Meta app. With a stable URL this never changes again. | Connect works on the live site |

Free-tier facts to keep in mind: Render free instances sleep after ~15 minutes idle (first request ~50 s) and have 512 MB RAM. Open the site a minute before recording or presenting.

## Chaitanya: Django templates, forms and product UX (Part 1, 10 pts; Part 2, 25 pts)

Goal: close the TA's −3 and make Part 2 airtight with real server-rendered Django pages (not just the React app).

| # | Task | Done when |
|---|---|---|
| C1 | New Django app `web` with `templates/web/base.html` (nav, messages, footer) and **template inheritance** (`{% extends %}`, `{% block %}`) plus reusable partials (`{% include "web/_post_card.html" %}`). | Every web page extends `base.html` |
| C2 | **Public landing page** at `/`: startup name, problem, target users, value proposition, features, link into the app. | Loads without login |
| C3 | **Login and logout** with Django's auth views and a `LoginView` template; `@login_required` on report pages; users only see their own business (`get_object_or_404(Campaign, pk=..., business__user=request.user)`). | Another user's report URL returns 404 |
| C4 | **Campaign report page** `/reports/campaigns/<id>/` with **model-driven URLs** (`Campaign.get_absolute_url()` used in templates): goal, accepted strategy with citations, posts, schedule and results, plus simple aggregate stats (`Sum`, `Count`). | Linked from a campaign list page `/reports/` |
| C5 | **Django `ModelForm`** to record channel results (`ChannelResult`) on the report page, with `clean()` validation (no negatives, conversions ≤ clicks), error messages and a success message via `django.contrib.messages`. | Bad input shows field errors; good input saves and redirects |
| C6 | **Admin polish:** register every model (`Strategy`, `SocialAccount`, `AIJob`, `KnowledgeChunk`, ...) with `list_display`, `list_filter`, `search_fields`. | Admin is demo-able |
| C7 | **UX fixes in the React app:** send the business industry to the AI context; stop the Cloudflare key error showing twice; label dashboard sample numbers as sample data; check loading, empty and error states on every page; check mobile width. | Walk the whole flow as a new user with no confusing state |
| C8 | Tests for C3–C5 in `backend/web/tests.py` (permission check, form validation, report renders). | `manage.py test` passes |

## Shivani: evaluation, data export, documentation, demo (Part 4, 15 pts; Part 6, 10 pts; video)

Goal: prove the AI works with real measurements, give the product a data-export feature, and make the repo reproducible for a stranger. (The brief requires every member to do technical work, not only documentation: E1–E3 are code.)

| # | Task | Done when |
|---|---|---|
| E1 | **`run_eval` management command** that runs at least 5 realistic tests against the Nexora documents and records input, expected behaviour, actual output, a 1–10 quality score (rubric written in the doc), and latency. Suggested tests: day-pass price lookup (retrieval), strategy for "100 guests in 30 days", post drafts for an accepted strategy, a question the documents can't answer (must ask for information, not invent), a request breaking the restrictions (no fake reviews or health claims). | Results table in `docs/RAG_EVALUATION.md` with real numbers |
| E2 | **Failure analysis and improvement** (4.3, 4.4). Real before/after already exists: on Dec 7, Nexora strategies failed **4 out of 4** times (Groq rate limit, look-alike hyphens and "..."-joined quotes, document numbers in metrics). After commit `672f87c` (token cap, wait-and-retry, verbatim-excerpt quote check, dropping bad lines), they succeed. Re-run `run_eval` to show the after numbers. | Before → change → after table with evidence |
| E3 | **CSV/JSON export** (data feature, 2.5): `/api/export/posts.csv` and `/api/export/results.csv` for the logged-in business, with tests. | Download works; another user's data never appears |
| E4 | **`.gitignore`**: add `*.bin`, `*.safetensors`, `*.pt`, `*.gguf` (`start-marketminds.command` is already tracked). Check `git log` for committed secrets. | Clean repo, quick start works from a fresh clone |
| E5 | **README.md** for graders: startup name and problem, target users, value proposition and differentiation (vs. Canva, Buffer, ChatGPT: ours is grounded in the owner's own documents with citations, and judged by leads, not likes), main features, install, environment variables, database setup, run, how to use the AI, live URL, demo login. | A fresh clone works by following it |
| E6 | **README_AI.md**: models (Groq `gpt-oss-120b`, `embeddinggemma`, FLUX.2 for images) and why (cost, latency, privacy), the full workflow (upload → chunk → embed → retrieve → generate → validate citations → owner approves), output handling, safety, limitations. | Matches the code |
| E7 | **Deployment docs** using Aagam's notes: infrastructure, **cost comparison** (self-hosted Ollama on a VM vs hosted APIs: hardware, monthly cost, latency, maintenance, scalability, privacy), **10,000 daily users** scaling plan with stated assumptions, and security measures. | Section in README or `docs/DEPLOYMENT.md` |
| E8 | **Demo script and video** (≤ 3 min, on the live site), then **submit on Canvas** (repo URL + video link). | Submitted by Dec 8, 10 PM |

**Video plan (record on the live site, Nexora workspace):**

| Time | Show |
|---|---|
| 0:00–0:30 | Problem: small-business owners waste hours on marketing that is measured in likes. Who it's for (local businesses like Nexora Coffee Lab). |
| 0:30–1:45 | Workflow: business profile → upload documents → set goal → schedule → Django report page with results form → CSV export → admin. |
| 1:45–2:30 | AI: generate a strategy, open its citations (quotes from the uploaded documents), draft posts, show a post that respects the restrictions. |
| 2:30–3:00 | Status: what works, limitations (publishing simulated, free-tier rate limits, free hosting sleeps), next priority (live Instagram publishing). |

---

## Timeline

| When | Milestone |
|---|---|
| **Mon Dec 7, tonight** | Step 0 done. Chaitanya's tiny PR (`web` app registered + URLs) merged. Everyone runs the app locally. |
| **Tue Dec 8, 12 PM** | Live URL up (Aagam). Templates, forms, report page in PR (Chaitanya). `run_eval` and export in PR (Shivani). |
| **Tue Dec 8, 2 PM** | Aagam sends deployment notes to Shivani. |
| **Tue Dec 8, 5 PM** | **Code freeze.** Prathamesh has approved every PR; all merged to `main`; Render redeploys `main`; everyone does one full walkthrough on the live site. |
| **Tue Dec 8, 5–9 PM** | Shivani records the video (others review the cut); final README pass. |
| **Tue Dec 8, by 10 PM** | Canvas submission (repo URL + video). Two hours of buffer. |
| **Wed–Thu** | Presentation prep from the video script. |

## Rubric coverage

| P2-A3 part | Points | Covered by |
|---|---|---|
| 1. Product scope and UX | 10 | Chaitanya (C2, C7), Shivani (E5 differentiation) |
| 2. Django development | 25 | Chaitanya (C1–C6, the TA's −3), Prathamesh (P1–P4 authentication), Shivani (E3 data export), existing API |
| 3. AI integration | 25 | Existing RAG + validation; Aagam (A2 hosted embeddings); Shivani (E6 docs) |
| 4. Evaluation | 15 | Shivani (E1, E2) |
| 5. Deployment, cost, production | 15 | Aagam (A1–A6), Shivani (E7), Prathamesh (P2–P4 security) |
| 6. Docs and reproducibility | 10 | Shivani (E4–E6) |

## Rules

- Never commit `marketminds.env`, API keys or passwords. Secrets live in your local `marketminds.env` and in Render's dashboard only.
- Document real results only: the brief says not to fabricate test outcomes.
- Run `backend/.venv/bin/python backend/manage.py test` before every PR.
- If you're blocked for more than 30 minutes, post in the group chat with what you tried.
