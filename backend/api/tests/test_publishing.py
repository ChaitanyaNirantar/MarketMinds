"""Publishing to Instagram and syncing its numbers. Instagram's network calls are mocked; everything else is real."""
import base64
import hashlib
import hmac
import io
import json
import shutil
import tempfile
from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from api import instagram, post_images
from api.models import Business, Campaign, ChannelResult, ContentItem, PostMetric, ScheduledPost, SocialAccount
from api.publishing import publish_due_posts

MEDIA = tempfile.mkdtemp()
TOKEN = "IG-secret-token-value"
SETTINGS = dict(
    MEDIA_ROOT=MEDIA, INSTAGRAM_APP_ID="123", INSTAGRAM_APP_SECRET="s3cret", PUBLIC_APP_URL="https://tunnel.example",
    TOKEN_ENCRYPTION_KEY="GyFc51Jo_BF-7ImIcvrCcSs15zGOmNoBbL7yorU4-RI=",  # tests run with DEBUG off
)


def png_bytes():
    out = io.BytesIO()
    Image.new("RGBA", (40, 50), (10, 20, 30, 128)).save(out, "PNG")
    return out.getvalue()


class FakeInstagram:
    """Records every call and answers like the Graph API."""

    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail

    def __call__(self, url, form=None):
        self.calls.append((url, form))
        if self.fail:
            raise self.fail
        if url.endswith("/media"):
            return {"id": "container-1"}
        if "container-1?" in url:
            return {"status_code": "FINISHED"}
        if url.endswith("/media_publish"):
            return {"id": "media-9"}
        if "media-9?" in url:
            return {"permalink": "https://www.instagram.com/p/abc/"}
        if "/insights?" in url:
            return {"data": [{"name": "views", "values": [{"value": 120}]}, {"name": "reach", "values": [{"value": 80}]},
                             {"name": "likes", "values": [{"value": 9}]}, {"name": "saved", "total_value": {"value": 2}}]}
        if "refresh_access_token" in url:
            return {"access_token": "IG-renewed", "expires_in": 5184000}
        raise AssertionError(f"unexpected call {url}")


