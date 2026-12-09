"""Offline deployment regressions: python -m unittest discover -s scripts -p test_deployment.py."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.core.cache import cache
from django.test import Client, SimpleTestCase, override_settings
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from api.throttles import LoginThrottle, AIThrottle


class SettingsTests(unittest.TestCase):
    def settings(self, **overrides):
        env = {key: value for key, value in os.environ.items()
               if key not in {"DJANGO_DEBUG", "DJANGO_SECRET_KEY", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "RENDER_EXTERNAL_HOSTNAME"}}
        env.update(overrides)
        code = "import runpy,json; s=runpy.run_path('backend/config/settings.py'); print(json.dumps({k:s.get(k) for k in ['DEBUG','SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE','SECURE_SSL_REDIRECT','SECURE_HSTS_SECONDS','ALLOWED_HOSTS','CSRF_TRUSTED_ORIGINS','CORS_ALLOWED_ORIGINS']}))"
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)

    def test_production_fails_without_a_valid_secret(self):
        for value in ["", "x", "dev-only-marketminds-not-for-production", "x" * 64]:
            result = self.settings(DJANGO_DEBUG="0", DJANGO_SECRET_KEY=value)
            self.assertNotEqual(result.returncode, 0)

    def test_production_security_and_render_hostname(self):
        result = self.settings(DJANGO_DEBUG="0", DJANGO_SECRET_KEY=secrets.token_urlsafe(48),
                               RENDER_EXTERNAL_HOSTNAME="unit-test.onrender.com",
                               ALLOWED_HOSTS=" localhost, example.test ",
                               CSRF_TRUSTED_ORIGINS=" https://unit-test.onrender.com ")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["DEBUG"])
        for key in ["SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE", "SECURE_SSL_REDIRECT"]:
            self.assertTrue(data[key])
        self.assertEqual(data["SECURE_HSTS_SECONDS"], 3600)
        self.assertIn("unit-test.onrender.com", data["ALLOWED_HOSTS"])
        self.assertEqual(data["CORS_ALLOWED_ORIGINS"], [])

    def test_local_defaults_remain_usable(self):
        result = self.settings()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["DEBUG"])


@override_settings(ALLOWED_HOSTS=["testserver"], SECURE_SSL_REDIRECT=False)
class RouteTests(SimpleTestCase):
    def test_spa_deep_link_and_missing_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dist").mkdir()
            (root / "dist/index.html").write_text('<div id="root">test build</div>')
            with override_settings(BASE_DIR=root / "backend"):
                for path in ["/login", "/schedule", "/campaigns/123"]:
                    result = Client().get(path)
                    self.assertEqual(result.status_code, 200)
                    self.assertIn(b"test build", result.content)
                (root / "dist/index.html").unlink()
                self.assertEqual(Client().get("/schedule").status_code, 404)

    def test_reserved_paths_never_return_spa(self):
        for path in ["/api/not-found", "/assets/not-found.js", "/static/not-found.css", "/private_uploads/private.txt", "/accounts/not-found"]:
            self.assertEqual(Client().get(path).status_code, 404)
        self.assertTrue(Client().get("/api/health").json()["ok"])

    def test_login_throttle_blocks_eleventh_request(self):
        cache.clear()
        request = Request(APIRequestFactory().post("/api/auth/login"))
        with patch.object(LoginThrottle, "get_rate", return_value="10/min"):
            self.assertTrue(all(LoginThrottle().allow_request(request, None) for _ in range(10)))
            self.assertFalse(LoginThrottle().allow_request(request, None))
        cache.clear()

    def test_polling_does_not_consume_generation_quota(self):
        request = Request(APIRequestFactory().get("/api/ai/generations"))
        with patch("rest_framework.throttling.UserRateThrottle.allow_request", return_value=False) as limited:
            self.assertTrue(AIThrottle().allow_request(request, None))
            limited.assert_not_called()
