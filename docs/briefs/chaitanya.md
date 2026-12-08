# Brief: Chaitanya (Django templates and forms, admin, product UX)

Read [AGENTS.md](../../AGENTS.md) first. This brief covers plan items **C1–C8** in [TEAM_PLAN.md](../TEAM_PLAN.md) (Part 1, 10 points, and Part 2, 25 points). It closes the TA's comment: *"The Django templates are missing (-3 points)."* Graders want **server-rendered Django pages** with template inheritance, Django forms, model-driven URLs and login protection, in addition to the React app.

**Branch:** `chaitanya/web`. Open PRs to `main`.

## Step 0, tonight (human actions, in this order)

1. Merge PR #4 (`feature/ai-post-drafting`) into `main`: https://github.com/ChaitanyaNirantar/MarketMinds/pull/4. You own the repo. All recent work is only on that branch.
2. **Tiny PR #1, merge it tonight** so Aagam and Shivani can build on it:
   - Create the app:
     ```bash
     cd backend && .venv/bin/python manage.py startapp web
     ```
   - Add `"web"` to `INSTALLED_APPS` and these settings:
     ```python
     LOGIN_URL = "/accounts/login/"
     LOGIN_REDIRECT_URL = "/reports/"
     LOGOUT_REDIRECT_URL = "/"
     ```
   - Add `path("", include("web.urls"))` to `backend/config/urls.py`, after `api/`.
   - Create `backend/web/urls.py` with `app_name = "web"` and an empty `urlpatterns`.

   After this PR, `settings.py` belongs to Aagam.

## Files you own

- New app `backend/web/`: `views.py`, `forms.py`, `urls.py`, `tests.py`, `templates/web/*.html`, `static/web/site.css`
- `backend/api/admin.py`
- `backend/api/models.py`: **only** add `Campaign.get_absolute_url()`. It's a method, so no migration is needed. Don't change fields.
- `src/pages/*`, `src/store/*`, `src/components/*` (React UX)
- One shared line: add `"industry": b.industry` to the `"business"` dict in `snapshot()` in `backend/api/rag/service.py` (C7).

## Facts you need (verified in code)

- **Users and businesses:**
  - Usernames are the email address (sign-up sets `username=email`).
  - One `Business` per user: `request.user.business`, `Business.user` with `related_name="business"`.
  - Django's built-in `LoginView` works unchanged; label the username field "Email".
- **API vs pages:** the React app uses **token** auth on `/api/...`. Your Django pages use **session** auth (`django.contrib.auth`). They are independent; that's fine.
- **Models** (`backend/api/models.py`):
  - `Campaign`: `business` (FK), `goal` (FK, nullable), `public_id`, `name`, `status`, `objective`, `audience`, `date_range`, `website_visits`, `trial_leads`, `is_current`.
    - Reverse relations: `campaign.content` (ContentItem), `campaign.results` (ChannelResult), `campaign.recommendations`, `campaign.phases`.
  - `Goal`: `text`, `outcome`, `target`, `deadline`, `budget`, `channels`. Its strategy is `goal.strategy`, a one-to-one that may not exist, so use `getattr(goal, "strategy", None)`.
  - `Strategy`: `title`, `status`, `audience`, `messages` (list), `allocation`, `conversion_note`, `evidence` (list of citations).
  - `ContentItem`: `week`, `topic`, `format`, `platform`, `phase`, `status`, `caption`, `cta`, `hashtags`, `evidence`, `image`.
  - `ScheduledPost` (linked to `business`, not campaign): `title`, `platform`, `scheduled_on`, `time`, `status`.
  - `ChannelResult`: `campaign`, `channel`, `impressions`, `clicks`, `leads`, `members`, `source` (the API writes "Typed", seeds write "Imported").
- `TEMPLATES` uses `APP_DIRS: True`, so `backend/web/templates/web/...` is found automatically.
- `settings.PUBLIC_APP_URL` is the React app's address (`http://localhost:5173` locally, the Render URL in production). Use it for "Open the app" links.
- In local dev, Django pages are at http://127.0.0.1:8000/ (the Vite proxy only forwards `/api`). In production Aagam serves everything from one origin, and your routes come **before** his React catch-all.
- **Demo data:**
  - `seed_demo` creates a full campaign with results; log in as its user to see a report.
  - `seed_nexora` creates the Nexora business. It has a campaign only after someone accepts a strategy in the app.

## Tasks

### C1: Base template and partials

- `templates/web/base.html`: `<title>{% block title %}MarketMinds{% endblock %}</title>`, a nav (Home, Reports, Admin for staff, Log in/out), a `{% for message in messages %}` block, `{% block content %}` and a footer.
- Logout must be a **POST form** with `{% csrf_token %}`; Django 5's `LogoutView` rejects GET.
- Partials: `web/_post_card.html` (one `ContentItem`) and `web/_stat.html` (label and value), used with `{% include ... with ... %}`.
- Plain CSS in `static/web/site.css` via `{% load static %}`. There is no Tailwind in Django templates.

