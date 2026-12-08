"""Admin for every model. Secrets (API tokens) and huge fields (embeddings) are never shown or editable here."""
from django.contrib import admin

from . import models


@admin.register(models.Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "industry", "location", "has_image_key")
    list_filter = ("industry",)
    search_fields = ("name", "user__username", "user__email", "industry", "location")
    exclude = ("cloudflare_api_token",)

    @admin.display(boolean=True, description="Image key set")
    def has_image_key(self, obj):
        return bool(obj.cloudflare_api_token)


@admin.register(models.Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "price")
    list_filter = ("business",)
    search_fields = ("name", "description", "business__name")


@admin.register(models.KnowledgeSource)
class KnowledgeSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "kind", "category", "status", "chunks", "created_at")
    list_filter = ("status", "kind", "category")
    search_fields = ("name", "business__name", "sha256")
    readonly_fields = ("sha256", "embedding_model", "created_at")


@admin.register(models.Passage)
class PassageAdmin(admin.ModelAdmin):
    list_display = ("source_label", "business", "score")
    list_filter = ("business",)
    search_fields = ("source_label", "text")


@admin.register(models.Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ("text", "business", "outcome", "target", "deadline", "status", "is_current")
    list_filter = ("status", "outcome", "is_current")
    search_fields = ("text", "business__name")


@admin.register(models.Strategy)
class StrategyAdmin(admin.ModelAdmin):
    list_display = ("title", "goal", "status", "citation_count")
    list_filter = ("status",)
    search_fields = ("title", "audience", "goal__text", "goal__business__name")

    @admin.display(description="Citations")
    def citation_count(self, obj):
        return len(obj.evidence or [])


@admin.register(models.Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "status", "date_range", "is_current")
    list_filter = ("status", "is_current")
    search_fields = ("name", "objective", "business__name")


@admin.register(models.Phase)
class PhaseAdmin(admin.ModelAdmin):
    list_display = ("name", "campaign", "start", "end")
    list_filter = ("campaign",)
    search_fields = ("name", "subtitle", "campaign__name")


@admin.register(models.ContentItem)
class ContentItemAdmin(admin.ModelAdmin):
    list_display = ("topic", "campaign", "platform", "format", "week", "status", "image_ai")
    list_filter = ("status", "platform", "format", "image_ai")
    search_fields = ("topic", "caption", "campaign__name")


@admin.register(models.SocialAccount)
class SocialAccountAdmin(admin.ModelAdmin):
    list_display = ("business", "platform", "connected", "username", "token_expires_at")
    list_filter = ("platform", "connected")
    search_fields = ("business__name", "username", "external_id")
    exclude = ("access_token",)


@admin.register(models.ScheduledPost)
class ScheduledPostAdmin(admin.ModelAdmin):
    list_display = ("title", "business", "platform", "scheduled_on", "time", "status")
    list_filter = ("status", "platform")
    search_fields = ("title", "business__name", "error")
    date_hierarchy = "scheduled_on"


@admin.register(models.ChannelResult)
class ChannelResultAdmin(admin.ModelAdmin):
    list_display = ("campaign", "channel", "impressions", "clicks", "leads", "members", "source")
    list_filter = ("channel", "source")
    search_fields = ("campaign__name", "campaign__business__name")


@admin.register(models.WeeklyMember)
class WeeklyMemberAdmin(admin.ModelAdmin):
    list_display = ("campaign", "week", "members", "order")
    list_filter = ("campaign",)
    search_fields = ("campaign__name", "week")


@admin.register(models.Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ("rec", "campaign", "decision", "outcome", "confidence", "is_current")
    list_filter = ("decision", "is_current", "confidence")
    search_fields = ("rec", "campaign__name", "why", "next_step")


@admin.register(models.KnowledgeChunk)
class KnowledgeChunkAdmin(admin.ModelAdmin):
    list_display = ("source", "position", "location", "preview")
    list_filter = ("source__business",)
    search_fields = ("text", "source__name", "location")
    exclude = ("embedding",)  # hundreds of floats per row; useless in a form and slow to render

    @admin.display(description="Text")
    def preview(self, obj):
        return obj.text[:80]


@admin.register(models.AIJob)
class AIJobAdmin(admin.ModelAdmin):
    list_display = ("kind", "status", "stage", "latency_ms", "created_at", "business", "model")
    list_filter = ("kind", "status", "model")
    search_fields = ("business__name", "stage", "error")
    readonly_fields = ("created_at", "updated_at", "latency_ms", "model", "prompt_version")
    date_hierarchy = "created_at"
