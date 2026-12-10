from django.urls import path

from . import views

app_name = "projects"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("my/", views.mine, name="mine"),
    path("projects/<int:pk>/", views.detail, name="detail"),
    path("projects/<int:pk>/basics/", views.edit_basics, name="basics"),
    path("projects/<int:pk>/safety/", views.safety_questions, name="safety"),
    path("projects/<int:pk>/safety/preview/", views.safety_preview, name="safety-preview"),
    path("projects/<int:pk>/submit/", views.submit, name="submit"),
    path("projects/<int:pk>/withdraw/", views.withdraw, name="withdraw"),
]