@override_settings(**SETTINGS)
class PublishingTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="owner", password="testing-password")
        self.business = Business.objects.create(user=self.user, name="Iron Peak")
        self.campaign = Campaign.objects.create(business=self.business, public_id="c1", name="Fall", is_current=True)
        self.item = ContentItem.objects.create(
            campaign=self.campaign, public_id="p1", topic="Open gym", format="Post", platform="Instagram",
            caption="Come try a free class #fitness", hashtags=["#fitness", "#urbana"])
        self.item.image.save("x.png", ContentFile(png_bytes()))
        self.account = SocialAccount(business=self.business, platform="Instagram", connected=True, external_id="1784",
                                     username="ironpeak", token_expires_at=timezone.now() + timedelta(days=50))
        self.account.access_token = TOKEN
        self.account.save()
        self.post = ScheduledPost.objects.create(
            business=self.business, public_id="s1", title="Open gym", platform="Instagram", content=self.item,
            scheduled_on=timezone.localdate(), time="12:00 AM")
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def publish(self, fake=None):
        fake = fake or FakeInstagram()
        with patch("api.instagram._call", side_effect=fake), patch("api.instagram.time.sleep"):
            r = self.api.post("/api/posts/s1/publish-now", {}, format="json")
        self.post.refresh_from_db()
        return r, fake

    def test_publish_now_runs_both_steps_with_public_jpeg_and_caption(self):
        r, fake = self.publish()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["published"])
        create_url, form = fake.calls[0]
        self.assertEqual(create_url, "https://graph.instagram.com/1784/media")
        self.assertTrue(form["image_url"].startswith("https://tunnel.example/api/media/"))
        self.assertTrue(form["image_url"].endswith("?as=jpg"))
        self.assertEqual(form["caption"], "Come try a free class #fitness\n\n#urbana")  # same as the Copy caption button
        self.assertEqual(fake.calls[2][1]["creation_id"], "container-1")
        self.assertEqual((self.post.status, self.post.external_id, self.post.permalink), ("Published", "media-9", "https://www.instagram.com/p/abc/"))
        row = next(p for p in r.json()["posts"] if p["id"] == "s1")
        self.assertEqual(row["permalink"], "https://www.instagram.com/p/abc/")
        self.assertNotIn(TOKEN, r.content.decode())

    def test_jpeg_link_converts_png_for_instagram(self):
        url = post_images.public_jpeg_url(self.item).removeprefix("https://tunnel.example")
        r = APIClient().get(url)
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertEqual(r.content[:3], b"\xff\xd8\xff")

    def test_without_https_public_url_post_fails_with_reason(self):
        with override_settings(PUBLIC_APP_URL="http://localhost:5173"):
            r, fake = self.publish()
        self.assertEqual(self.post.status, "Failed")
        self.assertIn("PUBLIC_APP_URL", self.post.error)
        self.assertEqual(fake.calls, [])

    def test_post_without_image_fails_before_calling_instagram(self):
        self.item.image = ""
        self.item.save()
        r, fake = self.publish()
        self.assertFalse(r.json()["published"])
        self.assertIn("needs an image", self.post.error)
        self.assertEqual(fake.calls, [])

    def test_expired_token_marks_account_for_reconnect(self):
        r, _ = self.publish(FakeInstagram(fail=instagram.InstagramError("Instagram said: token expired", auth=True)))
        self.assertEqual(self.post.status, "Failed")
        self.account.refresh_from_db()
        self.assertEqual((self.account.connected, self.account.status), (False, "expired"))
        self.assertEqual(r.json()["instagram"]["expired"], True)

    def test_retry_on_live_account_publishes_immediately(self):
        self.post.status, self.post.error = "Failed", "Missed its time slot"
        self.post.save()
        with patch("api.instagram._call", side_effect=FakeInstagram()), patch("api.instagram.time.sleep"):
            r = self.api.post("/api/posts/s1/retry", {}, format="json")
        self.post.refresh_from_db()
        self.assertTrue(r.json()["published"])
        self.assertEqual(self.post.status, "Published")

    def test_due_posts_publish_once_and_late_posts_are_not_posted(self):
        now = timezone.make_aware(datetime.combine(timezone.localdate(), datetime.min.time())) + timedelta(minutes=5)
        late = ScheduledPost.objects.create(business=self.business, public_id="s2", title="Old", platform="Instagram",
                                            content=self.item, scheduled_on=timezone.localdate() - timedelta(days=2))
        future = ScheduledPost.objects.create(business=self.business, public_id="s3", title="Later", platform="Instagram",
                                              content=self.item, scheduled_on=timezone.localdate() + timedelta(days=1))
        fake = FakeInstagram()
        with patch("api.instagram._call", side_effect=fake), patch("api.instagram.time.sleep"):
            counts = publish_due_posts(now)
            again = publish_due_posts(now)
        self.assertEqual(counts, {"published": 1, "failed": 0, "missed": 1, "skipped": 0})
        self.assertEqual(again, {"published": 0, "failed": 0, "missed": 0, "skipped": 0})
        late.refresh_from_db()
        future.refresh_from_db()
        self.assertEqual(late.status, "Failed")
        self.assertIn("not posted late", late.error)
        self.assertEqual(future.status, "Scheduled")
        self.assertEqual(sum(1 for url, _ in fake.calls if url.endswith("/media_publish")), 1)

    def test_due_posts_skip_business_without_live_instagram(self):
        self.account.disconnect()
        self.account.save()
        with patch("api.instagram._call", side_effect=AssertionError("no calls expected")):
            counts = publish_due_posts(timezone.now())
        self.assertEqual(counts["skipped"], 1)
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, "Scheduled")

    @override_settings(PUBLISH_MAX_LATENESS_MINUTES=24 * 60)  # the post is due at midnight today
    def test_publish_command_runs(self):
        with patch("api.instagram._call", side_effect=FakeInstagram()), patch("api.instagram.time.sleep"):
            call_command("publish_due_posts", stdout=io.StringIO())
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, "Published")

    def test_sync_stores_snapshot_and_fills_only_impressions(self):
        self.post.status, self.post.external_id = "Published", "media-9"
        self.post.save()
        ChannelResult.objects.create(campaign=self.campaign, channel="Instagram", impressions=5, clicks=7, leads=3, members=1)
        with patch("api.instagram._call", side_effect=FakeInstagram()):
            r = self.api.post("/api/results/sync", {}, format="json")
        self.assertEqual(r.json()["sync"], "1 post updated")
        metric = PostMetric.objects.get(post=self.post)
        self.assertEqual((metric.views, metric.reach, metric.likes, metric.saves), (120, 80, 9, 2))
        row = ChannelResult.objects.get(campaign=self.campaign, channel="Instagram")
        self.assertEqual((row.impressions, row.clicks, row.leads, row.members, row.source), (120, 7, 3, 1, "Connected"))
        self.assertIsNotNone(r.json()["instagram"]["lastSyncedAt"])

    def test_token_is_encrypted_at_rest_and_refreshed_in_last_week(self):
        raw = SocialAccount.objects.filter(pk=self.account.pk).values_list("access_token_enc", flat=True).get()
        self.assertNotIn(TOKEN, raw)
        self.account.token_expires_at = timezone.now() + timedelta(days=3)
        self.account.save()
        with patch("api.instagram._call", side_effect=FakeInstagram()):
            self.assertTrue(instagram.refresh_if_needed(self.account))
        self.account.refresh_from_db()
        self.assertEqual(self.account.access_token, "IG-renewed")
        self.assertGreater(self.account.token_expires_at, timezone.now() + timedelta(days=50))

    def test_disconnect_forgets_token(self):
        r = self.api.post("/api/instagram/disconnect", {}, format="json")
        self.assertFalse(r.json()["instagram"]["live"])
        self.account.refresh_from_db()
        self.assertEqual((self.account.access_token_enc, self.account.external_id), ("", ""))


@override_settings(**SETTINGS)
class MetaCallbackTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="owner", password="testing-password")
        business = Business.objects.create(user=user, name="Iron Peak")
        self.account = SocialAccount(business=business, platform="Instagram", connected=True, external_id="42")
        self.account.access_token = TOKEN
        self.account.save()

    def signed(self, payload, secret="s3cret"):
        body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        sig = base64.urlsafe_b64encode(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        return f"{sig}.{body}"

    def test_deauthorize_with_valid_signature_disconnects(self):
        r = APIClient().post("/api/meta/deauthorize", {"signed_request": self.signed({"user_id": "42"})})
        self.assertEqual(r.status_code, 200)
        self.account.refresh_from_db()
        self.assertEqual((self.account.connected, self.account.access_token_enc), (False, ""))

    def test_forged_signature_is_rejected(self):
        r = APIClient().post("/api/meta/deauthorize", {"signed_request": self.signed({"user_id": "42"}, secret="wrong")})
        self.assertEqual(r.status_code, 400)
        self.account.refresh_from_db()
        self.assertTrue(self.account.connected)

    def test_data_deletion_returns_confirmation(self):
        r = APIClient().post("/api/meta/data-deletion", {"signed_request": self.signed({"user_id": "42"})})
        self.assertEqual(r.status_code, 200)
        self.assertIn("confirmation_code", r.json())
        self.account.refresh_from_db()
        self.assertFalse(self.account.connected)
