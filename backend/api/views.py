import os
import re
import time
from datetime import date, timedelta

from django.contrib.auth import authenticate, get_user_model
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import (
    Business,
    ChannelResult,
    ContentItem,
    Goal,
    Product,
    ScheduledPost,
    SocialAccount,
)
from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.text import slugify
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect

from . import instagram, post_images
from .payload import SAMPLE_RESULTS, current_campaign, source_json, workspace_json
from .seed import seed_demo

User = get_user_model()


def business_of(request) -> Business:
    business, _ = Business.objects.get_or_create(user=request.user)
    return business


def ok_workspace(business):
    return Response(workspace_json(business))


@api_view(["GET"])
@permission_classes([AllowAny])
def health(_request):
    return Response({"ok": True, "service": "marketminds-django"})


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    if not email or not password:
        return Response({"detail": "Email and password are required."}, status=400)
    user = authenticate(username=email, password=password)
    if user is None:
        return Response({"detail": "Those credentials do not match an account."}, status=400)
    token, _ = Token.objects.get_or_create(user=user)
    business, _ = Business.objects.get_or_create(user=user)
    return Response({"token": token.key, "email": user.username, "workspace": workspace_json(business)})


@api_view(["POST"])
@permission_classes([AllowAny])
def signup(request):
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    name = (request.data.get("name") or "").strip()
    if not email or "@" not in email:
        return Response({"detail": "Enter a valid email address."}, status=400)
    if len(password) < 8:
        return Response({"detail": "Use at least 8 characters."}, status=400)
    if not name:
        return Response({"detail": "Enter your business name."}, status=400)
    if User.objects.filter(username=email).exists():
        return Response({"detail": "An account with that email already exists."}, status=400)
    user = User.objects.create_user(username=email, email=email, password=password)
    Business.objects.create(user=user, name=name)
    for platform, connected in (("LinkedIn", False), ("Instagram", False), ("Facebook", False)):
        SocialAccount.objects.create(business=user.business, platform=platform, connected=connected)
    token = Token.objects.create(user=user)
    return Response({"token": token.key, "email": email, "workspace": workspace_json(user.business)}, status=201)


