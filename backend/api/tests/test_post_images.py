"""Post images: upload checks, AI generation (mocked), signed viewing links and ownership."""
import base64
import io
import json
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api import post_images
from api.models import Business, Campaign, ContentItem

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
MEDIA = tempfile.mkdtemp()
ACCOUNT = "a" * 32
TOKEN = "test_cf_token_0123456789abcdef"


def ai_reply():
    return {"success": True, "result": {"image": base64.b64encode(JPG).decode()}}


@override_settings(MEDIA_ROOT=MEDIA)
class PostImageTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="owner", password="testing-password")
        business = Business.objects.create(user=self.user, name="Harbor Yoga", industry="yoga studio", location="Urbana, IL", brand_voices=["Calm", "Friendly"],
                                           cloudflare_account_id=ACCOUNT, cloudflare_api_token=TOKEN)
        campaign = Campaign.objects.create(business=business, public_id="c1", name="Fall", is_current=True)
        self.item = ContentItem.objects.create(campaign=campaign, public_id="p1", topic="Beginner classes", format="Post",
                                               platform="Instagram", phase="AI draft", image_idea="Instructor guiding a beginner")
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def upload(self, data, **extra):
        return self.api.post("/api/content/p1/image", {"image": SimpleUploadedFile("x.bin", data), **extra}, format="multipart")

    def image_url(self, response):
        return next(c for c in response.json()["content"] if c["id"] == "p1")["imageUrl"]

    def test_upload_checks_bytes_and_serves_through_signed_link_only(self):
        self.assertEqual(self.upload(b"%PDF-1.4 not an image").status_code, 400)
        r = self.upload(PNG)
        self.assertEqual(r.status_code, 200)
        url = self.image_url(r)
        self.assertTrue(url.startswith("/api/media/"))
        served = APIClient().get(url)
        self.assertEqual(b"".join(served.streaming_content), PNG)  # no auth needed: the link is the permission
        self.assertIn('filename="beginner-classes.png"', served["Content-Disposition"])  # name used by "Download image"
        self.assertEqual(APIClient().get(url[:-3] + "xyz").status_code, 404)  # tampered link
        self.item.refresh_from_db()
        self.assertFalse(self.item.image_ai)

    def test_generate_labels_ai_and_card_over_it_keeps_label(self):
        with patch("api.post_images.urllib.request.OpenerDirector.open") as opened:
            opened.return_value.__enter__.return_value = io.BytesIO(json.dumps(ai_reply()).encode())
            r = self.api.post("/api/content/p1/image/generate", {"idea": "Sunrise class by the window"}, format="json")
        self.assertEqual(r.status_code, 200)
        sent = opened.call_args[0][0]
        self.assertIn(b"Sunrise class by the window", sent.data)
        self.assertEqual(sent.get_header("Authorization"), f"Bearer {TOKEN}")  # the owner's own key
        self.assertIn(f"/accounts/{ACCOUNT}/ai/run/@cf/black-forest-labs/flux-2-klein-9b", sent.full_url)
        self.assertTrue(sent.get_header("Content-type").startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="width"\r\n\r\n1024', sent.data)
        self.assertIn(b'name="height"\r\n\r\n1280', sent.data)
        self.assertIn(b"Sunrise class by the window, inside a small independent yoga studio.", sent.data)  # scene first
        self.assertIn(b"Mood: calm, friendly.", sent.data)  # brand voice sets the mood
        self.assertIn(r.json()["business"]["imagePromptStyle"].encode(), sent.data)  # the app shows the exact prompt
        self.assertNotIn(b"Urbana", sent.data)  # the city gets painted onto clothing, so it stays out
        self.item.refresh_from_db()
        self.assertTrue(self.item.image_ai)
        self.upload(JPG, keep_ai_label="1")
        self.item.refresh_from_db()
        self.assertTrue(self.item.image_ai)
        self.upload(JPG)  # a fresh photo of their own is not AI
        self.item.refresh_from_db()
        self.assertFalse(self.item.image_ai)

    def test_generate_without_key_asks_for_it(self):
        self.assertEqual(self.api.delete("/api/business/image-key").json()["imageKeySet"], False)
        with patch("api.post_images.urllib.request.OpenerDirector.open") as opened:
            r = self.api.post("/api/content/p1/image/generate", {}, format="json")
        self.assertEqual(r.status_code, 502)
        self.assertIn("Add your Cloudflare account ID and API token", r.json()["detail"])
        opened.assert_not_called()

    def test_key_is_checked_saved_and_never_sent_back(self):
        put = lambda **body: self.api.put("/api/business/image-key", body, format="json")
        self.assertEqual(put(account_id="not-an-id", api_token=TOKEN).status_code, 400)
        self.assertEqual(put(account_id=ACCOUNT, api_token="has spaces in it, not a token").status_code, 400)
        r = put(account_id="b" * 32, api_token="new_" + TOKEN)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["imageKeySet"])
        self.assertNotIn(TOKEN, r.content.decode())  # write-only: never in any response
        self.assertNotIn(TOKEN, self.api.get("/api/workspace").content.decode())
        self.item.campaign.business.refresh_from_db()
        self.assertEqual(self.item.campaign.business.cloudflare_api_token, "new_" + TOKEN)
        self.assertEqual(APIClient().put("/api/business/image-key", {}, format="json").status_code, 401)

    def test_other_owner_cannot_touch_the_post(self):
        other = APIClient()
        other.force_authenticate(get_user_model().objects.create_user(username="other", password="testing-password"))
        r = other.post("/api/content/p1/image", {"image": SimpleUploadedFile("x.png", PNG)}, format="multipart")
        self.assertEqual(r.status_code, 404)
