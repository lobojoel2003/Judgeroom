from django.contrib import admin
from django.urls import include, path

from judgeroom.fairs import views as fair_views

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("healthz", views.healthz, name="healthz"),
    path("sw.js", views.service_worker, name="service-worker"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("offline/", views.offline, name="offline"),
    path("about/", views.about, name="about"),
    path("accounts/", include("judgeroom.accounts.urls")),
    path("admin/", admin.site.urls),
    path("fairs/new/", fair_views.create_fair, name="fair-create"),
    path("f/<slug:slug>/", include("judgeroom.fairs.urls")),
    path("f/<slug:slug>/", include("judgeroom.projects.urls")),
    path("f/<slug:slug>/", include("judgeroom.safety.urls")),
    path("f/<slug:slug>/", include("judgeroom.judging.urls")),
    path("f/<slug:slug>/", include("judgeroom.awards.urls")),
]

admin.site.site_header = "Judgeroom administration"
admin.site.site_title = "Judgeroom"
handler404 = "judgeroom.views.not_found"
