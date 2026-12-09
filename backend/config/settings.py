import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1").lower() in {"1", "true", "yes"}
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DJANGO_DEBUG=0.")
    SECRET_KEY = "dev-only-marketminds-not-for-production"
if not DEBUG and (len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith(("dev-only", "django-insecure-"))):
    raise ImproperlyConfigured("Use a random DJANGO_SECRET_KEY of at least 50 characters in production.")
ALLOWED_HOSTS = [v.strip() for v in os.environ.get("DJANGO_ALLOWED_HOSTS", os.environ.get("ALLOWED_HOSTS", "127.0.0.1,localhost")).split(",") if v.strip()]
CSRF_TRUSTED_ORIGINS = [v.strip() for v in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", os.environ.get("CSRF_TRUSTED_ORIGINS", "")).split(",") if v.strip()]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 3600 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
# Enable only behind a trusted proxy that overwrites this header.
if os.environ.get("DJANGO_TRUST_PROXY", "0") == "1" or (not DEBUG and os.environ.get("RENDER_EXTERNAL_HOSTNAME")):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
DEMO_RESET_ENABLED = DEBUG and os.environ.get("MARKETMINDS_DEMO_RESET", "0") == "1"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "api",
    "web",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "America/Chicago"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_ROOT = BASE_DIR.parent / "dist"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Server-rendered pages (the "web" app) use Django's session login; the React app uses API tokens.
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/reports/"
LOGOUT_REDIRECT_URL = "/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:4173",
    "http://localhost:4173",
]
CORS_ALLOW_CREDENTIALS = True
if not DEBUG:
    CORS_ALLOWED_ORIGINS = []
    CORS_ALLOW_CREDENTIALS = False

REST_FRAMEWORK = {
    "DEFAULT_THROTTLE_RATES": {"login": "10/min", "signup": "5/hour", "ai": "1000/hour" if DEBUG else "20/hour"},
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}

# Local inference and private uploads. Never serve this directory as public MEDIA_URL.
MEDIA_ROOT = Path(os.environ.get("MARKETMINDS_MEDIA_ROOT", BASE_DIR / "private_uploads"))
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "embeddinggemma")
EMBED_PROVIDER = os.environ.get("EMBED_PROVIDER", "ollama").strip().lower()
CLOUDFLARE_EMBED_MODEL = os.environ.get("CLOUDFLARE_EMBED_MODEL", "@cf/baai/bge-base-en-v1.5")
CLOUDFLARE_ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
CLOUDFLARE_API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "")
EMBED_MODEL = CLOUDFLARE_EMBED_MODEL if EMBED_PROVIDER == "cloudflare" else OLLAMA_EMBED_MODEL
OLLAMA_CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen3:4b")
AI_TIMEOUT_SECONDS = int(os.environ.get("AI_TIMEOUT_SECONDS", "120"))
# Text generation provider: "ollama" (local, default) or "groq" (hosted; retrieved
# document passages and business context are sent to Groq). With Cloudflare
# embeddings, document chunks and search queries also leave the machine.
AI_CHAT_PROVIDER = os.environ.get("AI_CHAT_PROVIDER", "ollama").strip().lower()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_CHAT_MODEL = os.environ.get("GROQ_CHAT_MODEL", "openai/gpt-oss-120b")
# Instagram API with Instagram Login (Meta app > Instagram > API setup with Instagram login).
INSTAGRAM_APP_ID = os.environ.get("INSTAGRAM_APP_ID", "")
INSTAGRAM_APP_SECRET = os.environ.get("INSTAGRAM_APP_SECRET", "")
INSTAGRAM_CONFIG_ID = os.environ.get("INSTAGRAM_CONFIG_ID", "")  # newer apps: Instagram > API setup with Unified login
# Address owners open the app at. Meta requires https, so use a tunnel (e.g. ngrok) URL in development.
PUBLIC_APP_URL = os.environ.get("PUBLIC_APP_URL", "http://localhost:5173")
# Post photos: Cloudflare Workers AI. Each owner enters their own account ID and API token in the app
# (stored on their Business); the image idea and business industry go to Cloudflare.
# FLUX.2 [klein] 9B won a side-by-side test (most phone-like, correct poses, native 4:5, ~10 s).
# Any FLUX.2 model works (same form-field API); flux-1-schnell does not. Use is under Black Forest Labs'
# terms via Cloudflare (https://bfl.ai/legal/terms-of-service): check them before a commercial launch.
CLOUDFLARE_IMAGE_MODEL = os.environ.get("CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-9b")
DATA_UPLOAD_MAX_MEMORY_SIZE = 11 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700
DATABASES["default"]["OPTIONS"] = {"timeout": 20}
if os.environ.get("MARKETMINDS_DATABASE"):
    DATABASES["default"]["NAME"] = os.environ["MARKETMINDS_DATABASE"]

# App messages (Groq token usage, Meta refusals) go to the server and worker logs.
LOGGING = {"version": 1, "disable_existing_loggers": False,
           "handlers": {"console": {"class": "logging.StreamHandler"}},
           "loggers": {"api": {"handlers": ["console"], "level": "INFO"},
                       "django": {"handlers": ["console"], "level": "WARNING"}}}