### C2: Landing page `/` (public)

A `TemplateView` or function view that renders `web/landing.html` (extends base) with:

- startup name and problem
- target users (small local businesses, like the Nexora Coffee Lab test business)
- value proposition and differentiation: strategies grounded in the owner's own documents with quoted citations, measured by leads and members rather than likes
- the main features
- buttons to the React app (`{{ app_url }}/login`) and to `/reports/`

### C3: Login and logout

Add to `web/urls.py`:

```python
path("accounts/login/", LoginView.as_view(template_name="web/login.html"), name="login")
path("accounts/logout/", LogoutView.as_view(), name="logout")
```

Report views use `@login_required`. Always filter by the owner:

```python
get_object_or_404(Campaign, pk=pk, business__user=request.user)
```

Another user's report URL must return **404**.

### C4: Reports with model-driven URLs

- `/reports/` (`name="reports"`) lists `Campaign.objects.filter(business__user=request.user)`. Each row links via `{{ campaign.get_absolute_url }}`.
- `Campaign.get_absolute_url()` returns `reverse("web:campaign_report", args=[self.pk])`.
- `/reports/campaigns/<int:pk>/` (`name="campaign_report"`) shows:
  - the goal
  - the accepted strategy and its citations (`strategy.evidence`)
  - the posts (`campaign.content.all()`, rendered with `_post_card.html`)
  - the scheduled posts (`ScheduledPost.objects.filter(business=campaign.business).order_by("scheduled_on")`)
  - a results table
  - totals from `campaign.results.aggregate(Sum("impressions"), Sum("clicks"), Sum("leads"), Sum("members"))`, plus `Count` of posts by status
- Handle a campaign with no strategy and no results gracefully, with empty states and no 500s.

### C5: `ModelForm` for channel results

- `forms.ChannelResultForm(forms.ModelForm)` with `model = ChannelResult` and fields `channel`, `impressions`, `clicks`, `leads`, `members`.
- `channel` is a `ChoiceField` (Instagram, Facebook, LinkedIn, Email, Website).
- `clean()` rejects:
  - negative numbers
  - `clicks > impressions`
  - `members > leads`

  Each rejection gets a clear field error.
- Shown on the report page. On a valid POST:
  ```python
  ChannelResult.objects.update_or_create(campaign=campaign, channel=..., defaults={..., "source": "Typed"})
  ```
  Then `messages.success(...)` and redirect to `campaign.get_absolute_url()` (POST/redirect/GET).
- An invalid POST re-renders with the errors and status 200.

### C6: Admin

Use `@admin.register` with `list_display`, `list_filter` and `search_fields` for **every** model in `api/models.py`:

- Business, Product, KnowledgeSource, Passage, Goal, Strategy, Campaign, Phase, ContentItem, SocialAccount, ScheduledPost, ChannelResult, WeeklyMember, Recommendation, KnowledgeChunk, AIJob

Security rules:

- **Never display secrets.** Exclude `Business.cloudflare_api_token` and `SocialAccount.access_token` from the forms and lists (`exclude = (...)`).
- Exclude `KnowledgeChunk.embedding`; it's huge.
- `AIJob`: show `kind`, `status`, `stage`, `latency_ms`, `created_at`. Shivani and Aagam use these numbers.

### C7: React UX

- Add `industry` to the AI context (the `service.py` line above). Run the tests; `test_rag.py` may compare snapshots, so update any test that breaks.
- The Cloudflare image-key error shows twice on the Content page. The image panel is in `src/pages/ContentApproval.tsx` (around the "Connect your Cloudflare account" block); the key state is `imageKeySet` in `src/store/AppStore.tsx`. Reproduce it, then show it once.
- `src/pages/Analytics.tsx` already labels sample numbers (`isSample`, from results whose `source === 'Sample'`). Make `src/pages/Dashboard.tsx` do the same for any number that isn't from the owner's own data.
- Walk the whole flow as a brand-new user at desktop and 390 px width. Every page needs a loading state, an empty state and an error state, with no dead buttons.
- Run `npx tsc -b` and `npm run build`.

### C8: Tests in `backend/web/tests.py`

- The landing page returns 200 without login.
- `/reports/` redirects to login when logged out.
- The owner sees their report (200) and another user gets 404.
- An invalid form (negative number, or members > leads) shows errors and saves nothing.
- A valid form saves and redirects.
- `get_absolute_url` matches the URL.

Run:

```bash
backend/.venv/bin/python backend/manage.py test api web
```

## Stop and ask your human

- before merging anything other than your own PRs
- if you need to change model fields (needs a migration; ask Prathamesh first)
