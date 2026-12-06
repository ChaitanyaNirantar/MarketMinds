from django.conf import settings
from django.db import models
import uuid


def private_document_path(instance, filename):
    return f"knowledge/{instance.business_id}/{uuid.uuid4().hex}"


def post_image_path(instance, filename):
    return f"post_images/{instance.campaign_id}/{uuid.uuid4().hex}.{filename.rsplit('.', 1)[-1]}"


class Business(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="business")
    name = models.CharField(max_length=200, blank=True)
    website = models.CharField(max_length=300, blank=True)
    industry = models.CharField(max_length=120, blank=True)
    location = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    audience_who = models.TextField(blank=True)
    audience_radius = models.CharField(max_length=80, blank=True)
    audience_pains = models.TextField(blank=True)
    brand_voices = models.JSONField(default=list, blank=True)
    # The owner's own Cloudflare Workers AI key for post photos. Never sent back to the browser.
    # shortcut: token stored unencrypted in local SQLite; encrypt at rest before any shared deployment.
    cloudflare_account_id = models.CharField(max_length=64, blank=True)
    cloudflare_api_token = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.name or self.user.username


class Product(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="products")
    public_id = models.CharField(max_length=40)
    name = models.CharField(max_length=200)
    description = models.CharField(max_length=400, blank=True)
    price = models.CharField(max_length=40, blank=True)

    class Meta:
        unique_together = ("business", "public_id")


class KnowledgeSource(models.Model):
    class Kind(models.TextChoices):
        PDF = "PDF"
        WEBSITE = "Website"
        DOCX = "DOCX"
        TXT = "TXT"

    class Status(models.TextChoices):
        INDEXED = "Indexed"
        PROCESSING = "Processing"
        FAILED = "Failed"

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="sources")
    public_id = models.CharField(max_length=40)
    name = models.CharField(max_length=300)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    chunks = models.IntegerField(null=True, blank=True)
    progress = models.IntegerField(null=True, blank=True)
    error = models.TextField(blank=True)
    file = models.FileField(upload_to=private_document_path, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    embedding_model = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=30, default="general")
    created_at = models.DateTimeField(auto_now_add=True, null=True)

    class Meta:
        unique_together = ("business", "public_id")


class Passage(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="passages")
    source_label = models.CharField(max_length=200)
    text = models.TextField()
    score = models.FloatField(default=0.5)


class Goal(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="goals")
    public_id = models.CharField(max_length=40)
    text = models.TextField()
    outcome = models.CharField(max_length=80, default="Memberships")
    target = models.IntegerField(default=0)
    deadline = models.DateField(null=True, blank=True)
    budget = models.IntegerField(default=0)
    channels = models.JSONField(default=list, blank=True)
    result_label = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=40, default="Draft")
    is_current = models.BooleanField(default=False)

    class Meta:
        unique_together = ("business", "public_id")


class Strategy(models.Model):
    goal = models.OneToOneField(Goal, on_delete=models.CASCADE, related_name="strategy")
    title = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=40, default="Awaiting approval")
    audience = models.TextField(blank=True)
    messages = models.JSONField(default=list, blank=True)
    allocation = models.JSONField(default=list, blank=True)
    conversion_note = models.TextField(blank=True)
    evidence = models.JSONField(default=list, blank=True)


class Campaign(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="campaigns")
    goal = models.ForeignKey(Goal, on_delete=models.SET_NULL, null=True, blank=True, related_name="campaigns")
    public_id = models.CharField(max_length=40)
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=40, default="Draft")
    objective = models.CharField(max_length=200, blank=True)
    audience = models.CharField(max_length=200, blank=True)
    date_range = models.CharField(max_length=80, blank=True)
    members_won = models.IntegerField(null=True, blank=True)
    website_visits = models.IntegerField(default=540)
    trial_leads = models.IntegerField(default=118)
    website_source = models.CharField(max_length=20, default="Imported")
    is_current = models.BooleanField(default=False)

    class Meta:
        unique_together = ("business", "public_id")


class Phase(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="phases")
    name = models.CharField(max_length=80)
    subtitle = models.CharField(max_length=200, blank=True)
    start = models.FloatField(default=0)
    end = models.FloatField(default=1)


class ContentItem(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="content")
    public_id = models.CharField(max_length=40)
    week = models.IntegerField(default=1)
    topic = models.CharField(max_length=200)
    format = models.CharField(max_length=80)
    platform = models.CharField(max_length=40)
    phase = models.CharField(max_length=80)
    status = models.CharField(max_length=40, default="Awaiting")
    caption = models.TextField(blank=True)
    cta = models.CharField(max_length=200, blank=True)
    grounding = models.JSONField(default=list, blank=True)
    # AI-drafted posts keep their cited evidence so the owner can verify before approving.
    hashtags = models.JSONField(default=list, blank=True)
    image_idea = models.CharField(max_length=300, blank=True)
    evidence = models.JSONField(default=list, blank=True)
    generation_id = models.CharField(max_length=40, blank=True)
    # Served only through a signed link (see post_images.py); never a public MEDIA_URL.
    image = models.FileField(upload_to=post_image_path, blank=True)
    image_ai = models.BooleanField(default=False)  # shown as "AI-generated" so owners can label it on Instagram

    class Meta:
        unique_together = ("campaign", "public_id")


