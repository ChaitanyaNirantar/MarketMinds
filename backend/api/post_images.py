"""Post images: owner uploads, Gemini-generated photos, and signed links to view them.

Images live in private MEDIA_ROOT. The browser (and later Instagram, which must fetch the
image itself) reads them through an unguessable signed link instead of the auth token."""
import base64
import json
import urllib.error
import urllib.request

from django.conf import settings
from django.core import signing

SALT = "marketminds.post-image"
MAX_BYTES = 8 * 1024 * 1024
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class ImageError(Exception):
    pass


def kind_of(data: bytes):
    """Return the file extension for JPEG/PNG/WebP bytes, else None. Checks content, not the filename."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


# shortcut: links never expire (they only change when the image is replaced); add max_age once links leave the owner's browser.
def signed_url(item) -> str:
    return "/api/media/" + signing.dumps(item.image.name, salt=SALT) if item.image else ""


def name_from_token(token: str) -> str:
    return signing.loads(token, salt=SALT)


def prompt_for(item, business) -> str:
    where = f" in {business.location}" if business.location else ""
    return (
        f"A realistic, candid photograph for an Instagram post by a small {business.industry or 'local'} business{where}. "
        f"Scene: {item.image_idea or item.topic}. "
        "Natural light, shot on a good phone camera, authentic everyday moment, real textures, not glossy stock photography. "
        "Vertical 4:5 framing with the subject centered and some calm space at the bottom. "
        "No text, letters, signs, logos, watermarks or brand names anywhere in the image."
    )


def generate(prompt: str) -> tuple[bytes, str]:
    """Ask Gemini for one 4:5 image. Business name/industry/location and the image idea are sent to Google."""
    if not settings.GEMINI_API_KEY:
        raise ImageError("AI images are not set up yet. Add GEMINI_API_KEY to marketminds.env and restart.")
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "4:5"}},
    }).encode()
    req = urllib.request.Request(
        GEMINI_URL.format(model=settings.GEMINI_IMAGE_MODEL), data=body, method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": settings.GEMINI_API_KEY, "User-Agent": "MarketMinds/0.1"},
    )
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=90) as res:
            data = json.load(res)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:2000]
        if exc.code in (401, 403) or "API_KEY_INVALID" in detail:
            raise ImageError("Gemini rejected the API key. Check GEMINI_API_KEY in marketminds.env.") from exc
        if exc.code == 429 and "limit: 0" in detail:
            raise ImageError("Your Gemini key's free tier does not include image generation. Turn on billing for it in Google AI Studio, then try again.") from exc
        if exc.code == 429:
            raise ImageError("Gemini's image quota is used up for now. Wait a bit, or enable billing in Google AI Studio.") from exc
        raise ImageError(f"Gemini could not make the image ({exc.code}). Try again.") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ImageError("Could not reach Gemini. Check your internet connection and try again.") from exc
    for cand in data.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                ext = kind_of(raw)
                if ext:
                    return raw, ext
    raise ImageError("Gemini declined this image idea. Reword the image idea and try again.")
