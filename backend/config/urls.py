from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.db import connection

def live(request):
    return JsonResponse({"status": "ok"})

def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ready"})
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)

urlpatterns = [path("api/v1/", include("marketplace.urls")), path("api/v1/", include("orders.urls")), path("api/v1/", include("delivery.urls")), path("api/v1/", include("finance.urls")), path("admin/", admin.site.urls), path("health/live/", live), path("health/ready/", ready)]

from django.conf import settings
urlpatterns.insert(0,path('api/v1/',include('extended.urls')))
from django.conf.urls.static import static
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns.insert(0,path('api/v1/',include('experience.urls')))
