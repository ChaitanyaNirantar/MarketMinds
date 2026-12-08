"""Server-rendered pages: landing, login protection, owner-only reports and the results form."""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from api.models import Business, Campaign, ChannelResult, ContentItem, Goal, ScheduledPost, Strategy

User = get_user_model()


class WebPagesTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner@shop.test", email="owner@shop.test", password="testing-password")
        self.business = Business.objects.create(user=self.owner, name="Nexora Coffee Lab")
        goal = Goal.objects.create(business=self.business, public_id="g1", text="100 guests in 30 days", outcome="Guests", target=100)
        Strategy.objects.create(
            goal=goal, title="Day-pass push", status="Approved",
            evidence=[{"claim": "Day pass costs $12", "citation_id": "S1", "quote": "A day pass is $12 and includes one drink."}],
        )
        self.campaign = Campaign.objects.create(business=self.business, goal=goal, public_id="c1", name="Winter guests", is_current=True)
        ContentItem.objects.create(campaign=self.campaign, public_id="p1", topic="Try a day pass", format="Post",
                                   platform="Instagram", phase="AI draft", status="Approved", caption="Come work from Nexora.")
        ScheduledPost.objects.create(business=self.business, public_id="s1", title="Try a day pass", platform="Instagram",
                                     scheduled_on=date(2026, 12, 10))
        ChannelResult.objects.create(campaign=self.campaign, channel="Instagram", impressions=1000, clicks=50, leads=10, members=4)
        self.url = self.campaign.get_absolute_url()

    def login(self, user=None):
        self.client.force_login(user or self.owner)

    def post_result(self, **overrides):
        data = {"channel": "Facebook", "impressions": 500, "clicks": 20, "leads": 6, "members": 2, **overrides}
        return self.client.post(self.url, data)

    def test_landing_is_public(self):
        r = self.client.get(reverse("web:landing"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "MarketMinds")
        self.assertTemplateUsed(r, "web/base.html")

    def test_reports_require_login(self):
        r = self.client.get(reverse("web:reports"))
        self.assertRedirects(r, f"{reverse('web:login')}?next={reverse('web:reports')}")
        self.assertRedirects(self.client.get(self.url), f"{reverse('web:login')}?next={self.url}")

    def test_login_page_and_session_login(self):
        self.assertEqual(self.client.get(reverse("web:login")).status_code, 200)
        r = self.client.post(reverse("web:login"), {"username": "owner@shop.test", "password": "testing-password"})
        self.assertRedirects(r, reverse("web:reports"))

    def test_logout_is_post_only(self):
        self.login()
        r = self.client.post(reverse("web:logout"))
        self.assertRedirects(r, reverse("web:landing"))
        self.assertRedirects(self.client.get(reverse("web:reports")), f"{reverse('web:login')}?next={reverse('web:reports')}")

    def test_owner_sees_list_and_report(self):
        self.login()
        listing = self.client.get(reverse("web:reports"))
        self.assertContains(listing, f'href="{self.url}"')
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "100 guests in 30 days")
        self.assertContains(r, "A day pass is $12 and includes one drink.")  # strategy citation
        self.assertContains(r, "Come work from Nexora.")  # post card partial
        self.assertEqual(r.context["totals"], {"impressions": 1000, "clicks": 50, "leads": 10, "members": 4})

    def test_demo_style_citations_render(self):
        # seed_demo stores evidence as kind/text/source (no claim, quote or citation_id).
        strategy = self.campaign.goal.strategy
        strategy.evidence = [{"kind": "Fact", "text": "62% of members joined as beginners.", "source": "member-survey.pdf"}]
        strategy.save()
        self.login()
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "62% of members joined as beginners.")
        self.assertContains(r, "Source: member-survey.pdf")

    def test_other_users_report_is_404(self):
        stranger = User.objects.create_user(username="other@shop.test", password="testing-password")
        Business.objects.create(user=stranger, name="Other")
        self.login(stranger)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertNotContains(self.client.get(reverse("web:reports")), "Winter guests")
        self.assertEqual(self.post_result().status_code, 404)
        self.assertFalse(ChannelResult.objects.filter(channel="Facebook").exists())

    def test_empty_campaign_renders_without_errors(self):
        empty = Campaign.objects.create(business=self.business, public_id="c2", name="Fresh start")
        self.login()
        r = self.client.get(empty.get_absolute_url())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "No strategy accepted")
        self.assertContains(r, "No results recorded yet")
        self.assertEqual(r.context["totals"]["leads"], 0)

    def test_invalid_results_show_errors_and_save_nothing(self):
        self.login()
        for bad, field in (({"impressions": -5}, "impressions"), ({"members": 9, "leads": 3}, "members"), ({"clicks": 900}, "clicks")):
            r = self.post_result(**bad)
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.context["form"].errors.get(field), bad)
        self.assertFalse(ChannelResult.objects.filter(campaign=self.campaign, channel="Facebook").exists())

    def test_valid_results_save_and_redirect(self):
        self.login()
        r = self.post_result()
        self.assertRedirects(r, self.url, fetch_redirect_response=False)  # fetching would use up the one-time message
        row = ChannelResult.objects.get(campaign=self.campaign, channel="Facebook")
        self.assertEqual((row.impressions, row.clicks, row.leads, row.members, row.source), (500, 20, 6, 2, "Typed"))
        self.assertContains(self.client.get(self.url), "Saved Facebook results.")
        # Saving the same channel again updates it instead of adding a row.
        self.post_result(impressions=800)
        self.assertEqual(ChannelResult.objects.filter(campaign=self.campaign, channel="Facebook").count(), 1)

    def test_admin_lists_every_model_and_hides_secrets(self):
        from django.apps import apps

        from api.models import SocialAccount

        self.business.cloudflare_api_token = "cf-secret-token-value"
        self.business.save()
        SocialAccount.objects.create(business=self.business, platform="Instagram", connected=True, access_token="ig-secret-token-value")
        admin_user = User.objects.create_superuser(username="admin", email="admin@shop.test", password="testing-password")
        self.client.force_login(admin_user)
        for model in apps.get_app_config("api").get_models():
            url = reverse(f"admin:api_{model._meta.model_name}_changelist")
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for url in (reverse("admin:api_business_change", args=[self.business.pk]),
                    reverse("admin:api_socialaccount_changelist"),
                    reverse("admin:api_socialaccount_change", args=[SocialAccount.objects.get().pk])):
            body = self.client.get(url).content.decode()
            self.assertNotIn("cf-secret-token-value", body)
            self.assertNotIn("ig-secret-token-value", body)

    def test_get_absolute_url_matches_route(self):
        self.assertEqual(self.url, reverse("web:campaign_report", args=[self.campaign.pk]))
        self.assertEqual(self.url, f"/reports/campaigns/{self.campaign.pk}/")
