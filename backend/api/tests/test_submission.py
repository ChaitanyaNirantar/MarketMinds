"""Regression checks for submission setup, demo isolation and login abuse protection."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient


class SubmissionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()

    @override_settings(DEBUG=False, DEMO_RESET_ENABLED=True, SECURE_SSL_REDIRECT=False)
    @patch("api.views.seed_demo")
    def test_public_demo_reset_is_unavailable_in_production(self, seed):
        self.assertEqual(self.client.post("/api/seed").status_code, 404)
        seed.assert_not_called()

    @override_settings(DEBUG=True, DEMO_RESET_ENABLED=False)
    @patch("api.views.seed_demo")
    def test_demo_reset_requires_explicit_local_opt_in(self, seed):
        self.assertEqual(self.client.post("/api/seed").status_code, 404)
        seed.assert_not_called()

    def test_login_rate_limit_returns_429(self):
        for _ in range(10):
            self.assertEqual(self.client.post("/api/auth/login", {}).status_code, 400)
        self.assertEqual(self.client.post("/api/auth/login", {}).status_code, 429)

    def test_signup_rate_limit_returns_429(self):
        for _ in range(5):
            self.assertEqual(self.client.post("/api/auth/signup", {}).status_code, 400)
        self.assertEqual(self.client.post("/api/auth/signup", {}).status_code, 429)


class FrontendRoutingTests(SimpleTestCase):
    def test_build_deep_link_and_unknown_api_route(self):
        with TemporaryDirectory() as root:
            backend = Path(root) / "backend"
            backend.mkdir()
            dist = Path(root) / "dist"
            dist.mkdir()
            (dist / "index.html").write_text("<html>MarketMinds app</html>", encoding="utf-8")
            with override_settings(BASE_DIR=backend):
                response = self.client.get("/campaigns/example/drafts")
                self.assertContains(response, "MarketMinds app")
                self.assertEqual(response["Cache-Control"], "no-cache")
                self.assertEqual(self.client.get("/api/missing").status_code, 404)
                self.assertEqual(self.client.get("/reports/missing").status_code, 404)

    def test_missing_build_explains_how_to_start(self):
        with TemporaryDirectory() as root, override_settings(BASE_DIR=Path(root) / "backend"):
            self.assertContains(self.client.get("/login"), "npm run build", status_code=404)
