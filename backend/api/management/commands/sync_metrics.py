from django.core.management.base import BaseCommand

from api.models import Business
from api.publishing import sync_instagram


class Command(BaseCommand):
    help = "Pull post numbers from connected Instagram accounts into Results (run every few hours)."

    def handle(self, *args, **options):
        businesses = Business.objects.filter(accounts__platform="Instagram", accounts__connected=True).exclude(
            accounts__access_token_enc="").distinct()
        for business in businesses:
            self.stdout.write(f"{business}: Instagram - {sync_instagram(business)}")
        if not businesses:
            self.stdout.write("No Instagram accounts connected.")
