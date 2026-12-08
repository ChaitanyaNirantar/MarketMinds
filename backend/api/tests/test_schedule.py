from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Business, Campaign, ContentItem, ScheduledPost

TODAY = date(2026, 12, 5)


@patch("django.utils.timezone.localdate", return_value=TODAY)
class ScheduleTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="owner", password="testing-password")
        self.business = Business.objects.create(user=user, name="Northside Barber Co.", industry="Barbershop")
        campaign = Campaign.objects.create(business=self.business, public_id="c1", name="Student Tuesday", is_current=True)
        for i in range(3):
            ContentItem.objects.create(campaign=campaign, public_id=f"p{i}", topic=f"Post {i}", format="Post", platform="Instagram", status="Approved")
        self.api = APIClient()
        self.api.force_authenticate(user)

    def test_approved_posts_go_on_free_days_from_tomorrow(self, _today):
        ScheduledPost.objects.create(business=self.business, public_id="x", title="Existing", platform="Instagram", scheduled_on=TODAY + timedelta(days=2))
        r = self.api.post("/api/schedule/approved", {}, format="json")
        self.assertEqual(r.json()["added"], 3)
        days = sorted(p["on"] for p in r.json()["posts"] if p["title"].startswith("Post"))
        self.assertEqual(days, ["2026-12-06", "2026-12-08", "2026-12-09"])  # Dec 7 already had a post
        self.assertIn("Sun, Dec 6", [p["date"] for p in r.json()["posts"]])

    def test_move_takes_a_real_date_and_refuses_the_past(self, _today):
        post = ScheduledPost.objects.create(business=self.business, public_id="x", title="T", platform="Instagram", scheduled_on=TODAY + timedelta(days=1))
        move = lambda on: self.api.post("/api/posts/x/move", {"on": on}, format="json")
        self.assertEqual(move("2026-12-20").status_code, 200)
        post.refresh_from_db()
        self.assertEqual(post.scheduled_on, date(2026, 12, 20))
        self.assertEqual(move("2026-12-04").status_code, 400)
        self.assertEqual(move("next tuesday").status_code, 400)
        post.status = "Published"
        post.save()
        self.assertEqual(move("2026-12-21").status_code, 400)
