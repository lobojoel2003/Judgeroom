from __future__ import annotations

import datetime as dt
import json
import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Prefetch
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_http_methods, require_POST

from judgeroom.accounts.tokens import login_url, reset_login_links
from judgeroom.fairs.access import DIRECTOR, JUDGE, fair_view, forget_roles
from judgeroom.fairs.models import School
from judgeroom.mail import notify
from judgeroom.projects.models import Project, Student

from .assignment import auto_assign, clear_automatic, fair_judges, judgeable_projects
from .conflicts import find_conflicts
from .forms import CriterionFormSet, JudgeForm, JudgeImportForm, RubricForm
from .labels import board_labels_pdf
from .models import Assignment, Judge, Rubric, Score
from .scoring import ScoreError, save_score, scoring_gate


def parse_code(code: str) -> tuple[str, int] | None:
    """Parse a board code such as ``CHEM-007``, ``chem 7``, ``CHEM7`` or just ``7``."""
    text = (code or "").strip().upper()
    match = re.fullmatch(r"(?:([A-Z0-9]+)[-\s]+)?(\d{1,6})", text) or re.fullmatch(
        r"([A-Z]+)(\d{1,6})", text
    )
    if not match:
        return None
    return match.group(1) or "", int(match.group(2))


def find_project(fair, code: str) -> Project | None:
    parsed = parse_code(code)
    if parsed is None:
        return None
    prefix, number = parsed
    project = (
        Project.objects.filter(fair=fair, number=number)
        .select_related("category", "school", "fair")
        .prefetch_related(Prefetch("students", queryset=Student.objects.order_by("order")))
        .first()
    )
    if project is None:
        return None
    if prefix and prefix not in {project.code.split("-")[0], "P"}:
        return None
    return project


def _judge_for(request) -> Judge:
    judge = (
        Judge.objects.filter(fair=request.fair, user=request.user)
        .select_related("user", "school")
        .prefetch_related("declared_conflicts", "categories")
        .first()
    )
    if judge is None:
        raise Http404
    return judge


# --- Judge screens ---------------------------------------------------------------


@fair_view(JUDGE)
def judge_home(request):
    fair = request.fair
    judge = _judge_for(request)
    assignments = list(
        judge.assignments.select_related("project__category").order_by("project__number")
    )
    scored = dict(Score.objects.filter(judge=judge).values_list("project_id", "total"))
    items = [
        {
            "project": a.project,
            "scored": a.project_id in scored,
            "total": scored.get(a.project_id),
            "url": reverse("judging:score", args=[fair.slug, a.project.code]),
        }
        for a in assignments
    ]
    extra = (
        Score.objects.filter(judge=judge)
        .exclude(project_id__in=[a.project_id for a in assignments])
        .select_related("project__category")
    )
    done = sum(1 for i in items if i["scored"])
    return render(
        request,
        "judging/home.html",
        {
            "fair": fair,
            "judge": judge,
            "items": items,
            "extra": extra,
            "done": done,
            "progress": round(100 * done / len(items)) if items else 0,
            "warm_urls": [i["url"] for i in items],
            "nav_active": "judge",
        },
    )


@fair_view(JUDGE)
def find_board(request):
    code = request.GET.get("code", "")
    project = find_project(request.fair, code)
    if project is None:
        messages.error(request, f"No board matches “{code}”. Check the label and try again.")
        return redirect("judging:home", request.fair.slug)
    return redirect("judging:score", request.fair.slug, project.code)


@fair_view()
def board(request, code):
    """Where a board's QR code points. Judges go straight to scoring."""
    project = find_project(request.fair, code)
    if project is None:
        raise Http404
    if code != project.code:
        return redirect("judging:board", request.fair.slug, project.code)
    if JUDGE in request.roles:
        return redirect("judging:score", request.fair.slug, project.code)
    return render(
        request,
        "judging/board.html",
        {"fair": request.fair, "project": project, "cleared": project.is_cleared},
    )


