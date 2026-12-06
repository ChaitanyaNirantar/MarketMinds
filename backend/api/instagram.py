"""Instagram API with Instagram Login: one-click connect for Business/Creator accounts,
then publishing posts and reading their numbers.

Flow: POST /api/instagram/connect returns Meta's login URL (state is signed with the
business id) -> the owner approves on instagram.com -> Meta redirects to
/api/instagram/callback -> we swap the code for a 60-day token and save it (encrypted).
Publishing is Instagram's two steps: create a media container from a public image URL,
wait until Instagram has processed it, then publish it."""
import json
import time
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from django.conf import settings
from django.core import signing
from django.utils import timezone

AUTHORIZE_URL = "https://www.instagram.com/oauth/authorize"
TOKEN_URL = "https://api.instagram.com/oauth/access_token"
GRAPH = "https://graph.instagram.com"
SCOPES = "instagram_business_basic,instagram_business_content_publish,instagram_business_manage_insights"
STATE_SALT = "marketminds.instagram.connect"
STATE_MAX_AGE = 600  # seconds the owner has to finish logging in


MEDIA_INSIGHTS = ["views", "reach", "likes", "comments", "saved", "shares"]
CAPTION_LIMIT = 2200  # Instagram's caption length limit
HASHTAG_LIMIT = 30  # Instagram rejects captions with more hashtags than this
REFRESH_WHEN_LEFT = timedelta(days=7)
MIN_TOKEN_AGE = timedelta(hours=24)  # Instagram refuses to refresh a token younger than this
POLL_SECONDS = 2.0  # wait between checks while Instagram processes an image
POLL_ATTEMPTS = 15


class InstagramError(Exception):
    """A failed Instagram call. ``auth`` means the token is no longer valid and the owner must reconnect."""

    def __init__(self, message, auth=False):
        super().__init__(message)
        self.auth = auth


def redirect_uri():
    return settings.PUBLIC_APP_URL.rstrip("/") + "/api/instagram/callback"


def configured():
    return bool(settings.INSTAGRAM_APP_ID and settings.INSTAGRAM_APP_SECRET)


def login_url(business_id):
    state = signing.dumps({"b": business_id}, salt=STATE_SALT)
    return AUTHORIZE_URL + "?" + urlencode({
        "client_id": settings.INSTAGRAM_APP_ID, "redirect_uri": redirect_uri(),
        "response_type": "code", "scope": SCOPES, "state": state})


def business_id_from_state(state):
    try:
        return signing.loads(state or "", salt=STATE_SALT, max_age=STATE_MAX_AGE)["b"]
    except (signing.BadSignature, KeyError, TypeError):
        raise InstagramError("The Instagram login link expired or was changed. Press Connect again.") from None


def _call(url, form=None):
    req = Request(url, data=urlencode(form).encode() if form else None,
                  headers={"User-Agent": "MarketMinds/0.1"})  # Meta's edge rejects the default Python-urllib agent
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=20) as response:
            return json.loads(response.read(256 * 1024))
    except HTTPError as exc:
        try:
            body = json.loads(exc.read(64 * 1024))
        except (ValueError, AttributeError):
            body = {}
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            # Graph API errors: {"error": {"message", "code", "error_subcode", "error_user_msg"}}.
            # Code 190 = invalid or expired token; the owner has to connect again.
            message = error.get("error_user_msg") or error.get("message") or ""
            auth = error.get("code") == 190
            raise InstagramError(f"Instagram said: {message}" if message else "Instagram refused the request.", auth=auth) from None
        message = body.get("error_message", "") if isinstance(body, dict) else ""
        raise InstagramError(f"Instagram refused the connection{': ' + message if message else ''}.") from None
    except (URLError, TimeoutError, ValueError, OSError):
        raise InstagramError("Could not reach Instagram. Check the internet connection and retry.") from None


def exchange_code(code):
    """Code -> short token -> 60-day token -> profile. Returns fields for SocialAccount."""
    short = _call(TOKEN_URL, {
        "client_id": settings.INSTAGRAM_APP_ID, "client_secret": settings.INSTAGRAM_APP_SECRET,
        "grant_type": "authorization_code", "redirect_uri": redirect_uri(),
        "code": code.removesuffix("#_")})
    short = (short.get("data") or [short])[0]  # Meta has returned both shapes
    if not short.get("access_token"):
        raise InstagramError("Instagram did not return an access token.")
    long = _call(f"{GRAPH}/access_token?" + urlencode({
        "grant_type": "ig_exchange_token", "client_secret": settings.INSTAGRAM_APP_SECRET,
        "access_token": short["access_token"]}))
    token = long.get("access_token")
    if not token:
        raise InstagramError("Instagram did not return a long-lived token.")
    me = _call(f"{GRAPH}/me?" + urlencode({"fields": "user_id,username", "access_token": token}))
    return {"external_id": str(me.get("user_id") or short.get("user_id") or ""),
            "username": me.get("username", ""), "access_token": token,
            "token_expires_at": timezone.now() + timedelta(seconds=int(long.get("expires_in") or 5184000))}


