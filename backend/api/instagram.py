"""Instagram API with Instagram Login: one-click connect for Business/Creator accounts.

Flow: POST /api/instagram/connect returns Meta's login URL (state is signed with the
business id) -> the owner approves on instagram.com -> Meta redirects to
/api/instagram/callback -> we swap the code for a 60-day token and save it."""
import json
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


class InstagramError(Exception):
    pass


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
            message = json.loads(exc.read(64 * 1024)).get("error_message") or ""
        except (ValueError, AttributeError):
            message = ""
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
