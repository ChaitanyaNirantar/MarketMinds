"""CSV exports: owner-only access, correct columns and formula escaping."""
import csv
import io

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Business, Campaign, ChannelResult, ContentItem


def read_csv(response):
    return list(csv.reader(io.StringIO(response.content.decode("utf-8"))))


class ExportTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner", password="testing-password")
        self.other = users.create_user(username="other", password="testing-password")
        mine = Campaign.objects.create(business=Business.objects.create(user=self.owner),
                                       public_id="c1", name="Spring Launch")
        theirs = Campaign.objects.create(business=Business.objects.create(user=self.other),
                                         public_id="c1", name="Rival Campaign")
        ContentItem.objects.create(campaign=mine, public_id="p1", week=1, topic="Day pass", format="Reel",
                                   platform="Instagram", phase="Awareness", status="Approved",
                                   caption="=HYPERLINK(\"http://evil\")", cta="Book now",
                                   hashtags=["#coffee", "#cowork"])
        ContentItem.objects.create(campaign=theirs, public_id="p1", topic="Secret post", format="Post",
                                   platform="LinkedIn", phase="Launch", caption="Rival caption")
        ChannelResult.objects.create(campaign=mine, channel="Instagram", impressions=1200, clicks=80,
                                     leads=12, members=4, source="Imported")
        ChannelResult.objects.create(campaign=theirs, channel="LinkedIn", impressions=999, source="Connected")
        self.api = APIClient()

    def test_logged_out_request_is_rejected(self):
        for url in ("/api/export/posts.csv", "/api/export/results.csv"):
            self.assertIn(self.api.get(url).status_code, (401, 403))

    def test_posts_csv_has_header_and_only_the_owners_rows(self):
        self.api.force_authenticate(self.owner)
        response = self.api.get("/api/export/posts.csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn('filename="posts.csv"', response["Content-Disposition"])
        rows = read_csv(response)
        self.assertEqual(rows[0], ["campaign", "week", "platform", "topic", "format", "phase",
                                   "status", "caption", "cta", "hashtags"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], "Spring Launch")
        self.assertEqual(rows[1][9], "#coffee #cowork")
        self.assertNotIn("Rival", response.content.decode("utf-8"))
        self.assertNotIn("Secret post", response.content.decode("utf-8"))

    def test_results_csv_has_header_and_only_the_owners_rows(self):
        self.api.force_authenticate(self.owner)
        rows = read_csv(self.api.get("/api/export/results.csv"))
        self.assertEqual(rows[0], ["campaign", "channel", "impressions", "clicks", "leads", "members", "source"])
        self.assertEqual(rows[1:], [["Spring Launch", "Instagram", "1200", "80", "12", "4", "Imported"]])

    def test_other_user_sees_only_their_own_rows(self):
        self.api.force_authenticate(self.other)
        body = self.api.get("/api/export/results.csv").content.decode("utf-8")
        self.assertIn("Rival Campaign", body)
        self.assertNotIn("Spring Launch", body)

    def test_formula_cells_are_escaped(self):
        self.api.force_authenticate(self.owner)
        rows = read_csv(self.api.get("/api/export/posts.csv"))
        self.assertEqual(rows[1][7], "'=HYPERLINK(\"http://evil\")")

    def test_session_login_can_download(self):
        client = self.client
        client.force_login(self.owner)
        response = client.get("/api/export/results.csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Spring Launch", response.content.decode("utf-8"))

    def test_user_without_business_gets_header_only(self):
        lonely = get_user_model().objects.create_user(username="new", password="testing-password")
        self.api.force_authenticate(lonely)
        self.assertEqual(len(read_csv(self.api.get("/api/export/posts.csv"))), 1)