@fair_view(JUDGE)
@require_http_methods(["GET", "POST"])
def score(request, code):
    fair = request.fair
    judge = _judge_for(request)
    project = find_project(fair, code)
    if project is None:
        raise Http404
    if code != project.code:
        return redirect("judging:score", fair.slug, project.code)
    gate = scoring_gate(judge, project)
    if not gate.allowed:
        return render(
            request,
            "judging/blocked.html",
            {"fair": fair, "project": project, "gate": gate, "nav_active": "judge"},
            status=403,
        )
    rubric = Rubric.for_project(project)
    criteria = list(rubric.criteria.all()) if rubric else []
    existing = Score.objects.filter(judge=judge, project=project).prefetch_related("items").first()
    values = {i.criterion_id: i.points for i in existing.items.all()} if existing else {}
    comments = existing.comments if existing else ""
    error = ""
    if request.method == "POST":
        points = {c.pk: request.POST.get(f"c-{c.pk}") for c in criteria}
        comments = request.POST.get("comments", "")
        try:
            save_score(
                judge,
                project,
                points,
                comments,
                client_id=request.POST.get("client_id") or None,
                client_saved_at=timezone.now(),
            )
        except ScoreError as exc:
            error = str(exc)
            values = {k: v for k, v in points.items() if v not in (None, "")}
        else:
            messages.success(request, f"Saved your score for {project.code}.")
            return redirect("judging:home", fair.slug)
    return render(
        request,
        "judging/score.html",
        {
            "fair": fair,
            "judge": judge,
            "project": project,
            "rubric": rubric,
            "rows": [(c, values.get(c.pk)) for c in criteria],
            "comments": comments,
            "existing": existing,
            "gate": gate,
            "error": error,
            "nav_active": "judge",
        },
    )


