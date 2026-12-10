import datetime as dt

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from judgeroom.projects.models import Project
from judgeroom.safety.models import RequiredForm, ReviewEvent
from judgeroom.safety.services import refresh_due_dates, sync_required_forms

PDF = b"%PDF-1.4\n%%EOF\n"


def pdf(name="form.pdf"):
    return SimpleUploadedFile(name, PDF, content_type="application/pdf")


def test_student_registers_answers_and_submits(client, fair, make_user, schools):
    student = make_user("maya@example.org", "Maya", "Okafor")
    client.force_login(student)
    slug = fair.slug
    response = client.post(
        reverse("projects:register", args=[slug]),
        {
            "title": "Zebrafish and tank color",
            "category": fair.categories.get(code="ANIM").pk,
            "summary": "Do zebrafish prefer patterned backgrounds?",
            "school_name": "Lincoln High",
            "school_city": "Riverside",
            "adult_sponsor_name": "Ms. Cole",
            "adult_sponsor_email": "cole@example.org",
            "students-TOTAL_FORMS": "1",
            "students-INITIAL_FORMS": "0",
            "students-MIN_NUM_FORMS": "1",
            "students-MAX_NUM_FORMS": "3",
            "students-0-first_name": "Maya",
            "students-0-last_name": "Okafor",
            "students-0-grade": "10",
            "students-0-email": "maya@example.org",
        },
    )
    project = Project.objects.get(fair=fair)
    assert response.status_code == 302
    assert response.url == reverse("projects:safety", args=[slug, project.pk])
    assert project.code == "ANIM-001"
    assert project.school == schools["lincoln"]
    assert not project.has_answers

    # Submitting before answering is refused.
    client.post(reverse("projects:submit", args=[slug, project.pk]))
    project.refresh_from_db()
    assert project.status == Project.Status.DRAFT

    # Live preview lists the forms and reveals follow-up questions.
    preview = client.post(
        reverse("projects:safety-preview", args=[slug, project.pk]),
        {"vertebrates": "yes", "humans": "yes"},
    )
    assert preview.status_code == 200
    assert b"Vertebrate Animal Form" in preview.content
    assert b"humans_risk" in preview.headers["HX-Trigger"].encode()

    answers = dict.fromkeys(fair.ruleset.question_keys, "no")
    answers["vertebrates"] = "yes"
    answers.pop("humans_risk")
    answers.pop("hazardous_regulated")
    response = client.post(reverse("projects:safety", args=[slug, project.pk]), answers)
    assert response.status_code == 302
    project.refresh_from_db()
    assert project.has_answers
    assert project.flags == ["vertebrates"]
    assert "5A" in set(project.forms.values_list("code", flat=True))

    client.post(reverse("projects:submit", args=[slug, project.pk]))
    project.refresh_from_db()
    assert project.status == Project.Status.SUBMITTED
    assert project.review_events.filter(kind=ReviewEvent.Kind.SUBMITTED).exists()

    # Answers are locked during review.
    response = client.get(reverse("projects:safety", args=[slug, project.pk]))
    assert response.status_code == 302


def test_follow_up_question_required_when_visible(client, fair, make_project):
    project = make_project()
    client.force_login(project.owner)
    answers = dict.fromkeys(fair.ruleset.question_keys, "no")
    answers["humans"] = "yes"
    answers.pop("humans_risk")
    response = client.post(reverse("projects:safety", args=[fair.slug, project.pk]), answers)
    assert response.status_code == 200
    assert b"Please answer this question" in response.content