class SocialAccount(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="accounts")
    platform = models.CharField(max_length=40)
    connected = models.BooleanField(default=False)
    # Filled only by a real OAuth connect (Instagram today). Never sent to the browser.
    external_id = models.CharField(max_length=64, blank=True)
    username = models.CharField(max_length=100, blank=True)
    # Encrypted with api.crypto; read and write it through the access_token property.
    access_token_enc = models.TextField(blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    token_refreshed_at = models.DateTimeField(null=True, blank=True)
    # "" = fine, "expired" = Instagram rejected the token and the owner must reconnect.
    status = models.CharField(max_length=20, blank=True)
    last_error = models.TextField(blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("business", "platform")

    @property
    def access_token(self) -> str:
        from .crypto import decrypt

        return decrypt(self.access_token_enc)

    @access_token.setter
    def access_token(self, value: str):
        from .crypto import encrypt

        self.access_token_enc = encrypt(value)

    @property
    def is_live(self) -> bool:
        """A real, usable connection (not a demo toggle)."""
        return bool(self.connected and self.external_id and self.access_token_enc)

    def disconnect(self):
        self.connected = False
        self.external_id = ""
        self.username = ""
        self.access_token_enc = ""
        self.token_expires_at = None
        self.token_refreshed_at = None
        self.status = ""
        self.last_error = ""


class ScheduledPost(models.Model):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="posts")
    public_id = models.CharField(max_length=40)
    title = models.CharField(max_length=200)
    platform = models.CharField(max_length=40)
    scheduled_on = models.DateField()
    time = models.CharField(max_length=20, default="9:00 AM")
    status = models.CharField(max_length=20, default="Scheduled")
    error = models.TextField(blank=True)
    content = models.ForeignKey(ContentItem, on_delete=models.SET_NULL, null=True, blank=True, related_name="scheduled_posts")
    # Filled in once Instagram accepts the post.
    external_id = models.CharField(max_length=100, blank=True)
    permalink = models.URLField(max_length=500, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    attempts = models.IntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("business", "public_id")


class ChannelResult(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="results")
    channel = models.CharField(max_length=40)
    impressions = models.IntegerField(default=0)
    clicks = models.IntegerField(default=0)
    leads = models.IntegerField(default=0)
    members = models.IntegerField(default=0)
    source = models.CharField(max_length=20, default="Imported")

    class Meta:
        unique_together = ("campaign", "channel")


class WeeklyMember(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="weekly_members")
    week = models.CharField(max_length=20)
    members = models.IntegerField(default=0)
    order = models.IntegerField(default=0)


class Recommendation(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="recommendations")
    rec = models.CharField(max_length=300)
    decision = models.CharField(max_length=40, blank=True)
    outcome = models.CharField(max_length=80, blank=True)
    is_current = models.BooleanField(default=False)
    confidence = models.CharField(max_length=40, blank=True)
    happened = models.TextField(blank=True)
    why = models.TextField(blank=True)
    next_step = models.TextField(blank=True)
    proposed_goal = models.CharField(max_length=300, blank=True)
    proposed_mix = models.CharField(max_length=200, blank=True)
    proposed_experiment = models.CharField(max_length=200, blank=True)


class KnowledgeChunk(models.Model):
    source = models.ForeignKey(KnowledgeSource, on_delete=models.CASCADE, related_name="indexed_chunks")
    position = models.PositiveIntegerField()
    location = models.CharField(max_length=80)
    text = models.TextField()
    embedding = models.JSONField()

    class Meta:
        ordering = ["source_id", "position"]
        constraints = [models.UniqueConstraint(fields=["source", "position"], name="unique_source_chunk")]


class AIJob(models.Model):
    """Durable, single-worker local queue. No HTTP request waits for inference."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="ai_jobs")
    source = models.ForeignKey(KnowledgeSource, null=True, blank=True, on_delete=models.CASCADE)
    goal = models.ForeignKey(Goal, null=True, blank=True, on_delete=models.CASCADE)
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL)
    kind = models.CharField(max_length=20, choices=[("index", "Index"), ("strategy", "Strategy"), ("recommendation", "Recommendation"), ("content", "Content")])
    status = models.CharField(max_length=30, default="queued")
    stage = models.CharField(max_length=80, default="Queued; start the AI worker")
    error = models.CharField(max_length=300, blank=True)
    snapshot = models.JSONField(default=dict)
    evidence = models.JSONField(default=list)
    output = models.JSONField(default=dict)
    model = models.CharField(max_length=120, blank=True)
    prompt_version = models.CharField(max_length=30, default="rag-v3")
    latency_ms = models.PositiveIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    accepted_at = models.DateTimeField(null=True)
    accepted_idea = models.PositiveSmallIntegerField(null=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["source"], condition=models.Q(status__in=["queued", "running"], kind="index"), name="one_active_index_job"),
            models.UniqueConstraint(fields=["business"], condition=models.Q(status__in=["queued", "running"], kind__in=["strategy", "recommendation"]), name="one_active_generation"),
        ]


class PostMetric(models.Model):
    """One snapshot of a published post's numbers, as Instagram reported them."""

    post = models.ForeignKey(ScheduledPost, on_delete=models.CASCADE, related_name="metrics")
    captured_at = models.DateTimeField(auto_now_add=True)
    views = models.IntegerField(default=0)
    reach = models.IntegerField(default=0)
    likes = models.IntegerField(default=0)
    comments = models.IntegerField(default=0)
    shares = models.IntegerField(default=0)
    saves = models.IntegerField(default=0)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-captured_at", "-id"]
