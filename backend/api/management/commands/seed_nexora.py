"""Create the Nexora Coffee Lab test workspace: account, profile and its knowledge documents.

Safe to run again: it updates the profile and only adds documents that are not uploaded yet.
The worker started by start-marketminds.command indexes the queued documents.
Instagram is not connected here; log in as Nexora and press Connect on the Schedule page."""
import hashlib
import os
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from api.models import AIJob, Business, KnowledgeSource, Product, SocialAccount

DOCS = settings.BASE_DIR.parent / "docs" / "examples" / "nexora"
CATEGORIES = {"1-business-brief.txt": "brief", "2-menu-and-prices.txt": "products", "3-target-audience.txt": "audience",
              "4-brand-guidelines.txt": "brand", "5-offer-terms-and-restrictions.txt": "constraints"}
PROFILE = dict(
    name="Nexora Coffee Lab", industry="Restaurant / café", location="Champaign, IL",
    description="Specialty coffee shop and coworking café in Campustown with a laptop bar, day passes and memberships.",
    audience_who="UIUC students and remote workers who need a calm place to focus",
    audience_radius="Walking distance of Campustown",
    audience_pains="Finding a seat, fast Wi-Fi, staying for hours without being rushed, noise",
    brand_voices=["Friendly", "Professional"])
PRODUCTS = [
    ("Coworking day pass", "Reserved laptop-bar seat with power, fast Wi-Fi and unlimited drip coffee, 8 AM to 6 PM", "$15"),
    ("Monthly coworking membership", "Daily laptop-bar seat, unlimited drip coffee, 10% off food, 4 meeting room hours", "$129/month"),
    ("Meeting room", "Seats up to 6, TV screen and whiteboard", "$20/hour"),
    ("Nexora Honey Cinnamon Latte", "House signature drink", "$5.50"),
    ("Happy Hour Focus Deal", "Any latte with any pastry, Mon-Fri 2-5 PM, in-store", "$7"),
]


class Command(BaseCommand):
    help = "Create or update the Nexora Coffee Lab test workspace and queue its documents for indexing."

    def add_arguments(self, parser):
        parser.add_argument("--email", default=os.environ.get("NEXORA_LOGIN_EMAIL") or "nexora@nexoracoffee.test")
        parser.add_argument("--password", default=os.environ.get("NEXORA_LOGIN_PASSWORD"),
                            help="Defaults to NEXORA_LOGIN_PASSWORD from marketminds.env.")

    def handle(self, *args, email, password, **options):
        user = get_user_model().objects.filter(username=email).first()
        if not user and len(password or "") < 8:
            raise CommandError("Set NEXORA_LOGIN_PASSWORD in marketminds.env (8+ characters) or pass --password.")
        with transaction.atomic():
            if not user:
                user = get_user_model().objects.create_user(username=email, email=email, password=password)
            business, _ = Business.objects.update_or_create(user=user, defaults=PROFILE)
            business.products.all().delete()
            for i, (name, description, price) in enumerate(PRODUCTS, 1):
                Product.objects.create(business=business, public_id=f"p{i}", name=name, description=description, price=price)
            for platform in ("LinkedIn", "Instagram", "Facebook"):
                SocialAccount.objects.get_or_create(business=business, platform=platform)
            queued = [name for name, category in CATEGORIES.items() if self.add_document(business, name, category)]
        self.stdout.write(self.style.SUCCESS(
            f"Nexora ready. Log in as {email}. Queued {len(queued)} new document(s) for indexing."))

    def add_document(self, business, name, category):
        path = DOCS / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if business.sources.filter(sha256=digest).exists():
            return False
        source = KnowledgeSource(business=business, public_id=uuid.uuid4().hex, name=name, kind="TXT",
                                 sha256=digest, category=category, status="Processing", progress=0)
        with path.open("rb") as fh:
            source.file.save(name, File(fh), save=False)
        source.save()
        AIJob.objects.create(business=business, source=source, kind="index", model=settings.OLLAMA_EMBED_MODEL)
        return True
