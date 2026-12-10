from __future__ import annotations

import mimetypes

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Count, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from judgeroom.fairs.access import DIRECTOR, REVIEWER, STAFF_ROLES, fair_view
from judgeroom.projects.models import Project

from . import services
from .models import RequiredForm

QUEUE_FILTERS = {
    "needs-review": ("Needs review", Q(status=Project.Status.SUBMITTED)),
    "changes": ("Changes requested", Q(status=Project.Status.CHANGES)),
    "cleared": ("Cleared", Q(status=Project.Status.APPROVED)),
    "draft": ("Not submitted", Q(status=Project.Status.DRAFT)),
    "all": ("All", ~Q(status=Project.Status.WITHDRAWN)),
}


@fair_view(DIRECTOR, REVIEWER)
def queue(request):
    fair = request.fair
    key = request.GET.get("show", "needs-review")
    if key not in QUEUE_FILTERS:
        key = "needs-review"
    flag = request.GET.get("flag", "")
    base = Project.objects.filter(fair=fair)
    counts = {k: base.filter(q).count() for k, (_label, q) in QUEUE_FILTERS.items()}
    projects = (
        base.filter(QUEUE_FILTERS[key][1])
        .select_related("category", "school")
        .prefetch_related(
            Prefetch("forms", queryset=RequiredForm.objects.filter(required=True)),
            "students",
        )
        .annotate(
            waiting=Count(
                "forms",
                filter=Q(forms__status=RequiredForm.Status.SUBMITTED, forms__required=True),
            )
        )
    )
    rows = []
    for project in projects:
        if flag and flag not in project.flags:
            continue
        forms = list(project.forms.all())
        state = services.readiness(project, forms)
        due = [f.due_on for f in forms if f.due_on and not f.is_done]
        rows.append(
            {
                "project": project,
                "forms": forms,
                "state": state,
                "next_due": min(due) if due else None,
                "prior_open": any(f.prior_approval and not f.is_done for f in forms),
            }
        )
    # Oldest waiting work first: forms waiting on reviewers, then earliest deadline.
    rows.sort(
        key=lambda r: (
            -r["project"].waiting,
            r["next_due"] is None,
            r["next_due"] or fair.fair_date,
            r["project"].submitted_at or r["project"].created_at,
        )
    )
    return render(
        request,
        "safety/queue.html",
        {
            "fair": fair,
            "rows": rows,
            "filters": [(k, label, counts[k]) for k, (label, _q) in QUEUE_FILTERS.items()],
            "active": key,
            "flag": flag,
            "flags": fair.ruleset.flags,
            "nav_active": "safety",
        },
    )


def _review_context(request, project):
    forms = list(project.forms.select_related("reviewed_by"))
    return {
        "fair": request.fair,
        "project": project,
        "forms": forms,
        "state": services.readiness(project, forms),
        "students": project.students.all(),
        "answers": [
            (q, project.answers.get(q.key))
            for q in request.fair.ruleset.visible_questions(project.answers)
        ]
        if project.has_answers
        else [],
        "events": project.review_events.select_related("actor")[:50],
        "nav_active": "safety",
    }


@fair_view(DIRECTOR, REVIEWER)
def review(request, pk):
    project = get_object_or_404(
        Project.objects.select_related("category", "school", "owner"), pk=pk, fair=request.fair
    )
    return render(request, "safety/review.html", _review_context(request, project))


@fair_view(DIRECTOR, REVIEWER)
@require_POST
def review_form(request, pk, form_id):
    form = get_object_or_404(
        RequiredForm.objects.select_related("project"),
        pk=form_id,
        project_id=pk,
        project__fair=request.fair,
    )
    approve = request.POST.get("decision") == "approve"
    try:
        services.review_form(form, request.user, approve=approve, note=request.POST.get("note", ""))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        verb = "Approved" if approve else "Returned"
        messages.success(request, f"{verb} form {form.code}.")
    return redirect("safety:review", request.fair.slug, pk)


@fair_view(DIRECTOR, REVIEWER)
@require_POST
def decision(request, pk):
    project = get_object_or_404(Project, pk=pk, fair=request.fair)
    action = request.POST.get("action")
    message = request.POST.get("message", "")
    try:
        if action == "clear":
            services.clear_project(project, request.user, message)
            messages.success(request, f"{project.code} is cleared for the fair.")
        elif action == "changes":
            services.request_changes(project, request.user, message)
            messages.success(request, f"Sent {project.code} back to the student.")
        elif action == "comment":
            services.comment(project, request.user, message)
            messages.success(request, "Comment added.")
        else:
            messages.error(request, "Unknown action.")
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    if action == "clear" and project.status == Project.Status.APPROVED:
        next_up = (
            Project.objects.filter(fair=request.fair, status=Project.Status.SUBMITTED)
            .exclude(pk=project.pk)
            .order_by("submitted_at")
            .first()
        )
        if next_up:
            return redirect("safety:review", request.fair.slug, next_up.pk)
        return redirect("safety:queue", request.fair.slug)
    return redirect("safety:review", request.fair.slug, pk)


@login_required
@fair_view()
@require_POST
def upload(request, form_id):
    form = get_object_or_404(
        RequiredForm.objects.select_related("project"), pk=form_id, project__fair=request.fair
    )
    if form.project.owner_id != request.user.id:
        raise Http404
    uploaded = request.FILES.get("file")
    if not uploaded:
        messages.error(request, "Choose a file to upload.")
    else:
        try:
            services.upload_form(form, uploaded, request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, f"Uploaded form {form.code}.")
    return redirect(form.project.get_absolute_url() + f"#form-{form.code}")


@login_required
@fair_view()
def download(request, form_id):
    form = get_object_or_404(
        RequiredForm.objects.select_related("project"), pk=form_id, project__fair=request.fair
    )
    allowed = form.project.owner_id == request.user.id or request.roles & STAFF_ROLES
    if not allowed or not form.file:
        raise Http404
    content_type = mimetypes.guess_type(form.file.name)[0] or "application/octet-stream"
    response = FileResponse(
        form.file.open("rb"),
        content_type=content_type,
        as_attachment=request.GET.get("download") == "1",
        filename=form.original_filename or form.file.name.rsplit("/", 1)[-1],
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
