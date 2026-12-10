from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from judgeroom.accounts.models import User
from judgeroom.fairs.models import Fair, School, StaffRole
from judgeroom.fairs.setup import load_defaults
from judgeroom.judging.models import Assignment, Judge
from judgeroom.projects.models import Project, Student
from judgeroom.safety.models import RequiredForm
from judgeroom.safety.services import sync_required_forms

PASSWORD = "correct-horse-battery-staple"


@pytest.fixture
def make_user(db):
    counter = {"n": 0}

    def make(email=None, first="Pat", last="Doe", password=PASSWORD, **extra):
        counter["n"] += 1
        email = email or f"user{counter['n']}@example.org"
        user = User.objects.create_user(email, password, first_name=first, last_name=last, **extra)
        return user

    return make


@pytest.fixture
def fair(db):
    today = timezone.localdate()
    fair = Fair.objects.create(
        name="Test Regional Fair",
        slug="test-fair",
        season="2026-27",
        registration_deadline=today + dt.timedelta(days=5),
        paperwork_deadline=today + dt.timedelta(days=8),
        fair_date=today + dt.timedelta(days=14),
        next_fair_name="State Fair",
        judging_open=True,
    )
    load_defaults(fair)
    return fair


@pytest.fixture
def schools(db):
    return {
        "lincoln": School.objects.create(name="Lincoln High", city="Riverside"),
        "oak": School.objects.create(name="Oak Ridge High", city="Oak Ridge"),
        "west": School.objects.create(name="Westview Academy", city="Fairmont"),
    }


@pytest.fixture
def director(fair, make_user):
    user = make_user("director@example.org", "Dana", "Director")
    StaffRole.objects.create(fair=fair, user=user, role=StaffRole.Role.DIRECTOR)
    return user


@pytest.fixture
def reviewer(fair, make_user):
    user = make_user("src@example.org", "Rob", "Reviewer")
    StaffRole.objects.create(fair=fair, user=user, role=StaffRole.Role.REVIEWER)
    return user


@pytest.fixture
def make_project(fair, make_user, schools):
    def make(
        *,
        category="CHEM",
        school="lincoln",
        answers=None,
        status=Project.Status.DRAFT,
        students=(("Maya", "Okafor", 10),),
        owner=None,
        sponsor_email="sponsor@example.org",
        title="Turmeric as a pH indicator",
    ):
        owner = owner or make_user(first=students[0][0], last=students[0][1])
        project = Project.objects.create(
            fair=fair,
            owner=owner,
            title=title,
            category=fair.categories.get(code=category) if category else None,
            school=schools[school] if school else None,
            adult_sponsor_name="Ms. Sponsor",
            adult_sponsor_email=sponsor_email,
            answers=answers or {},
            answered_at=timezone.now() if answers is not None else None,
        )
        for order, (first, last, grade) in enumerate(students):
            Student.objects.create(
                project=project, first_name=first, last_name=last, grade=grade, order=order
            )
        sync_required_forms(project)
        if status != Project.Status.DRAFT:
            project.status = status
            project.save()
        if status == Project.Status.APPROVED:
            project.forms.update(status=RequiredForm.Status.APPROVED)
        return project

    return make


@pytest.fixture
def make_judge(fair, make_user):
    def make(first="Jo", last="Judge", *, categories=(), school=None, email=None):
        user = make_user(email, first, last)
        judge = Judge.objects.create(fair=fair, user=user, school=school)
        judge.categories.set([fair.categories.get(code=c) for c in categories])
        return judge

    return make


@pytest.fixture
def assign():
    def make(judge, project):
        return Assignment.objects.create(judge=judge, project=project)

    return make


@pytest.fixture
def login(client):
    def do(user):
        client.force_login(user)
        return client

    return do