@api_view(["POST"])
@permission_classes([AllowAny])
def seed(_request):
    """Reset the Iron Peak Fitness demo account. Handy while testing locally."""
    user = seed_demo(reset=True)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"ok": True, "email": user.username, "token": token.key, "password": "password123"})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def workspace(request):
    return ok_workspace(business_of(request))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def save_business(request):
    b = business_of(request)
    data = request.data
    b.name = data.get("name", b.name)
    b.website = data.get("website", b.website)
    b.industry = data.get("industry", b.industry)
    b.location = data.get("location", b.location)
    b.description = data.get("description", b.description)
    audience = data.get("audience") or {}
    b.audience_who = audience.get("who", b.audience_who)
    b.audience_radius = audience.get("radius", b.audience_radius)
    b.audience_pains = audience.get("pains", b.audience_pains)
    b.brand_voices = data.get("brandVoices", b.brand_voices)
    b.save()
    products = data.get("products")
    if products is not None:
        b.products.all().delete()
        for i, p in enumerate(products):
            Product.objects.create(
                business=b,
                public_id=p.get("id") or f"p{i+1}",
                name=p.get("name") or "",
                description=p.get("description") or "",
                price=p.get("price") or "",
            )
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_content(request):
    """Content is already drafted in the demo seed; this just acknowledges the action."""
    return ok_workspace(business_of(request))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def bulk_content_status(request):
    b = business_of(request)
    campaign = current_campaign(b)
    ids = request.data.get("ids") or []
    new_status = request.data.get("status")
    if not campaign or not new_status:
        return Response({"detail": "ids and status are required."}, status=400)
    ContentItem.objects.filter(campaign=campaign, public_id__in=ids).update(status=new_status)
    return ok_workspace(b)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_content(request, content_id):
    b = business_of(request)
    campaign = current_campaign(b)
    item = ContentItem.objects.filter(campaign=campaign, public_id=content_id).first() if campaign else None
    if not item:
        return Response({"detail": "Content not found."}, status=404)
    if "caption" in request.data:
        item.caption = request.data["caption"]
        item.status = "Edited"
    if "status" in request.data:
        item.status = request.data["status"]
    item.save()
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def connect_account(request, platform):
    if platform == "Instagram":
        return Response({"detail": "Instagram connects through Instagram login."}, status=400)
    b = business_of(request)
    account, _ = SocialAccount.objects.get_or_create(business=b, platform=platform)
    account.connected = True
    account.save()
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def retry_post(request, post_id):
    b = business_of(request)
    post = ScheduledPost.objects.filter(business=b, public_id=post_id).first()
    if not post:
        return Response({"detail": "Post not found."}, status=404)
    account = SocialAccount.objects.filter(business=b, platform=post.platform).first()
    if account and not account.connected:
        return Response({"detail": f"Reconnect {post.platform} first."}, status=400)
    if post.platform == "Instagram" and account and account.is_live:
        # A real Instagram post: retrying means publishing it now, not waiting for a slot that has passed.
        from .publishing import publish_post

        publish_post(post)
        payload = workspace_json(b)
        payload["published"] = post.status == "Published"
        payload["error"] = post.error or None
        return Response(payload)
    post.status = "Scheduled"
    post.error = ""
    post.save()
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def move_post(request, post_id):
    b = business_of(request)
    post = ScheduledPost.objects.filter(business=b, public_id=post_id).first()
    if not post:
        return Response({"detail": "Post not found."}, status=404)
    if post.status != "Scheduled":
        return Response({"detail": "Only scheduled posts can be moved."}, status=400)
    try:
        on = date.fromisoformat(str(request.data.get("on")))
    except ValueError:
        return Response({"detail": "Send the new date as YYYY-MM-DD."}, status=400)
    if on < timezone.localdate():
        return Response({"detail": "Pick today or a later date."}, status=400)
    post.scheduled_on = on
    post.save()
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def schedule_approved(request):
    b = business_of(request)
    campaign = current_campaign(b)
    if not campaign:
        return Response({"added": 0, **workspace_json(b)})
    scheduled_titles = set(b.posts.values_list("title", flat=True))
    to_add = [c for c in campaign.content.filter(status="Approved") if c.topic not in scheduled_titles]
    # One post per day from tomorrow, skipping days that already have a post; the owner can drag them after.
    taken = set(b.posts.values_list("scheduled_on", flat=True))
    on = timezone.localdate()
    for i, c in enumerate(to_add):
        on += timedelta(days=1)
        while on in taken:
            on += timedelta(days=1)
        taken.add(on)
        ScheduledPost.objects.create(
            business=b,
            public_id=f"sp-{c.public_id}",
            title=c.topic,
            platform="Instagram" if c.platform == "All" else c.platform,
            content=c,
            scheduled_on=on,
            time="12:00 PM" if i % 2 else "5:30 PM",
            status="Scheduled",
        )
    payload = workspace_json(b)
    payload["added"] = len(to_add)
    return Response(payload)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sample_results(_request):
    return Response(SAMPLE_RESULTS)


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def save_results(request):
    b = business_of(request)
    campaign = current_campaign(b)
    if not campaign:
        return Response({"detail": "No campaign."}, status=400)
    rows = request.data.get("rows") or []
    campaign.results.all().delete()
    for row in rows:
        ChannelResult.objects.create(
            campaign=campaign,
            channel=row["channel"],
            impressions=int(row.get("impressions") or 0),
            clicks=int(row.get("clicks") or 0),
            leads=int(row.get("leads") or 0),
            members=int(row.get("members") or 0),
            source=row.get("source") or "Typed",
        )
    if "visits" in request.data:
        campaign.website_visits = int(request.data.get("visits") or 0)
    if "leads" in request.data:
        campaign.trial_leads = int(request.data.get("leads") or 0)
    if request.data.get("websiteSource"):
        campaign.website_source = request.data["websiteSource"]
    campaign.save()
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def accept_recommendation(request):
    b = business_of(request)
    campaign = current_campaign(b)
    rec = campaign.recommendations.filter(is_current=True).first() if campaign else None
    text = (request.data.get("text") or "").strip()
    if rec and not text:
        text = f"Get {rec.proposed_goal} with a retention-and-referral campaign."
    if rec:
        rec.decision = "Accepted"
        rec.save()
    b.goals.update(is_current=False)
    goal = Goal.objects.create(
        business=b,
        public_id=f"g{int(time.time())}",
        text=text or "Get 40 repeat customers and 20 referrals by Dec 20.",
        outcome="Repeat customers",
        target=40,
        deadline=date(2026, 12, 20),
        channels=["Facebook", "Instagram", "LinkedIn"],
        status="Draft",
        is_current=True,
    )
    if request.data.get("deadline"):
        goal.deadline = date.fromisoformat(request.data["deadline"])
        goal.save()
    return ok_workspace(b)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def dismiss_recommendation(request):
    b = business_of(request)
    campaign = current_campaign(b)
    rec = campaign.recommendations.filter(is_current=True).first() if campaign else None
    if rec:
        rec.decision = "Dismissed"
        rec.save()
    return ok_workspace(b)



@api_view(["POST"])
@permission_classes([IsAuthenticated])
def instagram_connect(request):
    if not instagram.configured():
        return Response({"detail": "Instagram is not set up yet. Add INSTAGRAM_APP_ID and INSTAGRAM_APP_SECRET to marketminds.env and restart."}, status=400)
    return Response({"url": instagram.login_url(business_of(request).id)})


