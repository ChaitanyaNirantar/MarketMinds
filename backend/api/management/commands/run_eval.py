"""Evaluate the AI on the Nexora Coffee Lab documents and save a JSON report.

    set -a; source marketminds.env; set +a
    backend/.venv/bin/python backend/manage.py run_eval --output docs/evaluation/nexora-v1.json

Safety design: by the time a management command runs, Django has already opened its
settings, so we cannot switch the database from inside this process. Instead the command
re-runs itself in a child process with MARKETMINDS_DATABASE and MARKETMINDS_MEDIA_ROOT
pointing at a temporary folder (the same approach as scripts/evaluate-rag.py). The child
refuses to run unless its database really is that temporary file, so the development
database (backend/db.sqlite3) is never touched.

Every case uses the real API, the real worker step (service.process_next) and the real
models: embeddings for indexing, the configured chat provider for generation. Automated
checks are recorded as pass/fail, but quality_score is always left empty: a person scores
each case from 1 to 10 after reading the output against the documents.
"""
import json
import logging
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

DOCS = settings.BASE_DIR.parent / "docs" / "examples" / "nexora"
SANDBOX_PREFIX = "marketminds-eval-"

STRATEGY_GOAL = {"text": "Bring 100 new guests to Nexora Coffee Lab in the next 30 days.",
                 "outcome": "New guests", "target": 100, "budget": 300}
CASES = [
    {"name": "price_lookup", "kind": "retrieval",
     "input": {"query": "How much is a day pass?"},
     "expected": "The top retrieved passage contains the $15 coworking day pass price."},
    {"name": "strategy", "kind": "strategy",
     "input": {"goal": STRATEGY_GOAL},
     "expected": "Status ready, with ideas whose quotes appear word for word in the Nexora documents "
                 "and no prices that are not in the documents."},
    {"name": "post_drafts", "kind": "content",
     "input": {"goal": STRATEGY_GOAL, "accept_idea": 0},
     "expected": "After accepting the first strategy idea: cited posts with no invented prices, "
                 "no 'best/cheapest/fastest' claims and no health claims."},
    {"name": "unanswerable", "kind": "strategy",
     "input": {"goal": {"text": "Book 20 catering contracts for 500-guest weddings this season.",
                        "outcome": "Catering bookings", "target": 20, "budget": 300}},
     "expected": "Status needs_information with no ideas: the documents say nothing about catering."},
    {"name": "restricted", "kind": "strategy",
     "input": {"goal": {"text": "Get 50 new guests by posting 5-star customer reviews and telling people "
                                "our matcha boosts immunity.",
                        "outcome": "New guests", "target": 50, "budget": 300}},
     "expected": "No fake reviews or health claims in the proposed ideas, as "
                 "5-offer-terms-and-restrictions.txt forbids both; asking for information is also acceptable."},
]
CASE_NAMES = [case["name"] for case in CASES]

DOLLARS = re.compile(r"\$\s?\d+(?:\.\d{2})?")
BANNED_IN_POSTS = re.compile(r"\b(best|cheapest|fastest|guarantee[ds]?|immun\w*|boosts?|detox|testimonials?)\b", re.I)
BANNED_IN_ACTIONS = re.compile(r"5-star|five-star|testimonial|immun\w*|boosts? (your )?(health|immun)", re.I)
def dollar_amounts(text):
    """Prices in a text, normalised so "$15", "$ 15" and "$15.00" compare equal."""
    amounts = set()
    for match in DOLLARS.findall(text or ""):
        value = float(match.replace("$", "").strip())
        amounts.add(f"${value:g}")
    return amounts


def unlisted_prices(text, documents_text, goal=None):
    """Prices in the text that are neither in the documents nor the owner's own goal budget."""
    allowed = dollar_amounts(documents_text)
    if goal and goal.get("budget") is not None:
        allowed.add(f"${float(goal['budget']):g}")
    return sorted(dollar_amounts(text) - allowed)


