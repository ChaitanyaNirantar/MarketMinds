import django.db.models.deletion
from django.db import migrations, models


def encrypt_existing_tokens(apps, schema_editor):
    """Tokens saved before this migration were plain text; encrypt them in place."""
    from api.crypto import encrypt

    SocialAccount = apps.get_model("api", "SocialAccount")
    for account in SocialAccount.objects.exclude(access_token_enc=""):
        account.access_token_enc = encrypt(account.access_token_enc)
        account.save(update_fields=["access_token_enc"])


def link_posts_to_content(apps, schema_editor):
    """Posts scheduled before this migration only kept the title; find their content item by topic."""
    ScheduledPost = apps.get_model("api", "ScheduledPost")
    ContentItem = apps.get_model("api", "ContentItem")
    for post in ScheduledPost.objects.filter(content__isnull=True):
        item = (
            ContentItem.objects.filter(campaign__business_id=post.business_id, topic=post.title)
            .order_by("-campaign__is_current", "-id")
            .first()
        )
        if item:
            post.content = item
            post.save(update_fields=["content"])


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0007_business_cloudflare_key"),
    ]

    operations = [
        migrations.RenameField("socialaccount", "access_token", "access_token_enc"),
        migrations.RunPython(encrypt_existing_tokens, migrations.RunPython.noop),
        migrations.AddField("socialaccount", "token_refreshed_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField("socialaccount", "status", models.CharField(blank=True, max_length=20)),
        migrations.AddField("socialaccount", "last_error", models.TextField(blank=True)),
        migrations.AddField("socialaccount", "last_synced_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField(
            "scheduledpost",
            "content",
            models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="scheduled_posts", to="api.contentitem",
            ),
        ),
        migrations.RunPython(link_posts_to_content, migrations.RunPython.noop),
        migrations.AddField("scheduledpost", "external_id", models.CharField(blank=True, max_length=100)),
        migrations.AddField("scheduledpost", "permalink", models.URLField(blank=True, max_length=500)),
        migrations.AddField("scheduledpost", "published_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField("scheduledpost", "attempts", models.IntegerField(default=0)),
        migrations.AddField("scheduledpost", "last_attempt_at", models.DateTimeField(blank=True, null=True)),
        migrations.CreateModel(
            name="PostMetric",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("captured_at", models.DateTimeField(auto_now_add=True)),
                ("views", models.IntegerField(default=0)),
                ("reach", models.IntegerField(default=0)),
                ("likes", models.IntegerField(default=0)),
                ("comments", models.IntegerField(default=0)),
                ("shares", models.IntegerField(default=0)),
                ("saves", models.IntegerField(default=0)),
                ("raw", models.JSONField(blank=True, default=dict)),
                (
                    "post",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE, related_name="metrics", to="api.scheduledpost"
                    ),
                ),
            ],
            options={"ordering": ["-captured_at", "-id"]},
        ),
    ]
