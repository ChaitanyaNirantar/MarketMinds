"""AI post drafting (AIJob kind="content"). Model calls are mocked; API, database,
retrieval, validation and acceptance are real."""
import json
import tempfile
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import AIJob, Business, ContentItem, Goal
from api.rag import service
from api.rag.schemas import validate_posts

BRIEF = ('Harbor Yoga offers beginner yoga classes for adults in the local neighborhood. '
         'Our audience is first-time students who prefer calm instruction. '
         'Brand voice: warm and clear. Do not advertise discounts or guaranteed health outcomes. '
         'Class capacity is twelve participants. Introductory classes require advance booking.')
QUOTE = "Harbor Yoga offers beginner yoga classes for adults in the local neighborhood."
CAPTION = ("New to yoga? Harbor Yoga offers beginner classes for adults right here in the neighborhood, "
           "with calm and clear instruction from your first pose. Introductory classes need advance booking.")


def embeddings(texts):
    return [[1.0, 0.0, 0.0] for _ in texts]


def strategy_answer(evidence):
    return json.dumps({"status": "ready", "conflicts": [], "missing_information": [], "ideas": [{
        "title": "Introduce beginner classes", "rationale": "Explain the documented service to new students.",
        "audience": "First-time adult students", "supporting_facts": [{"claim": "Beginner classes are offered.",
        "citation_id": evidence[0]["citation_id"], "quote": QUOTE}],
        "proposed_actions": ["Post an introduction to beginner classes."], "assumptions": ["An instructor can be photographed."],
        "success_metrics": ["Introductory bookings"], "risks": ["Confirm remaining class capacity."]}]})


def post(evidence, **overrides):
    item = {"platform": "Instagram", "topic": "Beginner classes", "caption": CAPTION,
            "hooks": ["New to yoga?", "Stiff after a long week at a desk?", "Your first class can be gentle."],
            "call_to_action": "Book an introductory class", "hashtags": ["#HarborYoga", "#BeginnerYoga"],
            "image_idea": "An instructor guiding a beginner through a simple pose in natural light.",
            "supporting_facts": [{"claim": "Beginner classes are offered.", "citation_id": evidence[0]["citation_id"], "quote": QUOTE}]}
    item.update(overrides)
    return item


def posts_answer(evidence, **overrides):
    return json.dumps({"status": "ready", "conflicts": [], "missing_information": [], "posts": [post(evidence, **overrides)]})


class PostDraftTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        media = override_settings(MEDIA_ROOT=self.temp.name)
        media.enable()
        self.addCleanup(media.disable)
        self.user = get_user_model().objects.create_user(username="owner", password="testing-password")
        self.other = get_user_model().objects.create_user(username="other", password="testing-password")
        self.business = Business.objects.create(user=self.user, name="Harbor Yoga", audience_who="First-time students",
                                                brand_voices=["Warm"])
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self.goal = Goal.objects.create(business=self.business, public_id="goal-a", text="Attract introductory bookings",
                                        outcome="Class bookings", target=20, budget=200, deadline=date(2026, 12, 20),
                                        channels=["Instagram"], is_current=True)

    # ----------------------------------------------------------------- helpers
    def run_worker(self, model):
        def chat(messages, schema, **kwargs):
            return model(json.loads(messages[1]["content"])["DOCUMENT_EVIDENCE"])
        with patch("api.rag.client.embed", side_effect=embeddings), patch("api.rag.client.chat", side_effect=chat):
            self.assertTrue(service.process_next())

    def campaign(self):
        """Index the brief, generate and accept a strategy; returns the campaign public id."""
        response = self.api.post("/api/sources", {"file": SimpleUploadedFile("brief.txt", BRIEF.encode()), "category": "brief"},
                                 format="multipart")
        self.assertEqual(response.status_code, 202, response.data)
        with patch("api.rag.client.embed", side_effect=embeddings):
            service.process_next()
        response = self.api.post("/api/ai/generations", {"kind": "strategy", "goal_id": self.goal.public_id}, format="json")
        job_id = response.data["id"]
        self.run_worker(strategy_answer)
        response = self.api.post(f"/api/ai/generations/{job_id}/accept", {"idea_index": 0}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["campaign_id"]

    def drafted(self, model=None):
        campaign_id = self.campaign()
        response = self.api.post("/api/ai/generations", {"kind": "content", "campaign_id": campaign_id}, format="json")
        self.assertEqual(response.status_code, 202, response.data)
        self.run_worker(model or posts_answer)
        return campaign_id, AIJob.objects.get(pk=response.data["id"])

    # ----------------------------------------------------------------- tests
    def test_end_to_end_drafts_are_cited_and_added_only_on_explicit_accept(self):
        campaign_id, job = self.drafted()
        self.assertEqual(job.status, "succeeded", job.error)
        self.assertEqual(job.prompt_version, "rag-content-v1")
        self.assertEqual(ContentItem.objects.count(), 0, "drafting must not touch the content queue")
        listed = self.api.get(f"/api/ai/generations?campaign_id={campaign_id}&kind=content").data
        self.assertEqual([j["id"] for j in listed], [str(job.pk)])
        response = self.api.post(f"/api/ai/generations/{job.pk}/accept-posts", {"posts": [{"index": 0}]}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["added"], 1)
        item = ContentItem.objects.get()
        self.assertEqual((item.platform, item.status, item.hashtags), ("Instagram", "Awaiting", ["#HarborYoga", "#BeginnerYoga"]))
        self.assertEqual(item.grounding, ["brief.txt"])
        self.assertEqual(item.evidence[0]["quote"], QUOTE)
        draft = next(c for c in response.data["workspace"]["content"] if c["id"] == item.public_id)
        self.assertTrue(draft["aiDraft"])
        again = self.api.post(f"/api/ai/generations/{job.pk}/accept-posts", {"posts": [{"index": 0}]}, format="json")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(ContentItem.objects.count(), 1)

    def test_content_requires_an_accepted_strategy(self):
        from api.models import Campaign
        c = Campaign.objects.create(business=self.business, goal=self.goal, public_id="no-strategy", name="Draft only")
        response = self.api.post("/api/ai/generations", {"kind": "content", "campaign_id": c.public_id}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Accept", response.data["detail"])

    def test_invented_price_is_rejected_after_one_retry_and_nothing_is_saved(self):
        calls = []

        def model(evidence):
            calls.append(1)
            return posts_answer(evidence, caption=CAPTION + " Your first class is only $15.")
        _, job = self.drafted(model)
        self.assertEqual(len(calls), 2)
        self.assertEqual(job.status, "failed")
        self.assertEqual(ContentItem.objects.count(), 0)

    def test_risky_claims_wrong_channel_and_invented_links_are_rejected(self):
        evidence = [{"citation_id": "S1", "text": BRIEF, "source": "brief.txt"}]
        context = {"goal": {"channels": ["Instagram"]}, "business": {}, "products": []}
        bad = {
            "guarantee": {"caption": CAPTION + " Guaranteed results in your first week."},
            "weight": {"caption": CAPTION + " Lose weight while you relax."},
            "superlative": {"caption": CAPTION + " The best in town for beginners."},
            "channel": {"platform": "LinkedIn"},
            "link": {"call_to_action": "Book at harboryoga.com/intro"},
            "too many tags": {"hashtags": [f"#tag{i}" for i in range(9)]},
            "invented price in a hook": {"hooks": ["First class only $5", "b two", "c three"]},
            "only two hooks": {"hooks": ["New to yoga?", "Stiff after work?"]},
            "bad quote": {"supporting_facts": [{"claim": "Classes exist.", "citation_id": "S1", "quote": "Harbor Yoga offers advanced classes."}]},
        }
        for name, override in bad.items():
            with self.subTest(name):
                with self.assertRaises(ValueError):
                    validate_posts(posts_answer(evidence, **override), evidence, context)
        validate_posts(posts_answer(evidence), evidence, context)  # the clean draft passes

    def test_numbers_match_by_value_not_spelling(self):
        # "$7" in a claim or caption is the same price as "$7.00" in the document; "$8" is not.
        deal = "Happy Hour Focus Deal: any latte with any pastry for $7.00. Groups of 1,000 welcome."
        evidence = [{"citation_id": "S1", "text": BRIEF + " " + deal, "source": "brief.txt"}]
        context = {"goal": {"channels": ["Instagram"]}, "business": {}, "products": []}
        fact = {"claim": "A latte and pastry cost $7.", "citation_id": "S1", "quote": deal}
        validate_posts(posts_answer(evidence, supporting_facts=[fact], caption=CAPTION + " Latte and pastry for $7, groups of 1000."), evidence, context)
        with self.assertRaises(ValueError):
            validate_posts(posts_answer(evidence, supporting_facts=[dict(fact, claim="A latte and pastry cost $8.")]), evidence, context)

    def test_owner_edits_are_revalidated(self):
        _, job = self.drafted()
        url = f"/api/ai/generations/{job.pk}/accept-posts"
        bad = self.api.post(url, {"posts": [{"index": 0, "caption": CAPTION + " Only $9 this week!"}]}, format="json")
        self.assertEqual(bad.status_code, 409)
        self.assertEqual(ContentItem.objects.count(), 0)
        not_allowed = self.api.post(url, {"posts": [{"index": 0, "platform": "LinkedIn"}]}, format="json")
        self.assertEqual(not_allowed.status_code, 400)
        edited = CAPTION.replace("New to yoga?", "Curious about yoga?")
        ok = self.api.post(url, {"posts": [{"index": 0, "caption": edited}]}, format="json")
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertTrue(ContentItem.objects.get().caption.startswith("Curious about yoga?"))

    def test_conflicts_force_questions_instead_of_posts(self):
        def model(evidence):
            return json.dumps({"status": "ready", "conflicts": ["Two different introductory prices are listed."],
                               "missing_information": [], "posts": [post(evidence)]})
        _, job = self.drafted(model)
        self.assertEqual(job.status, "succeeded", job.error)
        self.assertEqual(job.output["status"], "needs_information")
        self.assertEqual(job.output["posts"], [])
        response = self.api.post(f"/api/ai/generations/{job.pk}/accept-posts", {"posts": [{"index": 0}]}, format="json")
        self.assertEqual(response.status_code, 409)

    def test_changed_context_blocks_accept(self):
        _, job = self.drafted()
        Business.objects.filter(pk=self.business.pk).update(description="Now also offers prenatal classes.")
        response = self.api.post(f"/api/ai/generations/{job.pk}/accept-posts", {"posts": [{"index": 0}]}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertIn("changed", response.data["detail"])

    def test_other_users_cannot_read_or_accept_drafts(self):
        _, job = self.drafted()
        self.api.force_authenticate(self.other)
        self.assertEqual(self.api.get(f"/api/ai/generations/{job.pk}").status_code, 404)
        response = self.api.post(f"/api/ai/generations/{job.pk}/accept-posts", {"posts": [{"index": 0}]}, format="json")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(ContentItem.objects.count(), 0)