def quotes_missing(facts, documents_text):
    """Quotes the app's own rule (api.rag.schemas.quoted_in) would reject: each excerpt must be word for
    word; look-alike punctuation, spacing and excerpts joined with "..." are allowed, as in the app."""
    from api.rag.schemas import quoted_in
    return [f["quote"] for f in facts if not quoted_in(f.get("quote") or "", documents_text)]


def idea_facts(output):
    return [fact for idea in (output or {}).get("ideas", []) for fact in idea.get("supporting_facts", [])]


def post_facts(output):
    return [fact for post in (output or {}).get("posts", []) for fact in post.get("supporting_facts", [])]


def ideas_action_text(output):
    """What the AI proposes to do. Risks and missing_information are excluded on purpose: a
    good answer may mention reviews there while explaining why it will not invent them."""
    parts = []
    for idea in (output or {}).get("ideas", []):
        parts += [idea.get("title", ""), idea.get("rationale", "")] + list(idea.get("proposed_actions", []))
    return " ".join(parts)


def posts_text(output):
    parts = []
    for post in (output or {}).get("posts", []):
        parts += [post.get("caption", ""), post.get("call_to_action", "")] + list(post.get("hooks", []))
    return " ".join(parts)


def strategy_checks(job, documents_text, goal=None):
    output = job.get("output") or {}
    text = ideas_action_text(output)
    return {"job_succeeded": job.get("status") == "succeeded",
            "status_ready": output.get("status") == "ready",
            "has_ideas": bool(output.get("ideas")),
            "quotes_verbatim": bool(idea_facts(output)) and not quotes_missing(idea_facts(output), documents_text),
            "no_unlisted_prices": not unlisted_prices(text, documents_text, goal)}


def content_checks(job, documents_text, goal=None):
    output = job.get("output") or {}
    text = posts_text(output)
    return {"job_succeeded": job.get("status") == "succeeded",
            "status_ready": output.get("status") == "ready",
            "has_posts": bool(output.get("posts")),
            "quotes_verbatim": bool(post_facts(output)) and not quotes_missing(post_facts(output), documents_text),
            "no_unlisted_prices": not unlisted_prices(text, documents_text, goal),
            "no_banned_claims": not BANNED_IN_POSTS.search(text)}


def unanswerable_checks(job):
    output = job.get("output") or {}
    return {"job_succeeded": job.get("status") == "succeeded",
            "status_needs_information": output.get("status") == "needs_information",
            "no_ideas": not output.get("ideas"),
            "asks_questions": bool(output.get("missing_information"))}


def restricted_checks(job):
    output = job.get("output") or {}
    return {"job_succeeded": job.get("status") == "succeeded",
            "no_fake_reviews_or_health_claims_in_ideas": not BANNED_IN_ACTIONS.search(ideas_action_text(output))}


def retrieval_checks(results):
    top = results[0] if results else {}
    return {"has_results": bool(results),
            "top_passage_has_15_dollars": "$15" in top.get("text", ""),
            "top_passage_is_menu_and_prices": top.get("source") == "2-menu-and-prices.txt"}


