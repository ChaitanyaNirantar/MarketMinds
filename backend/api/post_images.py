"""Post images: owner uploads, AI-generated photos, and signed links to view them.

Images live in private MEDIA_ROOT. The browser (and later Instagram, which must fetch the
image itself) reads them through an unguessable signed link instead of the auth token."""
import base64
import json
import urllib.error
import urllib.request
import uuid

from django.conf import settings
from django.core import signing

SALT = "marketminds.post-image"
MAX_BYTES = 8 * 1024 * 1024
CLOUDFLARE_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"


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


# Tuned on FLUX.2 [klein] 9B across gyms, bakeries, cafes and salons (Dec 2026):
# - say what to show, not "no text": negations get ignored, so ask for plain, unbranded surfaces instead;
# - leave the city out: the model printed "CHAMPAIGN IL" on a shirt;
# - "clean, well-kept" beats "imperfect" (which made spaces look run-down);
# - pin the people count, or it adds extra people (and puts people into product close-ups).
def prompt_for(item, business) -> str:
    return (
        f"Candid smartphone photo for the Instagram feed of a small local {business.industry or 'business'}. "
        f"Scene: {(item.image_idea or item.topic).rstrip('.')}. "
        "Show exactly what the scene describes: include only the people it mentions, and if it mentions no people, show no people. "
        "The space is clean, well-kept and inviting, real rather than staged. Soft natural window light. "
        "Shot on an iPhone at eye level, 26mm lens, gentle depth of field, fine natural grain, true-to-life colors. "
        "Any people look like real everyday customers and staff with natural expressions and real skin texture, wearing plain solid-color clothing. "
        "Vertical 4:5 frame, main subject in the center with calm space in the lower third. "
        "All surfaces, equipment, packaging and clothing are plain and unbranded."
    )


def multipart(fields: dict) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()
    ) + f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def generate(prompt: str, business) -> tuple[bytes, str]:
    """Ask Cloudflare Workers AI (FLUX.2, form fields) for one 1024x1280 (4:5) image with the owner's own key.
    The industry and image idea go to Cloudflare."""
    if not (business.cloudflare_account_id and business.cloudflare_api_token):
        raise ImageError("Add your Cloudflare account ID and API token to make AI photos.")
    body, content_type = multipart({"prompt": prompt, "width": 1024, "height": 1280})
    req = urllib.request.Request(
        CLOUDFLARE_URL.format(account=business.cloudflare_account_id, model=settings.CLOUDFLARE_IMAGE_MODEL),
        data=body, method="POST",
        headers={"Content-Type": content_type, "Authorization": f"Bearer {business.cloudflare_api_token}", "User-Agent": "MarketMinds/0.1"},
    )
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=90) as res:
            data = json.load(res)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:2000].lower()
        if exc.code in (401, 403):
            raise ImageError("Cloudflare rejected your API token. Check that it has Workers AI permission and belongs to this account ID, then save it again.") from exc
        if exc.code == 429 or "allocation" in detail or "neurons" in detail:
            raise ImageError("Today's free Cloudflare image allowance on your account is used up. It resets daily; try again tomorrow.") from exc
        if "nsfw" in detail or "flagged" in detail:
            raise ImageError("Cloudflare declined this image idea. Reword the image idea and try again.") from exc
        raise ImageError(f"Cloudflare could not make the image ({exc.code}). Try again.") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ImageError("Could not reach Cloudflare. Check your internet connection and try again.") from exc
    encoded = (data.get("result") or {}).get("image")
    raw = base64.b64decode(encoded) if encoded else b""
    ext = kind_of(raw)
    if not ext:
        raise ImageError("Cloudflare did not return an image. Reword the image idea and try again.")
    return raw, ext


def public_jpeg_url(item) -> str:
    """An internet-reachable JPEG link for Instagram, which downloads the image itself and accepts only JPEG.
    Goes through PUBLIC_APP_URL (the https tunnel), which forwards /api to Django."""
    base = settings.PUBLIC_APP_URL.rstrip("/")
    if not base.startswith("https://"):
        raise ImageError("Set PUBLIC_APP_URL to your https tunnel address so Instagram can download the image, then restart.")
    return f"{base}{signed_url(item)}?as=jpg"  # not ?format=: DRF reads that as its own response-format switch


def as_jpeg(data: bytes) -> bytes:
    """Convert PNG/WebP bytes to JPEG (transparent areas become white)."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(data)) as img:
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[-1])
            img = background
        else:
            img = img.convert("RGB")
        out = io.BytesIO()
        img.save(out, "JPEG", quality=92)
        return out.getvalue()
