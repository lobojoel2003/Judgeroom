import datetime as dt
import json
import uuid

import pytest
from django.urls import reverse
from django.utils import timezone

from judgeroom.judging.models import Score
from judgeroom.judging.views import parse_code
from judgeroom.projects.models import Project

APPROVED = Project.Status.APPROVED


@pytest.fixture
def setup(fair, make_project, make_judge, assign, schools):
    project = make_project(status=APPROVED, school="oak")
    judge = make_judge(categories=["CHEM"])
    assign(judge, project)
    criteria = list(fair.rubrics.get().criteria.all())
    return project, judge, criteria


def api(client, fair, payload):
    return client.post(
        reverse("judging:api-score", args=[fair.slug]),
        data=json.dumps(payload),
        content_type="application/json",
    )


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("CHEM-007", ("CHEM", 7)),
        ("chem 7", ("CHEM", 7)),
        ("CHEM7", ("CHEM", 7)),
        ("007", ("", 7)),
        (" P-12 ", ("P", 12)),
        ("nope", None),
        ("", None),
    ],
)
def test_parse_code(code, expected):
    assert parse_code(code) == expected


def test_qr_board_sends_judges_to_scoring(client, fair, setup):
    project, judge, _ = setup
    client.force_login(judge.user)
    response = client.get(reverse("judging:board", args=[fair.slug, project.code]))
    assert response.status_code == 302
    assert response.url == reverse("judging:score", args=[fair.slug, project.code])
    # Lowercase or unpadded codes are normalized.
    response = client.get(reverse("judging:board", args=[fair.slug, project.code.lower()]))
    assert response.url == reverse("judging:board", args=[fair.slug, project.code])


def test_public_board_page_hides_students(client, fair, setup):
    project, _, _ = setup
    response = client.get(reverse("judging:board", args=[fair.slug, project.code]))
    assert response.status_code == 200
    assert project.title.encode() in response.content
    assert b"Okafor" not in response.content


def test_score_form_saves(client, fair, setup):
    project, judge, criteria = setup
    client.force_login(judge.user)
    url = reverse("judging:score", args=[fair.slug, project.code])
    assert client.get(url).status_code == 200
    data = {f"c-{c.pk}": c.max_points - 1 for c in criteria}
    data["comments"] = "Lovely work"
    response = client.post(url, data)
    assert response.status_code == 302
    score = Score.objects.get(judge=judge, project=project)
    assert score.total == sum(c.max_points - 1 for c in criteria)
    assert score.max_total == 100
    assert score.comments == "Lovely work"


def test_score_form_rejects_out_of_range(client, fair, setup):
    project, judge, criteria = setup
    client.force_login(judge.user)
    data = {f"c-{c.pk}": c.max_points + 1 for c in criteria}
    response = client.post(reverse("judging:score", args=[fair.slug, project.code]), data)
    assert response.status_code == 200
    assert b"score between 0 and" in response.content
    assert not Score.objects.exists()


def test_conflicted_judge_is_blocked(client, fair, make_project, make_judge, assign, schools):
    project = make_project(status=APPROVED, school="lincoln")
    judge = make_judge(school=schools["lincoln"])
    assign(judge, project)
    client.force_login(judge.user)
    response = client.get(reverse("judging:score", args=[fair.slug, project.code]))
    assert response.status_code == 403
    assert b"own school" in response.content


def test_unassigned_and_closed_judging(client, fair, setup, make_project):
    project, judge, criteria = setup
    other = make_project(status=APPROVED, school="oak", title="Other")
    client.force_login(judge.user)
    assert client.get(reverse("judging:score", args=[fair.slug, other.code])).status_code == 403
    fair.allow_unassigned_scoring = True
    fair.save()
    assert client.get(reverse("judging:score", args=[fair.slug, other.code])).status_code == 200
    fair.judging_open = False
    fair.save()
    response = api(client, fair, {"project": project.code, "points": {c.pk: 1 for c in criteria}})
    assert response.status_code == 422
    assert response.json()["retry"] is False


def test_offline_sync_is_idempotent_and_ignores_stale_copies(client, fair, setup):
    project, judge, criteria = setup
    client.force_login(judge.user)
    first_id = str(uuid.uuid4())
    newer = timezone.now()
    payload = {
        "project": project.code,
        "client_id": first_id,
        "saved_at": newer.isoformat(),
        "points": {str(c.pk): 5 for c in criteria},
        "comments": "From the gym",
    }
    response = api(client, fair, payload)
    assert response.status_code == 200
    assert response.json()["status"] == "saved"
    # The same submission retried after a dropped connection.
    response = api(client, fair, payload)
    assert response.json()["status"] == "duplicate"
    assert Score.objects.count() == 1
    # An older copy from another queue arrives late and is ignored.
    stale = dict(payload, client_id=str(uuid.uuid4()), points={str(c.pk): 0 for c in criteria})
    stale["saved_at"] = (newer - dt.timedelta(minutes=5)).isoformat()
    assert api(client, fair, stale).json()["status"] == "stale"
    assert Score.objects.get().total == 5 * len(criteria)


