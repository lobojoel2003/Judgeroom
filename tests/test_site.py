import pytest
from django.core import mail
from django.urls import reverse

from judgeroom.accounts.models import User
from judgeroom.accounts.tokens import login_url, make_login_token, reset_login_links
from judgeroom.fairs.models import Fair, StaffRole
from judgeroom.version import BuildInfo, get_build_info


def test_healthz_reports_version(client, db):
    response = client.get("/healthz")
    data = response.json()
    assert response.status_code == 200
    assert data["status"] == "ok"
    assert data["version"] == get_build_info().version


def test_build_info_full_version():
    info = BuildInfo(version="1.2.3", build="42", commit="abcdef1234", date="2026-12-10")
    assert info.full == "1.2.3+build.42.abcdef1"
    assert BuildInfo("1.2.3", "", "", "").full == "1.2.3"


def test_public_pages(client, fair):
    for url in ["/", "/about/", "/offline/", fair.get_absolute_url(), "/accounts/login/"]:
        assert client.get(url).status_code == 200, url
    sw = client.get("/sw.js")
    assert sw["Content-Type"] == "application/javascript"
    assert b"jr-pages" in sw.content
    assert client.get("/manifest.webmanifest").json()["short_name"] == "Judgeroom"
    assert client.get("/no-such-page/").status_code == 404


def test_signup_and_login(client, db):
    response = client.post(
        reverse("accounts:signup"),
        {
            "first_name": "Maya",
            "last_name": "Okafor",
            "email": "Maya@Example.org",
            "password1": "a-long-unique-pass-42",
            "password2": "a-long-unique-pass-42",
        },
    )
    assert response.status_code == 302
    user = User.objects.get()
    assert user.email == "maya@example.org"
    client.logout()
    response = client.post(
        reverse("accounts:login"),
        {"username": "MAYA@example.org", "password": "a-long-unique-pass-42"},
    )
    assert response.status_code == 302


def test_signup_cannot_take_over_an_invited_account(client, db):
    User.objects.get_or_invite("judge@example.org", first_name="Jo", last_name="Judge")
    response = client.post(
        reverse("accounts:signup"),
        {
            "first_name": "Jo",
            "last_name": "Judge",
            "email": "judge@example.org",
            "password1": "a-long-unique-pass-42",
            "password2": "a-long-unique-pass-42",
        },
    )
    assert response.status_code == 200
    assert b"Forgot your password" in response.content
    assert not User.objects.get().has_usable_password()


def test_magic_link_signs_in_and_can_be_revoked(client, db):
    user = User.objects.get_or_invite("judge@example.org", first_name="Jo")
    url = login_url(user)
    page = client.get(url)
    assert page.status_code == 200
    assert b"Continue" in page.content
    assert "_auth_user_id" not in client.session  # GET alone never signs in
    client.post(url)
    assert client.session["_auth_user_id"] == str(user.pk)

    client.logout()
    token = make_login_token(user)
    reset_login_links(user)
    response = client.get(reverse("accounts:link-login", args=[token]))
    assert response.status_code == 400
    assert client.get(reverse("accounts:link-login", args=["garbage"])).status_code == 400


def test_director_creates_fair_and_invites_team(client, db):
    admin = User.objects.create_superuser("admin@example.org", "pw-admin-123456")
    client.force_login(admin)
    response = client.post(
        reverse("fair-create"),
        {
            "name": "Westside School Fair",
            "slug": "westside",
            "level": "school",
            "season": "2026-27",
            "registration_deadline": "2027-02-01",
            "paperwork_deadline": "2027-02-10",
            "fair_date": "2027-03-01",
            "affiliated": "on",
            "load_defaults": "on",
        },
    )
    assert response.status_code == 302
    fair = Fair.objects.get(slug="westside")
    assert fair.categories.count() == 21
    assert fair.rubrics.get().max_total == 100
    assert StaffRole.objects.filter(fair=fair, user=admin, role="director").exists()

    client.post(
        reverse("fairs:team", args=["westside"]),
        {"email": "src@example.org", "first_name": "Rob", "last_name": "R", "role": "reviewer"},
    )
    assert StaffRole.objects.filter(fair=fair, role="reviewer").count() == 1
    assert "Sign in with this link" in mail.outbox[-1].body


def test_fair_dates_validated(client, db):
    admin = User.objects.create_superuser("admin@example.org", "pw-admin-123456")
    client.force_login(admin)
    response = client.post(
        reverse("fair-create"),
        {
            "name": "Bad",
            "slug": "bad",
            "level": "school",
            "season": "2026-27",
            "registration_deadline": "2027-04-01",
            "paperwork_deadline": "2027-02-10",
            "fair_date": "2027-03-01",
        },
    )
    assert response.status_code == 200
    assert b"Registration must close before the fair" in response.content


def test_non_admin_cannot_create_fair(client, make_user):
    client.force_login(make_user())
    assert client.get(reverse("fair-create")).status_code == 403


@pytest.mark.parametrize("name", ["dashboard", "settings", "categories", "team"])
def test_director_pages(client, fair, director, name):
    client.force_login(director)
    assert client.get(reverse(f"fairs:{name}", args=[fair.slug])).status_code == 200


def test_reviewer_cannot_see_dashboard(client, fair, reviewer):
    client.force_login(reviewer)
    assert client.get(reverse("fairs:dashboard", args=[fair.slug])).status_code == 403


def test_anonymous_redirected_to_login(client, fair):
    response = client.get(reverse("fairs:dashboard", args=[fair.slug]))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_settings_change_updates_due_dates(client, fair, director, make_project):
    project = make_project(answers={})
    client.force_login(director)
    new_date = fair.paperwork_deadline.replace(year=fair.paperwork_deadline.year)
    new_date = new_date.fromordinal(new_date.toordinal() - 2)
    data = {
        "name": fair.name, "slug": fair.slug, "level": fair.level, "season": fair.season,
        "registration_deadline": fair.registration_deadline.isoformat(),
        "paperwork_deadline": new_date.isoformat(), "fair_date": fair.fair_date.isoformat(),
        "judges_per_project": 3, "max_projects_per_judge": 8, "advance_per_category": 1,
        "max_team_size": 3, "affiliated": "on", "registration_open": "on",
    }  # fmt: skip
    response = client.post(reverse("fairs:settings", args=[fair.slug]), data)
    assert response.status_code == 302
    assert project.forms.get(code="1B").due_on == new_date


def test_invited_account_is_claimed_with_password_reset(client, db):
    User.objects.get_or_invite("student@example.org", first_name="Imported")
    client.post(reverse("accounts:password_reset"), {"email": "Student@example.org"})
    assert len(mail.outbox) == 1
    assert "/accounts/password/reset/" in mail.outbox[0].body
