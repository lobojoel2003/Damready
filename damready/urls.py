from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

admin.site.site_header = "Damready administration"
admin.site.site_title = "Damready admin"

urlpatterns = [
    path("", include("damready.core.urls")),
    path("dams/", include("damready.dams.urls")),
    path("plans/", include("damready.plans.urls")),
    path("plans/", include("damready.inundation.urls")),
    path("plans/", include("damready.upkeep.urls")),
    path("plans/", include("damready.documents.urls")),
    path("confirm/", include("damready.upkeep.public_urls")),
    path("accounts/login/", auth_views.LoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "accounts/password-change/",
        auth_views.PasswordChangeView.as_view(success_url="/"),
        name="password_change",
    ),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