def test_api_validation(client, fair, setup, make_user):
    project, judge, _criteria = setup
    client.force_login(judge.user)
    bad = client.post(
        reverse("judging:api-score", args=[fair.slug]), data="nope", content_type="text/plain"
    )
    assert bad.status_code == 400
    assert api(client, fair, {"project": "ZZZ-999", "points": {}}).status_code == 404
    missing = api(client, fair, {"project": project.code, "points": {}})
    assert missing.status_code == 422
    client.force_login(make_user())
    assert api(client, fair, {"project": project.code, "points": {}}).status_code == 403


def test_judge_home_and_find(client, fair, setup):
    project, judge, _ = setup
    client.force_login(judge.user)
    response = client.get(reverse("judging:home", args=[fair.slug]))
    assert response.status_code == 200
    assert project.code.encode() in response.content
    found = client.get(reverse("judging:find", args=[fair.slug]), {"code": project.code.lower()})
    assert found.url == reverse("judging:score", args=[fair.slug, project.code])
    missing = client.get(reverse("judging:find", args=[fair.slug]), {"code": "XYZ-404"})
    assert missing.url == reverse("judging:home", args=[fair.slug])


def test_director_manages_judges(client, fair, director, make_project, schools):
    project = make_project(status=APPROVED, school="oak")
    client.force_login(director)
    response = client.post(
        reverse("judging:judges", args=[fair.slug]),
        {
            "first_name": "Ana",
            "last_name": "Ruiz",
            "email": "ana@example.org",
            "organization": "University",
            "school_name": "Lincoln High",
            "school_city": "Riverside",
            "categories": [fair.categories.get(code="CHEM").pk],
            "send_invite": "on",
        },
    )
    assert response.status_code == 302
    judge = fair.judges.get(user__email="ana@example.org")
    assert judge.school == schools["lincoln"]
    from django.core import mail

    assert "link" in mail.outbox[0].body
    detail = client.get(reverse("judging:judge", args=[fair.slug, judge.pk]))
    assert detail.status_code == 200
    client.post(reverse("judging:assign", args=[fair.slug, judge.pk]), {"project": project.pk})
    assert judge.assignments.count() == 1


def test_director_cannot_assign_conflicted(
    client, fair, director, make_project, make_judge, schools
):
    project = make_project(status=APPROVED, school="lincoln")
    judge = make_judge(school=schools["lincoln"])
    client.force_login(director)
    client.post(reverse("judging:assign", args=[fair.slug, judge.pk]), {"project": project.pk})
    assert judge.assignments.count() == 0


def test_csv_import(client, fair, director):
    from django.core.files.uploadedfile import SimpleUploadedFile

    client.force_login(director)
    csv = (
        b"first_name,last_name,email,organization,school,school_city,categories\n"
        b"Sam,Osei,sam@example.org,DNR,,,ANIM EAEV\n"
        b"Laura,Kim,laura@example.org,Biotech,Harbor STEM,Bayport,CELL;MCRO\n"
        b",,not-an-email,,,,\n"
    )
    client.post(
        reverse("judging:import", args=[fair.slug]),
        {"file": SimpleUploadedFile("judges.csv", csv, content_type="text/csv")},
    )
    assert fair.judges.count() == 2
    assert set(
        fair.judges.get(user__email="sam@example.org").categories.values_list("code", flat=True)
    ) == {"ANIM", "EAEV"}


def test_auto_assign_view_and_labels(client, fair, director, setup, make_judge):
    make_judge("Gen", "Eralist")
    client.force_login(director)
    response = client.post(reverse("judging:auto-assign", args=[fair.slug]))
    assert response.status_code == 302
    labels = client.get(reverse("judging:labels", args=[fair.slug]))
    assert labels["Content-Type"] == "application/pdf"
    assert labels.content.startswith(b"%PDF")


def test_rubric_locks_after_scores(client, fair, director, setup):
    project, judge, criteria = setup
    from judgeroom.judging.scoring import save_score

    save_score(judge, project, {c.pk: 1 for c in criteria})
    client.force_login(director)
    response = client.get(reverse("judging:rubric", args=[fair.slug]))
    assert b"locked" in response.content
