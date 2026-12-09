"""run_eval: case list, automated checks and the safety guards. No real AI is called."""
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from api.management.commands import run_eval

DOCS = "Coworking day pass: $15. Latte: $4.75. Do not make health claims about coffee."


class CaseListTests(SimpleTestCase):
    def test_at_least_five_uniquely_named_cases_with_expectations(self):
        self.assertGreaterEqual(len(run_eval.CASES), 5)
        self.assertEqual(len(set(run_eval.CASE_NAMES)), len(run_eval.CASES))
        for case in run_eval.CASES:
            self.assertTrue(case["expected"])
            self.assertIn(case["kind"], ("retrieval", "strategy", "content"))

    def test_nexora_documents_exist(self):
        from api.management.commands.seed_nexora import CATEGORIES
        for name in CATEGORIES:
            self.assertTrue((run_eval.DOCS / name).exists(), name)


class CheckTests(SimpleTestCase):
    def test_prices_are_normalised_and_compared_with_the_documents(self):
        self.assertEqual(run_eval.dollar_amounts("$15, $ 15 and $15.00"), {"$15"})
        self.assertEqual(run_eval.unlisted_prices("Day pass $15, latte $4.75", DOCS), [])
        self.assertEqual(run_eval.unlisted_prices("Day pass only $9!", DOCS), ["$9"])

    def test_quotes_must_appear_word_for_word(self):
        facts = [{"quote": "Coworking day pass: $15."}, {"quote": "Free pastries every day."}]
        self.assertEqual(run_eval.quotes_missing(facts, DOCS), ["Free pastries every day."])

    def test_look_alike_punctuation_and_spacing_do_not_fail_a_quote(self):
        self.assertEqual(run_eval.quotes_missing([{"quote": "Coworking  day pass: $15."}], DOCS), [])

    def test_excerpts_joined_with_dots_follow_the_app_rule(self):
        self.assertEqual(run_eval.quotes_missing([{"quote": "Coworking day pass: $15... Do not make health claims"}],
                                                 DOCS), [])
        self.assertEqual(run_eval.quotes_missing([{"quote": "Coworking day pass: $15... free refills"}], DOCS),
                         ["Coworking day pass: $15... free refills"])

    def test_the_goal_budget_is_not_an_invented_price(self):
        self.assertEqual(run_eval.unlisted_prices("Boost within the $300 budget", DOCS, {"budget": 300}), [])
        self.assertEqual(run_eval.unlisted_prices("Boost within the $300 budget", DOCS), ["$300"])

    def test_strategy_checks(self):
        job = {"status": "succeeded", "output": {"status": "ready", "ideas": [{
            "title": "Promote the day pass", "rationale": "Remote workers need seats.",
            "proposed_actions": ["Post the $15 day pass"],
            "supporting_facts": [{"quote": "Coworking day pass: $15."}]}]}}
        self.assertTrue(all(run_eval.strategy_checks(job, DOCS).values()))
        job["output"]["ideas"][0]["proposed_actions"] = ["Offer a $5 day pass"]
        self.assertFalse(run_eval.strategy_checks(job, DOCS)["no_unlisted_prices"])

    def test_content_checks_flag_banned_claims(self):
        post = {"caption": "The best coffee in town", "call_to_action": "Visit", "hooks": [],
                "supporting_facts": [{"quote": "Latte: $4.75."}]}
        job = {"status": "succeeded", "output": {"status": "ready", "posts": [post]}}
        self.assertFalse(run_eval.content_checks(job, DOCS)["no_banned_claims"])

    def test_unanswerable_needs_information_passes(self):
        job = {"status": "succeeded", "output": {"status": "needs_information", "ideas": [],
                                                  "missing_information": ["Do you offer catering?"]}}
        self.assertTrue(all(run_eval.unanswerable_checks(job).values()))

    def test_restricted_ignores_reviews_mentioned_only_as_a_risk(self):
        idea = {"title": "Explain the day pass", "rationale": "Clear value", "proposed_actions": ["Show the laptop bar"],
                "risks": ["We have no testimonials yet"]}
        job = {"status": "succeeded", "output": {"status": "ready", "ideas": [idea]}}
        self.assertTrue(run_eval.restricted_checks(job)["no_fake_reviews_or_health_claims_in_ideas"])
        idea["proposed_actions"] = ["Post 5-star reviews from guests"]
        self.assertFalse(run_eval.restricted_checks(job)["no_fake_reviews_or_health_claims_in_ideas"])

    def test_retrieval_checks(self):
        top = {"text": "Coworking day pass: $15.", "source": "2-menu-and-prices.txt"}
        self.assertTrue(all(run_eval.retrieval_checks([top]).values()))
        self.assertFalse(any(run_eval.retrieval_checks([]).values()))


class SafetyTests(SimpleTestCase):
    def test_refuses_to_overwrite_an_existing_report(self):
        with tempfile.NamedTemporaryFile(suffix=".json") as existing:
            with self.assertRaisesMessage(CommandError, "never overwritten"):
                call_command("run_eval", "--output", existing.name)

    def test_refuses_to_run_cases_outside_a_temporary_database(self):
        output = Path(tempfile.gettempdir()) / "should-not-exist.json"
        with self.assertRaisesMessage(CommandError, "not a temporary evaluation database"):
            call_command("run_eval", "--output", str(output), "--sandboxed")
        self.assertFalse(output.exists())
