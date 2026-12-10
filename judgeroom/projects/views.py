from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from judgeroom.fairs.access import DIRECTOR, STAFF_ROLES, fair_view, forget_roles
from judgeroom.fairs.models import School
from judgeroom.safety.models import ReviewEvent
from judgeroom.safety.services import readiness, submit_project, sync_required_forms

from .forms import ProjectBasicsForm, SafetyAnswersForm, answers_from_data, student_formset
from .models import Project


def _get_project(request, pk, *, allow_staff=True) -> Project:
    project = get_object_or_404(
        Project.objects.select_related("fair", "category", "school", "owner"),
        pk=pk,
        fair=request.fair,
    )
    if project.owner_id == request.user.id:
        return project
    if allow_staff and request.roles & STAFF_ROLES:
        return project
    raise Http404


@login_required
@fair_view()
def mine(request):
    projects = list(
        request.fair.projects.filter(owner=request.user).exclude(status=Project.Status.WITHDRAWN)
    )
    if len(projects) == 1:
        return redirect(projects[0].get_absolute_url())
    if not projects:
        return redirect("projects:register", request.fair.slug)
    return render(request, "projects/mine.html", {"fair": request.fair, "projects": projects})


@login_required
@fair_view()
@require_http_methods(["GET", "POST"])
def register(request):
    fair = request.fair
    if not fair.registration_is_open and DIRECTOR not in request.roles:
        messages.error(request, "Registration for this fair is closed.")
        return redirect(fair.get_absolute_url())
    return _basics(request, fair, Project(fair=fair, owner=request.user))


@login_required
@fair_view()
@require_http_methods(["GET", "POST"])
def edit_basics(request, pk):
    project = _get_project(request, pk, allow_staff=False)
    if project.status in (Project.Status.APPROVED, Project.Status.WITHDRAWN):
        messages.info(request, "This project is locked. Contact the fair to change it.")
        return redirect(project.get_absolute_url())
    return _basics(request, request.fair, project)


def _basics(request, fair, project: Project):
    creating = project.pk is None
    StudentFormSet = student_formset(fair, extra=1 if creating else 0)
    form = ProjectBasicsForm(request.POST or None, instance=project, fair=fair)
    initial = []
    if creating:
        initial = [
            {
                "first_name": request.user.first_name,
                "last_name": request.user.last_name,
                "email": request.user.email,
            }
        ]
    formset = StudentFormSet(
        request.POST or None, instance=project, prefix="students", initial=initial
    )
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            project = form.save()
            formset.instance = project
            students = formset.save(commit=False)
            for obj in formset.deleted_objects:
                obj.delete()
            for order, student in enumerate(students):
                student.order = order
                student.save()
            if creating:
                sync_required_forms(project)
        forget_roles(request.user)
        if creating:
            messages.success(request, f"Project {project.code} created. Next: safety questions.")
            return redirect("projects:safety", fair.slug, project.pk)
        messages.success(request, "Project details saved.")
        return redirect(project.get_absolute_url())
    return render(
        request,
        "projects/basics.html",
        {
            "fair": fair,
            "project": project,
            "form": form,
            "formset": formset,
            "creating": creating,
            "schools": School.objects.order_by("name")[:500],
            "step": 1,
        },
    )


@login_required
@fair_view()
@require_http_methods(["GET", "POST"])
def safety_questions(request, pk):
    project = _get_project(request, pk, allow_staff=False)
    ruleset = request.fair.ruleset
    if not project.safety_editable:
        messages.info(
            request,
            "Your answers are locked while the safety committee reviews them. "
            "If something changed, contact the committee.",
        )
        return redirect(project.get_absolute_url())
    answered = project.has_answers
    form = SafetyAnswersForm(
        request.POST or None, ruleset=ruleset, answers=project.answers if answered else None
    )
    if request.method == "POST" and form.is_valid():
        project.answers = form.answers()
        project.answered_at = timezone.now()
        project.save(update_fields=["answers", "answered_at", "updated_at"])
        sync_required_forms(project)
        messages.success(request, "Got it. Here is the paperwork your project needs.")
        return redirect(project.get_absolute_url())
    answers = (
        answers_from_data(ruleset, request.POST)
        if request.method == "POST"
        else (project.answers if answered else {})
    )
    return render(
        request,
        "projects/safety.html",
        {
            "fair": request.fair,
            "project": project,
            "form": form,
            "ruleset": ruleset,
            "preview": _preview_context(request.fair, answers),
            "questions": [(q, form[q.key]) for q in ruleset.questions],
            "visible": {q.key for q in ruleset.visible_questions(answers)},
            "step": 2,
        },
    )


def _preview_context(fair, answers):
    ruleset = fair.ruleset
    forms = ruleset.required_forms(answers, fair.deadlines)
    return {
        "forms": forms,
        "flags": ruleset.flags_for(answers),
        "prior_count": sum(1 for f in forms if f.prior_approval),
        "ruleset": ruleset,
    }


@login_required
@fair_view()
@require_POST
def safety_preview(request, pk):
    """HTMX: re-render the 'forms you'll need' panel as answers change."""
    project = _get_project(request, pk, allow_staff=False)
    ruleset = request.fair.ruleset
    answers = answers_from_data(ruleset, request.POST)
    html = render_to_string(
        "projects/_forms_preview.html",
        {"preview": _preview_context(request.fair, answers), "project": project},
        request=request,
    )
    response = HttpResponse(html)
    visible = [q.key for q in ruleset.visible_questions(answers)]
    response["HX-Trigger"] = json.dumps({"jr:questions": {"visible": visible}})
    return response


@login_required
@fair_view()
def detail(request, pk):
    project = _get_project(request, pk)
    fair = request.fair
    forms = list(project.forms.select_related("reviewed_by"))
    state = readiness(project, forms)
    feedback = []
    if fair.results_published:
        feedback = [s.comments for s in project.scores.exclude(comments="")]
    events = project.review_events.select_related("actor")[:20]
    return render(
        request,
        "projects/detail.html",
        {
            "fair": fair,
            "project": project,
            "students": project.students.all(),
            "forms": forms,
            "state": state,
            "events": events,
            "awards": project.awards.all() if fair.results_published else [],
            "feedback": feedback,
            "is_owner": project.owner_id == request.user.id,
            "ruleset": fair.ruleset,
            "answers": [
                (q, project.answers.get(q.key))
                for q in fair.ruleset.visible_questions(project.answers)
            ]
            if project.has_answers
            else [],
            "step": 3,
            "ReviewEvent": ReviewEvent,
        },
    )


@login_required
@fair_view()
@require_POST
def submit(request, pk):
    project = _get_project(request, pk, allow_staff=False)
    if not project.has_answers:
        messages.error(request, "Answer the safety questions first.")
        return redirect("projects:safety", request.fair.slug, project.pk)
    try:
        submit_project(project, request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        if project.status == Project.Status.APPROVED:
            messages.success(request, "Submitted. Your project is registered for the fair.")
        else:
            messages.success(
                request,
                "Submitted for safety review. Upload any remaining forms before the deadline.",
            )
    return redirect(project.get_absolute_url())


@login_required
@fair_view()
@require_POST
def withdraw(request, pk):
    project = _get_project(request, pk, allow_staff=False)
    project.status = Project.Status.WITHDRAWN
    project.save(update_fields=["status", "updated_at"])
    messages.info(request, f"{project.code} was withdrawn. Contact the fair to reinstate it.")
    return redirect(request.fair.get_absolute_url())