def test_upload_review_and_clear(client, fair, make_project, reviewer):
    project = make_project(answers={"humans": True}, status=Project.Status.SUBMITTED)
    client.force_login(project.owner)
    forms = list(project.forms.filter(required=True))
    for form in forms:
        response = client.post(
            reverse("safety:upload", args=[fair.slug, form.pk]), {"file": pdf(f"{form.code}.pdf")}
        )
        assert response.status_code == 302
    assert set(project.forms.values_list("status", flat=True)) == {"submitted"}

    # The owner can open their file; another student cannot.
    form = forms[0]
    assert client.get(reverse("safety:download", args=[fair.slug, form.pk])).status_code == 200

    client.force_login(reviewer)
    queue = client.get(reverse("safety:queue", args=[fair.slug]))
    assert project.title.encode() in queue.content

    # Clearing before every form is approved fails.
    client.post(reverse("safety:decision", args=[fair.slug, project.pk]), {"action": "clear"})
    project.refresh_from_db()
    assert project.status == Project.Status.SUBMITTED

    # Returning a form requires a note.
    url = reverse("safety:review-form", args=[fair.slug, project.pk, form.pk])
    client.post(url, {"decision": "return", "note": ""})
    form.refresh_from_db()
    assert form.status == RequiredForm.Status.SUBMITTED
    client.post(url, {"decision": "return", "note": "Missing signature"})
    form.refresh_from_db()
    assert form.status == RequiredForm.Status.RETURNED

    for f in project.forms.all():
        client.post(
            reverse("safety:review-form", args=[fair.slug, project.pk, f.pk]),
            {"decision": "approve"},
        )
    response = client.post(
        reverse("safety:decision", args=[fair.slug, project.pk]), {"action": "clear"}
    )
    project.refresh_from_db()
    assert project.status == Project.Status.APPROVED
    assert project.cleared_at is not None
    assert response.status_code == 302


def test_request_changes_reopens_answers(client, fair, make_project, reviewer):
    project = make_project(answers={}, status=Project.Status.SUBMITTED)
    client.force_login(reviewer)
    client.post(
        reverse("safety:decision", args=[fair.slug, project.pk]),
        {"action": "changes", "message": "Please add your qualified scientist."},
    )
    project.refresh_from_db()
    assert project.status == Project.Status.CHANGES
    client.force_login(project.owner)
    assert client.get(reverse("projects:safety", args=[fair.slug, project.pk])).status_code == 200


def test_upload_rejects_wrong_type_and_other_students(client, fair, make_project, make_user):
    project = make_project(answers={})
    form = project.forms.first()
    client.force_login(project.owner)
    client.post(
        reverse("safety:upload", args=[fair.slug, form.pk]),
        {"file": SimpleUploadedFile("evil.html", b"<script>", content_type="text/html")},
    )
    form.refresh_from_db()
    assert form.status == RequiredForm.Status.MISSING

    client.force_login(make_user())
    response = client.post(reverse("safety:upload", args=[fair.slug, form.pk]), {"file": pdf()})
    assert response.status_code == 404
    assert client.get(reverse("safety:download", args=[fair.slug, form.pk])).status_code == 404


def test_changed_answers_keep_uploaded_but_unneeded_forms(make_project):
    project = make_project(answers={"humans": True})
    form4 = project.forms.get(code="4")
    form4.file.save("f.pdf", SimpleUploadedFile("f.pdf", PDF))
    project.answers = {"humans": False}
    sync_required_forms(project)
    form4.refresh_from_db()
    assert form4.required is False
    project.answers = {"vertebrates": True}
    sync_required_forms(project)
    assert project.forms.filter(code="5A", required=True).exists()


def test_unaffiliated_fair_clears_on_submit(client, fair, make_project):
    fair.affiliated = False
    fair.save()
    project = make_project(answers={})
    client.force_login(project.owner)
    client.post(reverse("projects:submit", args=[fair.slug, project.pk]))
    project.refresh_from_db()
    assert project.status == Project.Status.APPROVED


def test_deadline_change_updates_forms(fair, make_project):
    project = make_project(answers={})
    fair.paperwork_deadline = fair.paperwork_deadline - dt.timedelta(days=1)
    fair.save()
    assert refresh_due_dates(fair) > 0
    assert project.forms.get(code="1B").due_on == fair.paperwork_deadline


@pytest.mark.parametrize("url_name", ["safety:queue"])
def test_students_cannot_open_safety_queue(client, fair, make_project, url_name):
    project = make_project()
    client.force_login(project.owner)
    assert client.get(reverse(url_name, args=[fair.slug])).status_code == 403


def test_registration_closed(client, fair, make_user):
    fair.registration_open = False
    fair.save()
    client.force_login(make_user())
    response = client.get(reverse("projects:register", args=[fair.slug]))
    assert response.status_code == 302
