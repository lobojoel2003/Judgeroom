from django.urls import path

from . import views

app_name = "judging"

urlpatterns = [
    path("judge/", views.judge_home, name="home"),
    path("judge/find/", views.find_board, name="find"),
    path("judge/score/<str:code>/", views.score, name="score"),
    path("judge/api/scores/", views.api_score, name="api-score"),
    path("p/<str:code>/", views.board, name="board"),
    path("manage/judges/", views.judges, name="judges"),
    path("manage/judges/import/", views.import_judges, name="import"),
    path("manage/judges/<int:pk>/", views.judge_detail, name="judge"),
    path("manage/judges/<int:pk>/assign/", views.assign, name="assign"),
    path("manage/judges/<int:pk>/unassign/<int:assignment_id>/", views.unassign, name="unassign"),
    path("manage/judges/<int:pk>/link/", views.send_link, name="send-link"),
    path("manage/judges/<int:pk>/remove/", views.remove_judge, name="remove"),
    path("manage/assignments/", views.assignments, name="assignments"),
    path("manage/assignments/auto/", views.auto_assign_view, name="auto-assign"),
    path("manage/assignments/clear/", views.clear_assignments, name="clear-assignments"),
    path("manage/labels.pdf", views.labels, name="labels"),
    path("manage/rubric/", views.rubric, name="rubric"),
]
