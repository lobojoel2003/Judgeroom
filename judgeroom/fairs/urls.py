from django.urls import path

from . import views

app_name = "fairs"

urlpatterns = [
    path("", views.fair_detail, name="detail"),
    path("manage/", views.dashboard, name="dashboard"),
    path("manage/settings/", views.fair_settings, name="settings"),
    path("manage/categories/", views.categories, name="categories"),
    path("manage/team/", views.team, name="team"),
    path("manage/team/<int:role_id>/remove/", views.team_remove, name="team-remove"),
]
