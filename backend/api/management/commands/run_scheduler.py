import time

from django.core.management.base import BaseCommand

from api.models import Business
from api.publishing import publish_due_posts, sync_instagram


class Command(BaseCommand):
    help = "Local scheduler: publish due Instagram posts every minute and sync their numbers every few hours."

    def add_arguments(self, parser):
        parser.add_argument("--sync-hours", type=float, default=3.0)

    def handle(self, *args, sync_hours, **options):
        last_sync = 0.0
        self.stdout.write("Scheduler running. Press Ctrl+C to stop.")
        while True:
            counts = publish_due_posts()
            if any(counts[k] for k in ("published", "failed", "missed")):
                self.stdout.write(f"publish: {counts}")
            if time.monotonic() - last_sync >= sync_hours * 3600:
                businesses = Business.objects.filter(accounts__platform="Instagram", accounts__connected=True).exclude(
                    accounts__access_token_enc="").distinct()
                for business in businesses:
                    self.stdout.write(f"sync {business}: {sync_instagram(business)}")
                last_sync = time.monotonic()
            time.sleep(60)
