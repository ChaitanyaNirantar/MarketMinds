"""Publishing scheduled Instagram posts and pulling their numbers back into Results."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Max
from django.utils import timezone

from . import instagram, post_images
from .models import Business, ChannelResult, PostMetric, ScheduledPost, SocialAccount

log = logging.getLogger(__name__)


def scheduled_at(post: ScheduledPost) -> datetime:
    """The post's calendar date plus its "5:30 PM" time, in the server's time zone."""
    try:
        t = datetime.strptime(post.time.strip(), "%I:%M %p").time()
    except ValueError:
        t = datetime.strptime("9:00 AM", "%I:%M %p").time()
    return timezone.make_aware(datetime.combine(post.scheduled_on, t))


def live_instagram(business_id) -> SocialAccount | None:
    account = SocialAccount.objects.filter(business_id=business_id, platform="Instagram").first()
    return account if account and account.is_live else None


def mark_reconnect(account: SocialAccount, message: str):
    account.connected = False
    account.status = "expired"
    account.last_error = message
    account.save(update_fields=["connected", "status", "last_error"])


def _fail(post: ScheduledPost, message: str) -> ScheduledPost:
    post.status = "Failed"
    post.error = message
    post.save()
    return post


def publish_post(post: ScheduledPost, *, now: datetime | None = None) -> ScheduledPost:
    """Send one post to Instagram. Records success or failure on the post and never raises InstagramError."""
    now = now or timezone.now()
    post.attempts += 1
    post.last_attempt_at = now
    if post.platform != "Instagram":
        return _fail(post, f"Publishing to {post.platform} is not set up yet. Export it and post it by hand.")
    account = live_instagram(post.business_id)
    if not account:
        return _fail(post, "Connect Instagram on the Schedule page, then retry.")
    item = post.content
    if not item:
        return _fail(post, "This post is no longer linked to its content. Schedule it again from the Content page.")
    if not item.image:
        return _fail(post, "Instagram needs an image. Add one to this post on the Content page, then retry.")
    try:
        image_url = post_images.public_jpeg_url(item)
        caption = instagram.compose_caption(item)
        instagram.refresh_if_needed(account)
        media_id, permalink = instagram.publish_image(account, image_url, caption)
    except (instagram.InstagramError, post_images.ImageError) as exc:
        if getattr(exc, "auth", False):
            mark_reconnect(account, str(exc))
            return _fail(post, "Instagram sign-in expired. Reconnect Instagram, then retry.")
        log.warning("Publishing %s failed: %s", post.public_id, exc)
        return _fail(post, str(exc))
    post.status = "Published"
    post.error = ""
    post.external_id = media_id
    post.permalink = permalink
    post.published_at = now
    post.save()
    return post


def publish_due_posts(now: datetime | None = None) -> dict[str, int]:
    """Publish every scheduled Instagram post whose time has come. Safe to run every minute."""
    now = now or timezone.now()
    max_late = timedelta(minutes=settings.PUBLISH_MAX_LATENESS_MINUTES)
    counts = {"published": 0, "failed": 0, "missed": 0, "skipped": 0}
    candidates = ScheduledPost.objects.filter(
        status="Scheduled", platform="Instagram", external_id="", scheduled_on__lte=timezone.localdate(now)
    ).select_related("content")
    for post in candidates:
        due = scheduled_at(post)
        if due > now:
            continue
        if not live_instagram(post.business_id):
            counts["skipped"] += 1  # Instagram not connected for this business: nothing real to post to
            continue
        # Claim the post so two overlapping runs never publish it twice.
        if not ScheduledPost.objects.filter(pk=post.pk, status="Scheduled").update(status="Publishing"):
            continue
        if now - due > max_late:
            _fail(post, "Missed its time slot, so it was not posted late. Click Retry to publish it now.")
            counts["missed"] += 1
            continue
        publish_post(post, now=now)
        counts["published" if post.status == "Published" else "failed"] += 1
    return counts


def sync_instagram(business: Business) -> str:
    """Pull fresh numbers for this business's published Instagram posts, then refresh Results. Returns a summary."""
    account = live_instagram(business.id)
    if not account:
        return "Instagram is not connected."
    posts = list(
        ScheduledPost.objects.filter(business=business, platform="Instagram", status="Published").exclude(external_id="")
    )
    try:
        instagram.refresh_if_needed(account)
        snapshots = []
        for post in posts:
            values = instagram.media_insights(account, post.external_id)
            snapshots.append(PostMetric(
                post=post, views=values.get("views", 0), reach=values.get("reach", 0), likes=values.get("likes", 0),
                comments=values.get("comments", 0), shares=values.get("shares", 0), saves=values.get("saved", 0), raw=values,
            ))
    except instagram.InstagramError as exc:
        if exc.auth:
            mark_reconnect(account, str(exc))
            return "Instagram sign-in expired. Reconnect Instagram."
        return f"Failed: {exc}"
    PostMetric.objects.bulk_create(snapshots)
    account.last_synced_at = timezone.now()
    account.save(update_fields=["last_synced_at"])
    rollup_results(business)
    return f"{len(snapshots)} post{'s' if len(snapshots) != 1 else ''} updated"


def rollup_results(business: Business) -> int:
    """Put each campaign's Instagram views (latest snapshot per post) into its Instagram results row as Connected.

    Only impressions come from Instagram. Clicks, leads and members are left as the owner entered them:
    Instagram does not report link clicks per post and does not know who joined."""
    updated = 0
    for campaign in business.campaigns.all():
        posts = ScheduledPost.objects.filter(business=business, platform="Instagram", content__campaign=campaign).exclude(external_id="")
        latest = PostMetric.objects.filter(post__in=posts).values("post").annotate(last=Max("id")).values_list("last", flat=True)
        metrics = list(PostMetric.objects.filter(id__in=list(latest)))
        if not metrics:
            continue
        row, _ = ChannelResult.objects.get_or_create(campaign=campaign, channel="Instagram")
        row.impressions = sum(m.views for m in metrics)
        row.source = "Connected"
        row.save(update_fields=["impressions", "source"])
        updated += 1
    return updated
