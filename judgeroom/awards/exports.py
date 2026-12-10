"""CSV exports for directors."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence

from django.db.models import Count, Prefetch, Q
from django.utils import timezone

from judgeroom.judging.models import Assignment, Judge, Score
from judgeroom.projects.models import Project, Student
from judgeroom.safety.models import RequiredForm

from .models import Award
from .results import fair_results


def _fmt_dt(value) -> str:
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M") if value else ""


def _fmt_num(value) -> str:
    return f"{value:.2f}" if value is not None else ""


def to_csv(header: Sequence[str], rows: Iterable[Sequence]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if v is None else _safe(v) for v in row])
    return buffer.getvalue()


def _safe(value):
    """Neutralize spreadsheet formula injection in user-entered text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _projects(fair):
    return (
        Project.objects.filter(fair=fair)
        .select_related("category", "school", "owner")
        .prefetch_related(Prefetch("students", queryset=Student.objects.order_by("order")))
        .order_by("number")
    )


def projects_csv(fair) -> str:
    header = [
        "board", "title", "category", "school", "students", "grades", "status", "risk_flags",
        "adult_sponsor", "adult_sponsor_email", "submitted_at", "cleared_at", "advances",
    ]  # fmt: skip
    ruleset = fair.ruleset
    rows = (
        [
            p.code,
            p.title,
            p.category.name if p.category else "",
            str(p.school or ""),
            "; ".join(s.full_name for s in p.students.all()),
            "; ".join(str(s.grade) for s in p.students.all()),
            p.get_status_display(),
            "; ".join(ruleset.flag_label(f) for f in p.flags),
            p.adult_sponsor_name,
            p.adult_sponsor_email,
            _fmt_dt(p.submitted_at),
            _fmt_dt(p.cleared_at),
            "yes" if p.advances else "",
        ]
        for p in _projects(fair)
    )
    return to_csv(header, rows)


def safety_csv(fair) -> str:
    header = [
        "board", "title", "project_status", "form", "form_title", "form_status",
        "prior_approval", "due_on", "uploaded_at", "reviewed_by", "reviewed_at", "reviewer_note",
    ]  # fmt: skip
    forms = (
        RequiredForm.objects.filter(project__fair=fair, required=True)
        .select_related("project__category", "reviewed_by")
        .order_by("project__number", "order")
    )
    rows = (
        [
            f.project.code,
            f.project.title,
            f.project.get_status_display(),
            f.code,
            f.title,
            f.get_status_display(),
            "yes" if f.prior_approval else "",
            f.due_on.isoformat() if f.due_on else "",
            _fmt_dt(f.uploaded_at),
            str(f.reviewed_by or ""),
            _fmt_dt(f.reviewed_at),
            f.reviewer_note,
        ]
        for f in forms
    )
    return to_csv(header, rows)


def judges_csv(fair) -> str:
    header = ["name", "email", "organization", "school", "categories", "assigned", "scored"]
    judges = (
        Judge.objects.filter(fair=fair)
        .select_related("user", "school")
        .prefetch_related("categories")
        .annotate(
            n_assigned=Count("assignments", distinct=True),
            n_scored=Count("scores", distinct=True),
        )
    )
    rows = (
        [
            j.name,
            j.email,
            j.organization,
            str(j.school or ""),
            "; ".join(c.code for c in j.categories.all()),
            j.n_assigned,
            j.n_scored,
        ]
        for j in judges
    )
    return to_csv(header, rows)


def assignments_csv(fair) -> str:
    header = ["judge", "judge_email", "board", "title", "category", "automatic", "scored"]
    scored = set(Score.objects.filter(project__fair=fair).values_list("judge_id", "project_id"))
    assignments = Assignment.objects.filter(judge__fair=fair).select_related(
        "judge__user", "project__category"
    )
    rows = (
        [
            a.judge.name,
            a.judge.email,
            a.project.code,
            a.project.title,
            a.project.category.name if a.project.category else "",
            "yes" if a.automatic else "",
            "yes" if (a.judge_id, a.project_id) in scored else "",
        ]
        for a in assignments
    )
    return to_csv(header, rows)


def scores_csv(fair) -> str:
    header = [
        "board", "title", "category", "judge", "total", "max_total", "percent",
        "normalized_percent", "criteria", "comments", "saved_at",
    ]  # fmt: skip
    results = fair_results(fair)
    normalized = results.normalization.normalized
    scores = (
        Score.objects.filter(project__fair=fair)
        .select_related("judge__user", "project__category")
        .prefetch_related("items__criterion")
    )
    rows = (
        [
            s.project.code,
            s.project.title,
            s.project.category.name if s.project.category else "",
            s.judge.name,
            s.total,
            s.max_total,
            _fmt_num(s.percent),
            _fmt_num(normalized.get(s.pk)),
            "; ".join(f"{i.criterion.name}={i.points}" for i in s.items.all()),
            s.comments,
            _fmt_dt(s.updated_at),
        ]
        for s in scores
    )
    return to_csv(header, rows)


def results_csv(fair) -> str:
    header = [
        "category", "rank", "board", "title", "students", "school", "judges",
        "raw_mean_percent", "normalized_percent", "awards", "advances",
    ]  # fmt: skip
    rows = []
    for cat in fair_results(fair).categories:
        for row in cat.rows:
            rows.append(
                [
                    cat.category.name if cat.category else "Uncategorized",
                    row.rank or "",
                    row.project.code,
                    row.project.title,
                    "; ".join(s.full_name for s in row.project.students.all()),
                    str(row.project.school or ""),
                    row.standing.judge_count if row.standing else 0,
                    _fmt_num(row.standing.raw_mean if row.standing else None),
                    _fmt_num(row.standing.normalized if row.standing else None),
                    "; ".join(a.label for a in sorted(row.awards, key=lambda a: a.sort_key)),
                    "yes" if row.project.advances else "",
                ]
            )
    return to_csv(header, rows)


def awards_for(fair):
    return (
        Award.objects.filter(fair=fair)
        .select_related("project__category", "project__school")
        .prefetch_related("project__students")
    )


def coverage(fair) -> dict[str, int]:
    """How many judgeable projects have their full complement of judges."""
    qs = Project.objects.filter(fair=fair, status=Project.Status.APPROVED).annotate(
        n_judges=Count("assignments", distinct=True),
        n_scores=Count("scores", distinct=True),
    )
    total = qs.count()
    covered = qs.filter(n_judges__gte=fair.judges_per_project).count()
    fully_scored = qs.filter(Q(n_scores__gte=fair.judges_per_project)).count()
    return {"projects": total, "covered": covered, "fully_scored": fully_scored}
