from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0006_scheduled_post_real_date")]

    operations = [
        migrations.AddField("business", "cloudflare_account_id", models.CharField(blank=True, max_length=64)),
        migrations.AddField("business", "cloudflare_api_token", models.CharField(blank=True, max_length=200)),
    ]
