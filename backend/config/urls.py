from django.contrib import admin
from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path, re_path


def spa(request):
    index = settings.BASE_DIR.parent / "dist" / "index.html"
    if not index.is_file():
        return HttpResponse("React build missing. Use npm run dev locally or npm run build for deployment.", status=404, content_type="text/plain")
    response = HttpResponse(index.read_bytes(), content_type="text/html")
    response["Cache-Control"] = "no-cache"
    return response

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("", include("web.urls")),
    # Keep Django pages first. Never return the SPA for API/static/private paths.
    re_path(r"^(?!(?:api|admin|static|assets|accounts|reports|private_uploads|media)(?:/|$)).*$", spa),
]
