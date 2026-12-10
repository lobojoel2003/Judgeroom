"""Automatic judge assignment.

Each cleared project should be seen by ``fair.judges_per_project`` judges. The
assigner works in rounds so every project gets its first judge before any gets
its second, always picks the least-loaded eligible judge, prefers judges who
listed the project's category over generalists, never exceeds
``fair.max_projects_per_judge`` and never creates a conflicted pairing.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Exists, OuterRef, Prefetch

from judgeroom.projects.models import Project, Student

from .conflicts import find_conflicts
from .models import Assignment, Judge, Score


@dataclass
class Shortfall:
    project: Project
    missing: int
    reason: str


@dataclass
class AssignmentReport:
    created: int = 0
    projects: int = 0
    shortfalls: list[Shortfall] = field(default_factory=list)

    @property
    def fully_covered(self) -> bool:
        return not self.shortfalls


def judgeable_projects(fair):
    """Projects that can be judged: cleared by the safety committee."""
    return (
        Project.objects.filter(fair=fair, status=Project.Status.APPROVED)
        .select_related("category", "school")
        .prefetch_related(Prefetch("students", queryset=Student.objects.order_by("order")))
    )


def fair_judges(fair):
    return (
        Judge.objects.filter(fair=fair)
        .select_related("user", "school")
        .prefetch_related("categories", "declared_conflicts")
    )


@transaction.atomic
def auto_assign(fair, *, seed: int | None = 0) -> AssignmentReport:
    rng = random.Random(seed)
    target = fair.judges_per_project
    cap = fair.max_projects_per_judge
    projects = list(judgeable_projects(fair))
    judges = list(fair_judges(fair))
    report = AssignmentReport(projects=len(projects))

    existing = defaultdict(set)  # project id -> judge ids
    load = defaultdict(int)  # judge id -> assignment count
    for project_id, judge_id in Assignment.objects.filter(judge__fair=fair).values_list(
        "project_id", "judge_id"
    ):
        existing[project_id].add(judge_id)
        load[judge_id] += 1

    judge_categories = {j.pk: {c.pk for c in j.categories.all()} for j in judges}
    tiebreak = {j.pk: rng.random() for j in judges}

    eligible: dict[int, list[Judge]] = {}
    for project in projects:
        options = []
        for judge in judges:
            cats = judge_categories[judge.pk]
            if cats and project.category_id not in cats:
                continue
            if find_conflicts(judge, project):
                continue
            options.append(judge)
        eligible[project.pk] = options

    def specialist(judge, project) -> bool:
        return project.category_id in judge_categories[judge.pk]

    # Hardest-to-cover projects first, then a stable shuffle.
    order = sorted(projects, key=lambda p: (len(eligible[p.pk]), rng.random()))
    new_rows = []
    for _round in range(target):
        for project in order:
            if len(existing[project.pk]) >= target:
                continue
            candidates = [
                j
                for j in eligible[project.pk]
                if j.pk not in existing[project.pk] and load[j.pk] < cap
            ]
            if not candidates:
                continue
            choice = min(
                candidates,
                key=lambda j, p=project: (not specialist(j, p), load[j.pk], tiebreak[j.pk]),
            )
            existing[project.pk].add(choice.pk)
            load[choice.pk] += 1
            new_rows.append(Assignment(judge=choice, project=project, automatic=True))

    Assignment.objects.bulk_create(new_rows)
    report.created = len(new_rows)

    for project in projects:
        missing = target - len(existing[project.pk])
        if missing <= 0:
            continue
        if not eligible[project.pk]:
            reason = "No judge without a conflict covers this category."
        elif len(eligible[project.pk]) < target:
            reason = f"Only {len(eligible[project.pk])} eligible judge(s) for this category."
        else:
            reason = "Every eligible judge is at the per-judge limit."
        report.shortfalls.append(Shortfall(project, missing, reason))
    return report


def clear_automatic(fair) -> int:
    """Remove automatic assignments that have no score yet."""
    scored = Score.objects.filter(judge=OuterRef("judge"), project=OuterRef("project"))
    qs = Assignment.objects.filter(judge__fair=fair, automatic=True).filter(~Exists(scored))
    deleted, _ = qs.delete()
    return deleted
