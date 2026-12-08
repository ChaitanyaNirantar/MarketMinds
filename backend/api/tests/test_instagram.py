"""One-click Instagram connect. Meta's network calls are mocked; state signing, saving and redirects are real."""
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api import instagram
from api.models import Business, SocialAccount

IG = dict(INSTAGRAM_APP_ID="123", INSTAGRAM_APP_SECRET="s3cret", INSTAGRAM_CONFIG_ID="", PUBLIC_APP_URL="https://demo.example")
TOKEN = "IGlong-lived-token"


def fake_call(url, form=None):
    if url == instagram.TOKEN_URL:
        assert form["code"] == "abc" and form["redirect_uri"] == "https://demo.example/api/instagram/callback"
        return {"data": [{"access_token": "short", "user_id": 42}]}
    if "/access_token?" in url:
        return {"access_token": TOKEN, "expires_in": 5183944}
    return {"user_id": "42", "username": "ironpeak"}


@override_settings(**IG)
class InstagramConnectTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="owner", password="testing-password")
        self.business = Business.objects.create(user=user, name="Iron Peak")
        self.client = APIClient()
        self.client.force_authenticate(user)

    def start(self):
        url = self.client.post("/api/instagram/connect", {}, format="json").json()["url"]
        return parse_qs(urlparse(url).query)

    def test_connect_returns_instagram_login_url(self):
        q = self.start()
        self.assertEqual(q["client_id"], ["123"])
        self.assertEqual(q["redirect_uri"], ["https://demo.example/api/instagram/callback"])
        self.assertIn("instagram_business_content_publish", q["scope"][0])
        self.assertEqual(instagram.business_id_from_state(q["state"][0]), self.business.id)

    @override_settings(INSTAGRAM_APP_ID="")
    def test_unconfigured_app_explains_setup(self):
        r = self.client.post("/api/instagram/connect", {}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("INSTAGRAM_APP_ID", r.json()["detail"])

    def test_callback_saves_account_and_never_leaks_token(self):
        state = self.start()["state"][0]
        with patch("api.instagram._call", side_effect=fake_call):
            r = APIClient().get("/api/instagram/callback", {"code": "abc#_", "state": state})
        self.assertEqual(r["Location"], "https://demo.example/schedule?instagram=connected")
        acct = SocialAccount.objects.get(business=self.business, platform="Instagram")
        self.assertEqual((acct.connected, acct.username, acct.external_id, acct.access_token), (True, "ironpeak", "42", TOKEN))
        self.assertIsNotNone(acct.token_expires_at)
        ws = self.client.get("/api/workspace")
        self.assertEqual(ws.json()["accountNames"], {"Instagram": "ironpeak"})
        self.assertNotIn(TOKEN, ws.content.decode())

    def test_tampered_state_or_cancel_connects_nothing(self):
        for params in ({"code": "abc", "state": "forged"}, {"error": "access_denied", "state": "x"}):
            r = APIClient().get("/api/instagram/callback", params)
            self.assertIn("instagram_error=", r["Location"])
        self.assertFalse(SocialAccount.objects.filter(platform="Instagram").exists())

    def test_instagram_cannot_be_faked_through_simulated_connect(self):
        r = self.client.post("/api/accounts/Instagram/connect", {}, format="json")
        self.assertEqual(r.status_code, 400)


def fake_unified_call(url, form=None):
    if "/oauth/access_token?" in url:
        q = parse_qs(urlparse(url).query)
        assert q["code"] == ["abc"] and q["redirect_uri"] == ["https://demo.example/api/instagram/callback"]
        return {"access_token": TOKEN}
    if "/me/assigned_instagram_accounts?" in url:
        return {"data": []}
    if "/me/accounts?" in url:
        return {"data": [{"id": "p1"}, {"id": "p2", "instagram_business_account": {"id": "1784", "username": "ironpeak"}}]}
    raise AssertionError(url)


@override_settings(**{**IG, "INSTAGRAM_CONFIG_ID": "999"})
class UnifiedLoginTests(InstagramConnectTests):
    def test_connect_returns_instagram_login_url(self):
        url = self.client.post("/api/instagram/connect", {}, format="json").json()["url"]
        self.assertTrue(url.startswith(instagram.FB_DIALOG))
        q = parse_qs(urlparse(url).query)
        self.assertEqual((q["client_id"], q["config_id"]), (["123"], ["999"]))
        self.assertNotIn("scope", q)
        self.assertEqual(instagram.business_id_from_state(q["state"][0]), self.business.id)

    def test_callback_saves_account_and_never_leaks_token(self):
        state = self.start()["state"][0]
        with patch("api.instagram._call", side_effect=fake_unified_call):
            r = APIClient().get("/api/instagram/callback", {"code": "abc#_", "state": state})
        self.assertEqual(r["Location"], "https://demo.example/schedule?instagram=connected")
        acct = SocialAccount.objects.get(business=self.business, platform="Instagram")
        self.assertEqual((acct.username, acct.external_id, acct.access_token, acct.token_expires_at), ("ironpeak", "1784", TOKEN, None))
        self.assertNotIn(TOKEN, self.client.get("/api/workspace").content.decode())

    def test_no_shared_account_explains_what_to_do(self):
        state = self.start()["state"][0]
        with patch("api.instagram._call", side_effect=lambda url, form=None: {"access_token": TOKEN} if "access_token?" in url else {"data": []}):
            r = APIClient().get("/api/instagram/callback", {"code": "abc", "state": state})
        self.assertIn("No+Instagram+professional+account", r["Location"])
        self.assertFalse(SocialAccount.objects.filter(platform="Instagram").exists())
