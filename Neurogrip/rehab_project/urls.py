from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),  # Django's built-in admin (superusers)
    path("", include("accounts.urls")),
    path("", include("therapy.urls")),
    path("", include("devices.web_urls")),
    path("api/", include("devices.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # only active when DEBUG=1
