"""One-click Instagram connect for Business/Creator accounts.

Newer Meta apps only offer "Unified login" (Facebook Login for Business with a config_id);
the old Instagram Login dialog rejects them with "Invalid platform app". When
INSTAGRAM_CONFIG_ID is set we use Unified login, otherwise the older Instagram Login.

Flow: POST /api/instagram/connect returns Meta's login URL (state is signed with the
business id) -> the owner approves on instagram.com -> Meta redirects to
/api/instagram/callback -> we swap the code for a 60-day token and save it."""
import json
import logging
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
FB_VERSION = "v24.0"
FB_DIALOG = f"https://www.facebook.com/{FB_VERSION}/dialog/oauth"
FB_GRAPH = f"https://graph.facebook.com/{FB_VERSION}"
log = logging.getLogger(__name__)
STATE_SALT = "marketminds.instagram.connect"
STATE_MAX_AGE = 600  # seconds the owner has to finish logging in


class InstagramError(Exception):
    pass


def redirect_uri():
    return settings.PUBLIC_APP_URL.rstrip("/") + "/api/instagram/callback"


def configured():
    return bool(settings.INSTAGRAM_APP_ID and settings.INSTAGRAM_APP_SECRET)


def unified():
    return bool(settings.INSTAGRAM_CONFIG_ID)


def login_url(business_id):
    state = signing.dumps({"b": business_id}, salt=STATE_SALT)
    if unified():  # permissions come from the configuration, so no scope here
        return FB_DIALOG + "?" + urlencode({
            "client_id": settings.INSTAGRAM_APP_ID, "redirect_uri": redirect_uri(), "response_type": "code",
            "config_id": settings.INSTAGRAM_CONFIG_ID, "override_default_response_type": "true", "state": state})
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
            message = body.get("error_message") or (body.get("error") or {}).get("message") or ""
        except (ValueError, AttributeError):
            message = ""
        log.warning("Meta refused %s (HTTP %s): %s", url.split("?")[0], exc.code, message or "no message")  # no query: it holds tokens
        raise InstagramError(f"Instagram refused the connection{': ' + message if message else ''}.") from None
    except (URLError, TimeoutError, ValueError, OSError):
        raise InstagramError("Could not reach Instagram. Check the internet connection and retry.") from None


def exchange_code(code):
    """Code -> short token -> 60-day token -> profile. Returns fields for SocialAccount."""
    if unified():
        return _exchange_unified(code)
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


def _exchange_unified(code):
    """Unified login: code -> token -> the Instagram account the owner picked in Meta's dialog."""
    got = _call(f"{FB_GRAPH}/oauth/access_token?" + urlencode({
        "client_id": settings.INSTAGRAM_APP_ID, "client_secret": settings.INSTAGRAM_APP_SECRET,
        "redirect_uri": redirect_uri(), "code": code.removesuffix("#_")}))
    token = got.get("access_token")
    if not token:
        raise InstagramError("Instagram did not return an access token.")
    accounts = _call(f"{FB_GRAPH}/me/assigned_instagram_accounts?" + urlencode(
        {"fields": "id,username", "access_token": token})).get("data") or []
    if not accounts:  # accounts shared through a Facebook Page instead
        pages = _call(f"{FB_GRAPH}/me/accounts?" + urlencode(
            {"fields": "instagram_business_account{id,username}", "access_token": token})).get("data") or []
        accounts = [p["instagram_business_account"] for p in pages if p.get("instagram_business_account")]
    if not accounts:
        raise InstagramError("No Instagram professional account was shared. Press Connect again and tick your Instagram account.")
    # shortcut: takes the first account shared; add a picker if owners run several Instagram accounts.
    expires = int(got.get("expires_in") or 0)  # 0 or missing means the token does not expire
    return {"external_id": str(accounts[0]["id"]), "username": accounts[0].get("username", ""), "access_token": token,
            "token_expires_at": timezone.now() + timedelta(seconds=expires) if expires else None}
