import shutil
import tempfile
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from api.models import AIJob, Business

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class SeedNexoraTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_creates_workspace_and_is_safe_to_rerun(self):
        call_command("seed_nexora", email="n@test.local", password="testing-pass", stdout=StringIO())
        call_command("seed_nexora", email="n@test.local", password="ignored-on-rerun", stdout=StringIO())
        b = Business.objects.get(user__username="n@test.local")
        self.assertEqual((b.name, b.industry), ("Nexora Coffee Lab", "Restaurant / café"))
        self.assertEqual(b.products.count(), 5)
        self.assertEqual(sorted(b.sources.values_list("category", flat=True)), ["audience", "brand", "brief", "constraints", "products"])
        self.assertEqual(AIJob.objects.filter(business=b, kind="index").count(), 5)
        self.assertEqual(b.accounts.filter(platform="Instagram").count(), 1)
        self.assertTrue(b.user.check_password("testing-pass"))

    def test_new_account_needs_a_password(self):
        with self.assertRaises(CommandError):
            call_command("seed_nexora", email="n@test.local", password=None, stdout=StringIO())