@api_view(["GET"])
@permission_classes([AllowAny])  # Meta redirects the browser here without our auth token; the signed state proves the business.
def instagram_callback(request):
    back = settings.PUBLIC_APP_URL.rstrip("/") + "/schedule?"
    if request.GET.get("error"):
        return HttpResponseRedirect(back + urlencode({"instagram_error": "Instagram connection was cancelled."}))
    try:
        business = Business.objects.filter(id=instagram.business_id_from_state(request.GET.get("state"))).first()
        if not business or not request.GET.get("code"):
            raise instagram.InstagramError("Instagram did not send a login code. Press Connect again.")
        fields = instagram.exchange_code(request.GET["code"])
    except instagram.InstagramError as exc:
        return HttpResponseRedirect(back + urlencode({"instagram_error": str(exc)}))
    token = fields.pop("access_token")  # stored encrypted through the model's access_token property
    account, _ = SocialAccount.objects.update_or_create(business=business, platform="Instagram", defaults={
        "connected": True, "status": "", "last_error": "", "token_refreshed_at": None, **fields})
    account.access_token = token
    account.save(update_fields=["access_token_enc"])
    return HttpResponseRedirect(back + urlencode({"instagram": "connected"}))


def content_of(request, content_id):
    return ContentItem.objects.filter(campaign__business=business_of(request), public_id=content_id).first()


def save_image(item, data, ext, ai):
    old = item.image.name if item.image else ""
    item.image.save(f"post.{ext}", ContentFile(data), save=False)
    item.image_ai = ai
    item.save(update_fields=["image", "image_ai"])
    if old:
        item.image.storage.delete(old)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_post_image(request, content_id):
    item = content_of(request, content_id)
    if not item:
        return Response({"detail": "Content not found."}, status=404)
    upload = request.FILES.get("image")
    if not upload or upload.size > post_images.MAX_BYTES:
        return Response({"detail": "Choose a JPG, PNG or WebP image under 8 MB."}, status=400)
    data = upload.read()
    ext = post_images.kind_of(data)
    if not ext:
        return Response({"detail": "Choose a JPG, PNG or WebP image under 8 MB."}, status=400)
    # A branded card drawn over an AI photo keeps its AI label; a fresh upload never claims one.
    keep_ai = item.image_ai and request.data.get("keep_ai_label") == "1"
    save_image(item, data, ext, keep_ai)
    return ok_workspace(item.campaign.business)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_post_image(request, content_id):
    item = content_of(request, content_id)
    if not item:
        return Response({"detail": "Content not found."}, status=404)
    idea = (request.data.get("idea") or "").strip()
    if idea:
        item.image_idea = idea[:300]
        item.save(update_fields=["image_idea"])
    # shortcut: waits on the image AI inside the request (~5-20 s); move to the AI worker queue if it ever runs on a shared server.
    try:
        data, ext = post_images.generate(post_images.prompt_for(item, item.campaign.business), item.campaign.business)
    except post_images.ImageError as exc:
        return Response({"detail": str(exc)}, status=502)
    save_image(item, data, ext, True)
    return ok_workspace(item.campaign.business)


@api_view(["PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def image_key(request):
    """Save (PUT) or remove (DELETE) the owner's Cloudflare key. The token is write-only: responses only say whether one is set."""
    b = business_of(request)
    if request.method == "DELETE":
        b.cloudflare_account_id = b.cloudflare_api_token = ""
    else:
        account = str(request.data.get("account_id", "")).strip()
        token = str(request.data.get("api_token", "")).strip()
        if not re.fullmatch(r"[0-9a-f]{32}", account):
            return Response({"detail": "The account ID is 32 letters and numbers (0-9, a-f). Copy it from Cloudflare > Workers AI > Use REST API."}, status=400)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{20,200}", token):
            return Response({"detail": "That doesn't look like a Cloudflare API token. Create one with Workers AI permission and paste it in full."}, status=400)
        b.cloudflare_account_id, b.cloudflare_api_token = account, token
    b.save(update_fields=["cloudflare_account_id", "cloudflare_api_token"])
    return ok_workspace(b)


@api_view(["GET"])
@permission_classes([AllowAny])  # <img> tags and Instagram can't send our token; the signed name is the permission.
def post_media(request, token):
    try:
        name = post_images.name_from_token(token)
    except signing.BadSignature:
        raise Http404
    item = ContentItem.objects.filter(image=name).first()
    if not item:
        raise Http404
    stem = slugify(item.topic) or "post"
    if request.GET.get("as") == "jpg":
        # Instagram only accepts JPEG: convert PNG/WebP on the way out, keep the stored file as uploaded.
        with item.image.open("rb") as f:
            data = f.read()
        if post_images.kind_of(data) != "jpg":
            data = post_images.as_jpeg(data)
        response = HttpResponse(data, content_type="image/jpeg")
        response["Content-Disposition"] = f'inline; filename="{stem}.jpg"'
        return response
    return FileResponse(item.image.open("rb"), filename=f"{stem}{os.path.splitext(name)[1]}")
