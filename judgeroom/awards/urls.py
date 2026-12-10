from django.urls import path

from . import views

app_name = "awards"

urlpatterns = [
    path("winners/", views.winners, name="winners"),
    path("manage/results/", views.results_view, name="results"),
    path("manage/results/suggest/", views.suggest, name="suggest"),
    path("manage/results/<int:project_id>/", views.update_project, name="update"),
    path("manage/awards/<int:award_id>/delete/", views.delete_award, name="delete"),
    path("manage/slides/", views.slides, name="slides"),
    path("manage/slides.pdf", views.slides_pdf_view, name="slides-pdf"),
    path("manage/export/", views.export_index, name="exports"),
    path("manage/export/handoff.json", views.export_handoff_json, name="handoff-json"),
    path("manage/export/<str:kind>.csv", views.export_csv, name="csv"),
    path("manage/import/", views.import_view, name="import"),
]
