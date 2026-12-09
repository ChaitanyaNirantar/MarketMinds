"""Account settings: logout revokes the token, changes need the current password, deletion is scoped."""
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from api.models import Business, KnowledgeSource

PASSWORD = "harbor-lights-42"
MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class AccountTests(TestCase):
    def setUp(self):
        # Each test represents an independent visitor, not one shared hour of requests.
        from django.core.cache import cache
        cache.clear()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def make(self, email):
        r = APIClient().post("/api/auth/signup", {"email": email, "password": PASSWORD, "name": "Shop"}, format="json")
        self.assertEqual(r.status_code, 201)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")
        return client

    def test_signup_uses_django_password_rules(self):
        for weak in ("password123", "12345678", "short"):
            r = APIClient().post("/api/auth/signup", {"email": "a@b.co", "password": weak, "name": "Shop"}, format="json")
            self.assertEqual(r.status_code, 400, weak)

    def test_logout_revokes_the_token_on_the_server(self):
        client = self.make("owner@shop.test")
        self.assertEqual(client.post("/api/auth/logout", {}, format="json").status_code, 204)
        self.assertEqual(client.get("/api/workspace").status_code, 401)

    def test_password_change_needs_current_password_and_signs_out_other_devices(self):
        client = self.make("owner@shop.test")
        old_token = Token.objects.get(user__username="owner@shop.test").key
        r = client.post("/api/account/password", {"current_password": "wrong", "new_password": "new-river-77"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = client.post("/api/account/password", {"current_password": PASSWORD, "new_password": "password"}, format="json")
        self.assertEqual(r.status_code, 400)  # too common
        r = client.post("/api/account/password", {"current_password": PASSWORD, "new_password": "new-river-77"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.json()["token"], old_token)
        self.assertEqual(client.get("/api/workspace").status_code, 401)  # the old token no longer works
        login = APIClient().post("/api/auth/login", {"email": "owner@shop.test", "password": "new-river-77"}, format="json")
        self.assertEqual(login.status_code, 200)

    def test_email_change_validates_and_rejects_taken_addresses(self):
        client = self.make("owner@shop.test")
        self.make("other@shop.test")
        for email, password in (("not-an-email", PASSWORD), ("other@shop.test", PASSWORD), ("new@shop.test", "wrong")):
            r = client.post("/api/account/email", {"email": email, "current_password": password}, format="json")
            self.assertEqual(r.status_code, 400, email)
        r = client.post("/api/account/email", {"email": "New@Shop.test", "current_password": PASSWORD}, format="json")
        self.assertEqual(r.json(), {"email": "new@shop.test"})
        self.assertEqual(client.get("/api/workspace").json()["user"]["email"], "new@shop.test")

    def test_delete_removes_only_this_account_and_its_files(self):
        client = self.make("owner@shop.test")
        self.make("other@shop.test")
        business = Business.objects.get(user__username="owner@shop.test")
        source = KnowledgeSource(business=business, public_id="s1", name="brief.txt", kind="TXT", sha256="x", category="brief")
        source.file.save("brief.txt", ContentFile(b"private"), save=True)
        path = source.file.path
        self.assertEqual(client.post("/api/account/delete", {"current_password": "wrong"}, format="json").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(client.post("/api/account/delete", {"current_password": PASSWORD}, format="json").status_code, 204)
        users = get_user_model().objects.values_list("username", flat=True)
        self.assertEqual(list(users), ["other@shop.test"])
        self.assertFalse(Business.objects.filter(pk=business.pk).exists())
        self.assertFalse(os.path.exists(path))