@fair_view(JUDGE)
@require_POST
def api_score(request):
    """JSON endpoint used by the offline queue. Safe to retry: idempotent by client_id."""
    judge = _judge_for(request)
    try:
        payload = json.loads(request.body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON.", "retry": False}, status=400)
    project = find_project(request.fair, str(payload.get("project", "")))
    if project is None:
        return JsonResponse({"error": "Unknown board.", "retry": False}, status=404)
    saved_at = parse_datetime(str(payload.get("saved_at") or "")) or timezone.now()
    if timezone.is_naive(saved_at):
        saved_at = timezone.make_aware(saved_at, dt.UTC)
    saved_at = min(saved_at, timezone.now())
    points = payload.get("points") or {}
    if not isinstance(points, dict):
        return JsonResponse({"error": "Invalid points.", "retry": False}, status=400)
    try:
        result = save_score(
            judge,
            project,
            points,
            str(payload.get("comments") or ""),
            client_id=payload.get("client_id") or None,
            client_saved_at=saved_at,
        )
    except ScoreError as exc:
        return JsonResponse(
            {"error": str(exc), "retry": False, "project": project.code}, status=422
        )
    return JsonResponse(
        {
            "ok": True,
            "status": result.status,
            "project": project.code,
            "total": result.score.total,
            "max_total": result.score.max_total,
        }
    )


# --- Director: judges ------------------------------------------------------------


def _schools():
    return School.objects.order_by("name")[:500]


def _invite_judge(request, judge: Judge) -> None:
    fair = request.fair
    lines = [
        f"Hello {judge.user.display_name},",
        "",
        f"Thank you for judging at {fair.name} on {fair.fair_date:%A, %B} {fair.fair_date.day}.",
        "",
    ]
    if judge.user.has_usable_password():
        lines.append(f"Sign in at {request.build_absolute_uri(reverse('accounts:login'))}")
    else:
        lines += [
            "Open this link on your phone to sign in (no password needed):",
            login_url(judge.user, request),
        ]
    lines += [
        "",
        "On fair day, scan the QR code on each board to score it. Scores save even if the",
        "Wi-Fi drops and sync as soon as you are back online.",
    ]
    notify(f"Judging at {fair.name}", "\n".join(lines), [judge.user.email])


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def judges(request):
    fair = request.fair
    form = JudgeForm(request.POST or None, fair=fair)
    if request.method == "POST" and form.is_valid():
        User = get_user_model()
        with transaction.atomic():
            user = User.objects.get_or_invite(
                form.cleaned_data["email"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
            )
            judge = form.save(commit=False)
            judge.fair = fair
            judge.user = user
            judge.school = form.school()
            judge.save()
            form.save_m2m()
        forget_roles(user)
        if request.POST.get("send_invite"):
            _invite_judge(request, judge)
        messages.success(request, f"Added judge {judge.name}.")
        return redirect("judging:judges", fair.slug)
    rows = (
        fair_judges(fair)
        .annotate(
            n_assigned=Count("assignments", distinct=True),
            n_scored=Count("scores", distinct=True),
        )
        .order_by("user__last_name", "user__first_name")
    )
    return render(
        request,
        "judging/judges.html",
        {
            "fair": fair,
            "form": form,
            "import_form": JudgeImportForm(),
            "judges": rows,
            "schools": _schools(),
            "nav_active": "judges",
        },
    )


@fair_view(DIRECTOR)
@require_POST
def import_judges(request):
    fair = request.fair
    form = JudgeImportForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Choose a CSV file to import.")
        return redirect("judging:judges", fair.slug)
    try:
        rows = form.rows()
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("judging:judges", fair.slug)
    User = get_user_model()
    categories = {c.code.upper(): c for c in fair.categories.all()}
    created = skipped = 0
    problems = []
    with transaction.atomic():
        for line, row in enumerate(rows, start=2):
            email = row.get("email", "").lower()
            if not email or "@" not in email:
                problems.append(f"row {line}: missing email")
                continue
            if Judge.objects.filter(fair=fair, user__email__iexact=email).exists():
                skipped += 1
                continue
            user = User.objects.get_or_invite(
                email, first_name=row.get("first_name", ""), last_name=row.get("last_name", "")
            )
            school = None
            if row.get("school"):
                school, _ = School.objects.get_or_create(
                    name=row["school"][:200], city=row.get("school_city", "")[:120]
                )
            judge = Judge.objects.create(
                fair=fair, user=user, organization=row.get("organization", "")[:200], school=school
            )
            codes = re.split(r"[;,\s]+", row.get("categories", "").upper())
            judge.categories.set([categories[c] for c in codes if c in categories])
            created += 1
    messages.success(request, f"Imported {created} judges ({skipped} already listed).")
    if problems:
        messages.warning(request, "Skipped: " + "; ".join(problems[:10]))
    return redirect("judging:judges", fair.slug)


def _get_judge(request, pk) -> Judge:
    return get_object_or_404(
        Judge.objects.select_related("user", "school").prefetch_related(
            "categories", "declared_conflicts"
        ),
        pk=pk,
        fair=request.fair,
    )


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def judge_detail(request, pk):
    fair = request.fair
    judge = _get_judge(request, pk)
    form = JudgeForm(request.POST or None, instance=judge, fair=fair)
    if request.method == "POST" and form.is_valid():
        judge = form.save(commit=False)
        judge.school = form.school()
        judge.save()
        form.save_m2m()
        user = judge.user
        user.first_name = form.cleaned_data["first_name"]
        user.last_name = form.cleaned_data["last_name"]
        user.save(update_fields=["first_name", "last_name"])
        messages.success(request, "Judge saved.")
        return redirect("judging:judge", fair.slug, judge.pk)

    judge = _get_judge(request, pk)
    scored = set(Score.objects.filter(judge=judge).values_list("project_id", flat=True))
    assignments = []
    for a in judge.assignments.select_related(
        "project__category", "project__school"
    ).prefetch_related("project__students"):
        assignments.append(
            {
                "a": a,
                "conflicts": find_conflicts(judge, a.project),
                "scored": a.project_id in scored,
            }
        )
    assigned_ids = {row["a"].project_id for row in assignments}
    candidates = []
    judge_cats = {c.pk for c in judge.categories.all()}
    for project in judgeable_projects(fair).exclude(pk__in=assigned_ids):
        conflicts = find_conflicts(judge, project)
        in_category = not judge_cats or project.category_id in judge_cats
        candidates.append(
            {
                "project": project,
                "conflicts": conflicts,
                "blocked": any(c.blocks for c in conflicts),
                "in_category": in_category,
            }
        )
    candidates.sort(key=lambda c: (c["blocked"], not c["in_category"], c["project"].number))
    return render(
        request,
        "judging/judge_detail.html",
        {
            "fair": fair,
            "judge": judge,
            "form": form,
            "assignments": assignments,
            "candidates": candidates,
            "link": None if judge.user.has_usable_password() else login_url(judge.user, request),
            "invite_days": settings.JUDGEROOM_INVITE_MAX_AGE_DAYS,
            "schools": _schools(),
            "nav_active": "judges",
        },
    )


@fair_view(DIRECTOR)
@require_POST
def assign(request, pk):
    fair = request.fair
    judge = _get_judge(request, pk)
    project = get_object_or_404(Project, pk=request.POST.get("project"), fair=fair)
    blocking = [c for c in find_conflicts(judge, project) if c.blocks]
    if blocking:
        messages.error(request, f"Can't assign {project.code}: {blocking[0].reason}.")
    else:
        _, created = Assignment.objects.get_or_create(judge=judge, project=project)
        if created:
            messages.success(request, f"Assigned {project.code} to {judge.name}.")
    return redirect("judging:judge", fair.slug, judge.pk)


@fair_view(DIRECTOR)
@require_POST
def unassign(request, pk, assignment_id):
    judge = _get_judge(request, pk)
    assignment = get_object_or_404(Assignment, pk=assignment_id, judge=judge)
    assignment.delete()
    messages.success(request, f"Removed {assignment.project.code} from {judge.name}.")
    return redirect(
        request.POST.get("next") or reverse("judging:judge", args=[request.fair.slug, pk])
    )


@fair_view(DIRECTOR)
@require_POST
def send_link(request, pk):
    judge = _get_judge(request, pk)
    if request.POST.get("action") == "reset":
        reset_login_links(judge.user)
        messages.success(request, "Old sign-in links no longer work. Send the new one.")
    else:
        _invite_judge(request, judge)
        messages.success(request, f"Emailed sign-in instructions to {judge.email}.")
    return redirect("judging:judge", request.fair.slug, judge.pk)


@fair_view(DIRECTOR)
@require_POST
def remove_judge(request, pk):
    judge = _get_judge(request, pk)
    if judge.scores.exists():
        messages.error(request, f"{judge.name} has submitted scores and can't be removed.")
        return redirect("judging:judge", request.fair.slug, judge.pk)
    judge.delete()
    messages.success(request, f"Removed {judge.name} from the judges list.")
    return redirect("judging:judges", request.fair.slug)


# --- Director: assignments, labels and rubric --------------------------------------


@fair_view(DIRECTOR)
def assignments(request):
    fair = request.fair
    scored = set(Score.objects.filter(project__fair=fair).values_list("judge_id", "project_id"))
    projects = judgeable_projects(fair).prefetch_related(
        Prefetch("assignments", queryset=Assignment.objects.select_related("judge__user"))
    )
    by_category = {}
    for project in projects:
        rows = by_category.setdefault(project.category, [])
        judges_list = [
            {"assignment": a, "scored": (a.judge_id, project.pk) in scored}
            for a in project.assignments.all()
        ]
        rows.append(
            {
                "project": project,
                "judges": judges_list,
                "covered": len(judges_list) >= fair.judges_per_project,
                "missing": max(0, fair.judges_per_project - len(judges_list)),
            }
        )
    groups = sorted(
        by_category.items(), key=lambda kv: (kv[0] is None, kv[0].order if kv[0] else 0)
    )
    waiting = (
        Project.objects.filter(fair=fair)
        .exclude(status__in=[Project.Status.APPROVED, Project.Status.WITHDRAWN])
        .count()
    )
    load = (
        Judge.objects.filter(fair=fair)
        .select_related("user")
        .annotate(n=Count("assignments"), done=Count("scores", distinct=True))
        .order_by("-n", "user__last_name")
    )
    total = sum(len(rows) for _c, rows in groups)
    covered = sum(1 for _c, rows in groups for r in rows if r["covered"])
    return render(
        request,
        "judging/assignments.html",
        {
            "fair": fair,
            "groups": groups,
            "waiting": waiting,
            "load": load,
            "total": total,
            "covered": covered,
            "nav_active": "judges",
        },
    )


@fair_view(DIRECTOR)
@require_POST
def auto_assign_view(request):
    fair = request.fair
    report = auto_assign(fair, seed=None)
    if report.created:
        messages.success(request, f"Created {report.created} assignments.")
    elif report.projects:
        messages.info(request, "No new assignments were needed.")
    else:
        messages.info(request, "There are no cleared projects to assign yet.")
    if report.shortfalls:
        details = "; ".join(
            f"{s.project.code} needs {s.missing} more ({s.reason})" for s in report.shortfalls[:6]
        )
        more = len(report.shortfalls) - 6
        messages.warning(
            request,
            f"{len(report.shortfalls)} projects are short of judges: {details}"
            + (f"; and {more} more." if more > 0 else "."),
        )
    return redirect("judging:assignments", fair.slug)


@fair_view(DIRECTOR)
@require_POST
def clear_assignments(request):
    removed = clear_automatic(request.fair)
    messages.success(request, f"Removed {removed} automatic assignments that had no score yet.")
    return redirect("judging:assignments", request.fair.slug)


@fair_view(DIRECTOR)
def labels(request):
    fair = request.fair
    if request.GET.get("all"):
        projects = (
            Project.objects.filter(fair=fair)
            .exclude(status=Project.Status.WITHDRAWN)
            .select_related("category")
        )
    else:
        projects = judgeable_projects(fair)

    def url_for(project):
        return request.build_absolute_uri(project.board_url)

    pdf = board_labels_pdf(fair, projects.order_by("category__order", "number"), url_for)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{fair.slug}-board-labels.pdf"'
    return response


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def rubric(request):
    fair = request.fair
    instance = fair.rubrics.filter(is_default=True).first() or Rubric(fair=fair, is_default=True)
    locked = bool(instance.pk and Score.objects.filter(rubric=instance).exists())
    form = RubricForm(request.POST or None, instance=instance)
    formset = CriterionFormSet(request.POST or None, instance=instance, prefix="crit")
    if request.method == "POST":
        if locked:
            messages.error(request, "Scores exist for this rubric, so it can't be changed now.")
            return redirect("judging:rubric", fair.slug)
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                rubric_obj = form.save(commit=False)
                rubric_obj.fair = fair
                rubric_obj.is_default = True
                rubric_obj.save()
                formset.instance = rubric_obj
                formset.save()
            messages.success(request, "Rubric saved.")
            return redirect("judging:rubric", fair.slug)
    return render(
        request,
        "judging/rubric.html",
        {
            "fair": fair,
            "form": form,
            "formset": formset,
            "locked": locked,
            "max_total": instance.max_total if instance.pk else 0,
            "nav_active": "dashboard",
        },
    )
