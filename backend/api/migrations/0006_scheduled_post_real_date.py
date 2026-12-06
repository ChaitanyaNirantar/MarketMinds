from datetime import date, timedelta

from django.db import migrations, models


def to_dates(apps, _schema_editor):
    # Old rows stored a weekday index into the fixed week of Mon Nov 2, 2026.
    for post in apps.get_model("api", "ScheduledPost").objects.all():
        post.scheduled_on = date(2026, 11, 2) + timedelta(days=post.day)
        post.save(update_fields=["scheduled_on"])


class Migration(migrations.Migration):
    dependencies = [("api", "0005_post_image")]

    operations = [
        migrations.AddField("scheduledpost", "scheduled_on", models.DateField(null=True)),
        migrations.RunPython(to_dates, migrations.RunPython.noop),
        migrations.AlterField("scheduledpost", "scheduled_on", models.DateField()),
        migrations.RemoveField("scheduledpost", "day"),
        migrations.RemoveField("scheduledpost", "date"),
    ]
