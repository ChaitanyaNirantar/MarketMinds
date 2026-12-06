"""Endpoints for publishing to Instagram, syncing its numbers, disconnecting, and Meta's required callbacks."""

import base64
import hashlib
import hmac
import json
import secrets

from django.conf import settings
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import ScheduledPost, SocialAccount
from .payload import workspace_json
from .publishing import publish_post, sync_instagram
from .views import business_of


def _published_payload(business, post):
    payload = workspace_json(business)
    payload["published"] = post.status == "Published"
    payload["error"] = post.error or None
    return payload


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def publish_now(request, post_id):
    b = business_of(request)
    post = ScheduledPost.objects.filter(business=b, public_id=post_id).select_related("content").first()
    if not post:
        return Response({"detail": "Post not found."}, status=404)
    if post.status == "Published":
        return Response({"detail": "Already published."}, status=400)
    publish_post(post)
    return Response(_published_payload(b, post))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sync_results(request):
    b = business_of(request)
    summary = sync_instagram(b)
    payload = workspace_json(b)
    payload["sync"] = summary
    return Response(payload)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def instagram_disconnect(request):
    b = business_of(request)
    account = SocialAccount.objects.filter(business=b, platform="Instagram").first()
    if account:
        account.disconnect()
        account.save()
    return Response(workspace_json(b))


# --- Meta app callbacks (set in Instagram > API setup with Instagram login > Business login settings) ------


def _parse_signed_request(signed_request: str) -> dict | None:
    """Verify Meta's signed_request (HMAC-SHA256 with the Instagram app secret)."""
    secret = settings.INSTAGRAM_APP_SECRET
    if not secret:
        return None
    try:
        sig_b64, payload_b64 = signed_request.split(".", 1)
        pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
        sig = base64.urlsafe_b64decode(pad(sig_b64))
        payload = json.loads(base64.urlsafe_b64decode(pad(payload_b64)))
    except (ValueError, json.JSONDecodeError):
        return None
    expected = hmac.new(secret.encode(), payload_b64.encode(), hashlib.sha256).digest()
    return payload if hmac.compare_digest(sig, expected) else None


def _forget(user_id) -> int:
    count = 0
    for account in SocialAccount.objects.filter(platform="Instagram", external_id=str(user_id)):
        account.disconnect()
        account.save()
        count += 1
    return count


@api_view(["POST"])
@permission_classes([AllowAny])
def meta_deauthorize(request):
    """Meta calls this when an owner removes the app from their Instagram settings."""
    payload = _parse_signed_request(request.data.get("signed_request", ""))
    if not payload or not payload.get("user_id"):
        return Response({"detail": "Invalid signed_request."}, status=400)
    _forget(payload["user_id"])
    return Response({"ok": True})


@api_view(["POST"])
@permission_classes([AllowAny])
def meta_data_deletion(request):
    """Meta calls this when an owner asks for their data to be deleted. We drop the stored token and account link."""
    payload = _parse_signed_request(request.data.get("signed_request", ""))
    if not payload or not payload.get("user_id"):
        return Response({"detail": "Invalid signed_request."}, status=400)
    _forget(payload["user_id"])
    code = secrets.token_hex(8)
    return Response({"url": settings.PUBLIC_APP_URL.rstrip("/") + "/login", "confirmation_code": code})
