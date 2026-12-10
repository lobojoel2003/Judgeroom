from django.urls import path

from . import views

app_name = "safety"

urlpatterns = [
    path("safety/", views.queue, name="queue"),
    path("safety/<int:pk>/", views.review, name="review"),
    path("safety/<int:pk>/forms/<int:form_id>/", views.review_form, name="review-form"),
    path("safety/<int:pk>/decision/", views.decision, name="decision"),
    path("forms/<int:form_id>/upload/", views.upload, name="upload"),
    path("forms/<int:form_id>/file/", views.download, name="download"),
]