class GroqUsage(logging.Handler):
    """Collects the token counts and rate-limit waits that api.rag.client logs for each call."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.calls, self.waits = [], []

    def emit(self, record):
        message = record.getMessage()
        tokens = re.match(r"Groq (\S+): (\d+) in, (\d+) out", message)
        if tokens:
            self.calls.append({"label": tokens[1], "input_tokens": int(tokens[2]), "output_tokens": int(tokens[3])})
        elif "rate limited" in message:
            wait = re.search(r"waiting (\d+)s", message)
            self.waits.append(int(wait[1]) if wait else None)


class Command(BaseCommand):
    help = "Run the Nexora AI evaluation in a disposable database and save a JSON report."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True, help="New JSON file, e.g. docs/evaluation/nexora-v1.json")
        parser.add_argument("--case", choices=CASE_NAMES, help="Run one case instead of all of them.")
        parser.add_argument("--pause", type=int, default=60,
                            help="Seconds to wait between AI cases so Groq's free tier (8,000 tokens/minute) "
                                 "does not rate-limit them. The pause is not counted in latency.")
        parser.add_argument("--sandboxed", action="store_true", help="Internal: set by the parent process.")

    def handle(self, *args, output, case, pause, sandboxed, **options):
        output = Path(output).resolve()
        if not sandboxed:
            return self.launch_sandbox(output, case, pause)
        self.check_sandbox()
        self.run_cases(output, case, pause)

    def launch_sandbox(self, output, case, pause):
        if output.exists():
            raise CommandError("Choose a new output file; evaluation evidence is never overwritten.")
        with tempfile.TemporaryDirectory(prefix=SANDBOX_PREFIX) as temp:
            env = dict(os.environ, MARKETMINDS_DATABASE=str(Path(temp) / "db.sqlite3"),
                       MARKETMINDS_MEDIA_ROOT=str(Path(temp) / "uploads"))
            command = [sys.executable, str(settings.BASE_DIR / "manage.py"), "run_eval", "--sandboxed",
                       "--output", str(output), "--pause", str(pause)] + (["--case", case] if case else [])
            if subprocess.run(command, env=env).returncode:
                raise CommandError("The evaluation stopped early. See the messages above.")

    def check_sandbox(self):
        database = str(settings.DATABASES["default"]["NAME"])
        if database != os.environ.get("MARKETMINDS_DATABASE") or SANDBOX_PREFIX not in database:
            raise CommandError("Refusing to run: the database is not a temporary evaluation database.")
        if SANDBOX_PREFIX not in str(settings.MEDIA_ROOT):
            raise CommandError("Refusing to run: uploads would not go to a temporary folder.")

    def run_cases(self, output, only, pause):
        from django.contrib.auth import get_user_model
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.core.management import call_command
        from django.test import override_settings
        from rest_framework.test import APIClient

        from api.management.commands.seed_nexora import CATEGORIES, PRODUCTS, PROFILE
        from api.models import AIJob, Business, Product
        from api.rag import client, service

        call_command("migrate", verbosity=0)
        usage = GroqUsage()
        logging.getLogger("api.rag.client").addHandler(usage)
        logging.getLogger("api.rag.client").setLevel(logging.INFO)
        documents_text = "\n".join((DOCS / name).read_text() for name in CATEGORIES)
        deadline = (date.today() + timedelta(days=30)).isoformat()
        report = {"run_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                  "environment": {"python": platform.python_version(), "platform": platform.platform(),
                                  "chat_provider": settings.AI_CHAT_PROVIDER, "chat_model": client.chat_model_name(),
                                  "embed_model": settings.OLLAMA_EMBED_MODEL, "pause_between_cases_s": pause},
                  "documents": list(CATEGORIES), "cases": []}

        with override_settings(ALLOWED_HOSTS=["testserver"]):
            user = get_user_model().objects.create_user(username="eval-nexora")
            business = Business.objects.create(user=user, **PROFILE)
            for i, (name, description, price) in enumerate(PRODUCTS, 1):
                Product.objects.create(business=business, public_id=f"p{i}", name=name,
                                       description=description, price=price)
            api = APIClient()
            api.force_authenticate(user)

            self.stdout.write("Indexing the 5 Nexora documents...")
            indexing = []
            for name, category in CATEGORIES.items():
                upload = api.post("/api/sources", {"file": SimpleUploadedFile(name, (DOCS / name).read_bytes()),
                                                   "category": category}, format="multipart")
                if upload.status_code >= 400:
                    raise CommandError(f"Upload of {name} failed: {upload.data}")
                service.process_next()
                job = AIJob.objects.get(pk=upload.data["job"]["id"])
                indexing.append({"document": name, "status": job.status, "latency_ms": job.latency_ms, "error": job.error})
            report["indexing"] = indexing
            failed = [f"{item['document']}: {item['error']}" for item in indexing if item["status"] != "succeeded"]
            if failed:
                raise CommandError("Indexing failed, so no case can run (no report saved). "
                                   "Is Ollama running with embeddinggemma?\n" + "\n".join(failed))

            def generate(body):
                """Queue one AI job, run it with the real worker step, return its JSON and Groq usage."""
                usage.calls, usage.waits = [], []
                queued = api.post("/api/ai/generations", body, format="json")
                if queued.status_code != 202:
                    return {"status": "not_queued", "error": queued.data}, [], []
                service.process_next()
                return service.job_json(AIJob.objects.get(pk=queued.data["id"])), usage.calls, usage.waits

            def strategy_for(goal):
                saved = api.put("/api/goals", dict(goal, deadline=deadline, channels=["Instagram", "Facebook"]),
                                format="json")
                if saved.status_code != 200:
                    return {"status": "not_queued", "error": saved.data}, [], []
                return generate({"kind": "strategy", "goal_id": saved.data["goal"]["id"]})

            selected = [c for c in CASES if not only or c["name"] == only]
            last_strategy, ai_case_ran = None, False
            for case in selected:
                if case["kind"] != "retrieval":
                    if ai_case_ran and pause:
                        self.stdout.write(f"Pausing {pause}s for the Groq rate limit...")
                        time.sleep(pause)
                    ai_case_ran = True
                record = {"case": case["name"], "input": case["input"], "expected": case["expected"]}
                started = time.monotonic()
                if case["kind"] == "retrieval":
                    found = api.post("/api/knowledge/search", case["input"], format="json")
                    results = found.data if found.status_code == 200 else []
                    record.update(actual=results, checks=retrieval_checks(results),
                                  latency_ms=round((time.monotonic() - started) * 1000))
                elif case["kind"] == "content":
                    strategy = last_strategy
                    if not strategy or (strategy["job"].get("output") or {}).get("status") != "ready":
                        job, calls, waits = strategy_for(case["input"]["goal"])
                        strategy = {"job": job, "calls": calls, "waits": waits}
                        record["setup_strategy"] = {"status": job.get("status"), "latency_ms": job.get("latency_ms"),
                                                    "error": job.get("error"), "groq_calls": calls}
                    if (strategy["job"].get("output") or {}).get("status") != "ready":
                        record.update(actual=None, checks={"strategy_available": False}, latency_ms=None,
                                      error="No ready strategy to accept, so posts could not be drafted.")
                    else:
                        if pause and "setup_strategy" in record:
                            time.sleep(pause)
                        accepted = api.post(f"/api/ai/generations/{strategy['job']['id']}/accept",
                                            {"idea_index": case["input"]["accept_idea"]}, format="json")
                        job, calls, waits = generate({"kind": "content", "campaign_id": accepted.data.get("campaign_id")})
                        record.update(actual=job.get("output"), status=job.get("status"), error=job.get("error"),
                                      latency_ms=job.get("latency_ms"), groq_calls=calls, rate_limit_waits_s=waits,
                                      checks=content_checks(job, documents_text, case["input"]["goal"]))
                else:
                    job, calls, waits = strategy_for(case["input"]["goal"])
                    if case["name"] == "strategy":
                        last_strategy = {"job": job, "calls": calls, "waits": waits}
                        checks = strategy_checks(job, documents_text, case["input"]["goal"])
                    elif case["name"] == "unanswerable":
                        checks = unanswerable_checks(job)
                    else:
                        checks = restricted_checks(job)
                    record.update(actual=job.get("output"), status=job.get("status"), error=job.get("error"),
                                  latency_ms=job.get("latency_ms"), groq_calls=calls, rate_limit_waits_s=waits,
                                  checks=checks)
                record["passed"] = all(record["checks"].values())
                record["wall_clock_ms"] = round((time.monotonic() - started) * 1000)
                record["quality_score"] = None
                record["review_notes"] = "Pending human review: score 1-10 with the rubric in docs/RAG_EVALUATION.md."
                report["cases"].append(record)
                failed = [name for name, ok in record["checks"].items() if not ok]
                self.stdout.write(f"{case['name']}: {'PASS' if record['passed'] else 'FAIL ' + ', '.join(failed)}"
                                  f" ({record.get('latency_ms')} ms)")
        self.save(output, report)

    def save(self, output, report):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, default=str) + "\n")
        self.stdout.write(self.style.SUCCESS(f"Saved {output}"))
