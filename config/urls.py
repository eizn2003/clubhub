from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "favicon.ico",
        RedirectView.as_view(url=settings.STATIC_URL + "favicon.ico", permanent=True),
    ),
    path("", include("clubs.urls")),
]

# The dev server only serves /static/ when DEBUG is on. This keeps the stylesheet and fonts
# working when DEBUG is off (local demos, simple hosts) without adding a dependency.
# For a high-traffic production site, serve /static/ from the web server or a CDN instead.
if not settings.DEBUG:
    urlpatterns += [re_path(r"^static/(?P<path>.*)$", serve, {"document_root": settings.BASE_DIR / "static"})]
