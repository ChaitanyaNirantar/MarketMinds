from django.contrib import admin
from django.urls import include, path, re_path
from django.conf import settings
from django.http import HttpResponse, HttpResponseNotFound


def spa(request):
    index = settings.BASE_DIR.parent / "dist" / "index.html"
    if not index.is_file():
        return HttpResponseNotFound("Run npm run build, or use the Vite development server on port 5173.")
    response = HttpResponse(index.read_text(encoding="utf-8"))
    response["Cache-Control"] = "no-cache"
    return response

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("", include("web.urls")),
    # Keep API, reports, admin and missing assets as real 404s.
    re_path(r"^(?:login|dashboard|business|knowledge|goals|campaigns|schedule|settings|analytics|results|content|strategy|recommendation)(?:/.*)?$", spa),
]
