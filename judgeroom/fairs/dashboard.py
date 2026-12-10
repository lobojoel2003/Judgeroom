"""Numbers and alerts for the director's dashboard."""

from __future__ import annotations

from collections import Counter

from django.db.models import Count, Prefetch, Q

from judgeroom.awards.exports import coverage
from judgeroom.judging.models import Judge, Score
from judgeroom.projects.models import Project
from judgeroom.safety.models import RequiredForm


def at_risk_projects(fair, limit: int | None = None) -> list[dict]:
    """Projects that are not cleared, most urgent first."""
    projects = (
        Project.objects.filter(fair=fair)
        .exclude(status__in=[Project.Status.APPROVED, Project.Status.WITHDRAWN])
        .select_related("category", "school")
        .prefetch_related(
            Prefetch("forms", queryset=RequiredForm.objects.filter(required=True)),
            "students",
        )
    )
    items = []
    for project in projects:
        forms = list(project.forms.all())
        missing = [f for f in forms if f.status == RequiredForm.Status.MISSING]
        returned = [f for f in forms if f.status == RequiredForm.Status.RETURNED]
        waiting = [f for f in forms if f.status == RequiredForm.Status.SUBMITTED]
        prior = [f for f in missing + returned if f.prior_approval]
        items.append(
            {
                "project": project,
                "missing": missing,
                "returned": returned,
                "waiting": waiting,
                "prior": prior,
                "urgency": (
                    -len(prior),
                    -(len(missing) + len(returned)),
                    project.status != Project.Status.DRAFT,
                    project.number,
                ),
            }
        )
    items.sort(key=lambda item: item["urgency"])
    return items[:limit] if limit else items


def dashboard_data(fair) -> dict:
    status_counts = Counter(Project.objects.filter(fair=fair).values_list("status", flat=True))
    active = sum(n for s, n in status_counts.items() if s != Project.Status.WITHDRAWN)
    cleared = status_counts.get(Project.Status.APPROVED, 0)
    forms_waiting = RequiredForm.objects.filter(
        project__fair=fair, required=True, status=RequiredForm.Status.SUBMITTED
    ).count()
    judges = Judge.objects.filter(fair=fair).count()
    cover = coverage(fair)
    scores = Score.objects.filter(project__fair=fair, project__status=Project.Status.APPROVED)
    expected_scores = cleared * fair.judges_per_project

    categories = []
    for category in fair.categories.annotate(
        n_projects=Count(
            "projects",
            filter=~Q(projects__status__in=[Project.Status.WITHDRAWN]),
            distinct=True,
        ),
        n_cleared=Count(
            "projects", filter=Q(projects__status=Project.Status.APPROVED), distinct=True
        ),
        n_judges=Count("judges", distinct=True),
    ):
        categories.append(category)
    generalists = Judge.objects.filter(fair=fair, categories__isnull=True).count()

    at_risk = at_risk_projects(fair)
    return {
        "status_counts": {s.value: status_counts.get(s.value, 0) for s in Project.Status},
        "active": active,
        "cleared": cleared,
        "cleared_pct": round(100 * cleared / active) if active else 0,
        "forms_waiting": forms_waiting,
        "judges": judges,
        "generalists": generalists,
        "coverage": cover,
        "coverage_pct": round(100 * cover["covered"] / cover["projects"])
        if cover["projects"]
        else 0,
        "scores": scores.count(),
        "expected_scores": expected_scores,
        "scores_pct": round(100 * scores.count() / expected_scores) if expected_scores else 0,
        "categories": categories,
        "at_risk": at_risk[:8],
        "at_risk_total": len(at_risk),
        "at_risk_prior": sum(1 for item in at_risk if item["prior"]),
    }