# --- Publishing and insights ------------------------------------------------


def compose_caption(item) -> str:
    """The caption exactly as the owner's Copy caption button builds it: caption, then hashtags not already in it."""
    caption = (item.caption or item.topic or "").strip()
    tags = [t for t in (item.hashtags or []) if t and t not in caption]
    text = f"{caption}\n\n{' '.join(tags)}" if tags else caption
    if len(text) > CAPTION_LIMIT:
        raise InstagramError(f"The caption is {len(text)} characters; Instagram allows {CAPTION_LIMIT}. Shorten it, then retry.")
    if sum(1 for word in text.split() if word.startswith("#")) > HASHTAG_LIMIT:
        raise InstagramError(f"Instagram allows at most {HASHTAG_LIMIT} hashtags. Remove some, then retry.")
    return text


def refresh_if_needed(account) -> bool:
    """Renew the 60-day token during its last week. Returns True if it was renewed."""
    if not account.token_expires_at:
        return False
    now = timezone.now()
    if account.token_expires_at - now > REFRESH_WHEN_LEFT:
        return False
    issued = account.token_refreshed_at or (account.token_expires_at - timedelta(days=60))
    if now - issued < MIN_TOKEN_AGE:
        return False
    res = _call(f"{GRAPH}/refresh_access_token?" + urlencode({"grant_type": "ig_refresh_token", "access_token": account.access_token}))
    if not res.get("access_token"):
        raise InstagramError("Instagram did not renew the access token. Connect Instagram again.", auth=True)
    account.access_token = res["access_token"]
    account.token_expires_at = now + timedelta(seconds=int(res.get("expires_in") or 5184000))
    account.token_refreshed_at = now
    account.save(update_fields=["access_token_enc", "token_expires_at", "token_refreshed_at"])
    return True


def publish_image(account, image_url: str, caption: str) -> tuple[str, str]:
    """Publish one image post. Returns (media id, permalink)."""
    token = account.access_token
    if not token or not account.external_id:
        raise InstagramError("Instagram is not connected. Connect it on the Schedule page.", auth=True)
    container = _call(f"{GRAPH}/{account.external_id}/media",
                      {"image_url": image_url, "caption": caption, "access_token": token})
    container_id = container.get("id")
    if not container_id:
        raise InstagramError("Instagram did not accept the image.")
    _wait_until_ready(container_id, token)
    published = _call(f"{GRAPH}/{account.external_id}/media_publish", {"creation_id": container_id, "access_token": token})
    media_id = published.get("id")
    if not media_id:
        raise InstagramError("Instagram did not return the new post's ID.")
    try:
        permalink = _call(f"{GRAPH}/{media_id}?" + urlencode({"fields": "permalink", "access_token": token})).get("permalink", "")
    except InstagramError:
        permalink = ""  # the post is live; a missing link is not worth failing over
    return str(media_id), permalink


def _wait_until_ready(container_id: str, token: str):
    for _ in range(POLL_ATTEMPTS):
        status = _call(f"{GRAPH}/{container_id}?" + urlencode({"fields": "status_code,status", "access_token": token}))
        code = status.get("status_code")
        if code in (None, "FINISHED", "PUBLISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise InstagramError(
                "Instagram could not use the image. It needs a JPEG under 8 MB with a shape between 4:5 (portrait) "
                "and 1.91:1 (landscape), and PUBLIC_APP_URL must be reachable from the internet."
            )
        time.sleep(POLL_SECONDS)
    raise InstagramError("Instagram is still processing the image. Retry in a minute.")


def media_insights(account, media_id: str) -> dict[str, int]:
    """Views, reach, likes, comments, saves and shares for one post. Metrics Instagram rejects are skipped."""
    token = account.access_token

    def ask(metrics):
        body = _call(f"{GRAPH}/{media_id}/insights?" + urlencode({"metric": ",".join(metrics), "access_token": token}))
        values = {}
        for row in body.get("data", []):
            points = row.get("values") or []
            value = points[0].get("value") if points else (row.get("total_value") or {}).get("value", 0)
            values[row.get("name", "")] = value if isinstance(value, int) else 0
        return values

    try:
        return ask(MEDIA_INSIGHTS)
    except InstagramError as exc:
        if exc.auth:
            raise
    values = {}
    for metric in MEDIA_INSIGHTS:  # one metric was rejected (e.g. not available for this media type): ask singly
        try:
            values.update(ask([metric]))
        except InstagramError as exc:
            if exc.auth:
                raise
    return values
