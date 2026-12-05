
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)

from banking import auth_views
from banking import health

urlpatterns = [
    path("health/", health.health, name="health"),
    path("ready/", health.readiness, name="readiness"),
    path("auth/register/", auth_views.register_customer, name="register"),
    path("auth/login/", auth_views.login, name="login"),
    path("admin/", admin.site.urls),
    path("api-auth/", include("rest_framework.urls")),
    path("api/", include("banking.urls")),
    path("api/ai/", include("ai.urls")),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    path("api/voice/", include("voice_assistant.urls")),
]
