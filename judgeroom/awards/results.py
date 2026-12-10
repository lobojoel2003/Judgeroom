"""Rankings, awards and advancement."""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Prefetch

from judgeroom.judging.assignment import judgeable_projects
from judgeroom.judging.models import Judge, Score
from judgeroom.judging.normalization import (
    JudgeCalibration,
    NormalizationResult,
    ProjectStanding,
    RawScore,
    normalize,
    rank,
)
from judgeroom.projects.models import Project

from .models import Award

PODIUM = ("1", "2", "3")
CATEGORY_PLACES = (*PODIUM, Award.Place.HONORABLE.value)


@dataclass
class Row:
    project: Project
    standing: ProjectStanding | None
    rank: int | None
    awards: list[Award] = field(default_factory=list)

    @property
    def place(self) -> str:
        for award in self.awards:
            if award.place in CATEGORY_PLACES:
                return award.place
        return ""

    @property
    def best_in_fair(self) -> bool:
        return any(a.place == Award.Place.BEST for a in self.awards)

    @property
    def specials(self) -> list[Award]:
        return [a for a in self.awards if a.place == Award.Place.SPECIAL]

    @property
    def adjustment(self) -> float:
        if not self.standing:
            return 0.0
        return self.standing.normalized - self.standing.raw_mean


@dataclass
class CategoryResults:
    category: object
    rows: list[Row]

    @property
    def scored(self) -> int:
        return sum(1 for r in self.rows if r.standing)


@dataclass
class JudgeRow:
    judge: Judge
    calibration: JudgeCalibration


@dataclass
class FairResults:
    normalization: NormalizationResult
    categories: list[CategoryResults]
    judges: list[JudgeRow]
    score_count: int

    def rows(self) -> list[Row]:
        return [row for cat in self.categories for row in cat.rows]

    def overall(self) -> list[Row]:
        ranked = [r for r in self.rows() if r.standing]
        return sorted(ranked, key=lambda r: -r.standing.normalized)


def fair_results(fair) -> FairResults:
    projects = list(
        judgeable_projects(fair).prefetch_related(
            Prefetch("awards", queryset=Award.objects.order_by("place"))
        )
    )
    project_ids = {p.pk for p in projects}
    scores = [
        s
        for s in Score.objects.filter(project__fair=fair).only(
            "id", "judge_id", "project_id", "total", "max_total"
        )
        if s.project_id in project_ids and s.max_total
    ]
    result = normalize(
        RawScore(judge=s.judge_id, project=s.project_id, percent=s.percent, key=s.pk)
        for s in scores
    )

    by_category: dict[int | None, list[Project]] = {}
    for project in projects:
        by_category.setdefault(project.category_id, []).append(project)

    categories = []
    category_objects = {c.pk: c for c in fair.categories.all()}
    ordered_keys = [c.pk for c in category_objects.values() if c.pk in by_category]
    if None in by_category:
        ordered_keys.append(None)
    for key in ordered_keys:
        members = by_category[key]
        standings = [result.standings[p.pk] for p in members if p.pk in result.standings]
        ranked = rank(standings)
        by_project = {s.project: s for s in ranked}
        rows = [
            Row(
                project=p,
                standing=by_project.get(p.pk),
                rank=by_project[p.pk].rank if p.pk in by_project else None,
                awards=list(p.awards.all()),
            )
            for p in members
        ]
        rows.sort(key=lambda r: (r.rank is None, r.rank or 0, r.project.number))
        categories.append(CategoryResults(category_objects.get(key), rows))

    judge_objects = {
        j.pk: j for j in Judge.objects.filter(fair=fair).select_related("user", "school")
    }
    judges = sorted(
        (
            JudgeRow(judge_objects[jid], cal)
            for jid, cal in result.judges.items()
            if jid in judge_objects
        ),
        key=lambda row: row.calibration.offset,
    )
    return FairResults(result, categories, judges, len(scores))


@transaction.atomic
def set_place(project: Project, place: str) -> None:
    """Give a project a category place (1, 2, 3, hm) or clear it with ''."""
    if place and place not in CATEGORY_PLACES:
        raise ValueError(f"Unknown place {place!r}")
    Award.objects.filter(project=project, place__in=CATEGORY_PLACES).delete()
    if not place:
        return
    if place in PODIUM:
        Award.objects.filter(
            fair_id=project.fair_id, project__category_id=project.category_id, place=place
        ).delete()
    Award.objects.create(fair_id=project.fair_id, project=project, place=place)


@transaction.atomic
def set_best_in_fair(project: Project, value: bool) -> None:
    best = Award.objects.filter(fair_id=project.fair_id, place=Award.Place.BEST)
    if value:
        best.exclude(project=project).delete()
        best.get_or_create(fair_id=project.fair_id, project=project, place=Award.Place.BEST)
    else:
        best.filter(project=project).delete()


def add_special(project: Project, name: str) -> Award:
    name = name.strip()
    if not name:
        raise ValueError("Name the special award.")
    return Award.objects.create(
        fair_id=project.fair_id, project=project, place=Award.Place.SPECIAL, name=name[:200]
    )


@transaction.atomic
def suggest_awards(fair, results: FairResults | None = None) -> dict[str, int]:
    """Fill empty places from the normalized ranking. Never overwrites a director's choice."""
    results = results or fair_results(fair)
    placed = advanced = 0
    for cat in results.categories:
        ranked = [row for row in cat.rows if row.standing]
        taken = {row.place for row in cat.rows if row.place in PODIUM}
        free_rows = [row for row in ranked if not row.place]
        for place in PODIUM:
            if place in taken or not free_rows:
                continue
            row = free_rows.pop(0)
            Award.objects.create(fair=fair, project=row.project, place=place)
            row.awards.append(Award(fair=fair, project=row.project, place=place))
            placed += 1
        if fair.advance_per_category and not any(r.project.advances for r in cat.rows):
            for row in ranked[: fair.advance_per_category]:
                row.project.advances = True
                row.project.save(update_fields=["advances", "updated_at"])
                advanced += 1
    if not Award.objects.filter(fair=fair, place=Award.Place.BEST).exists():
        overall = results.overall()
        if overall:
            Award.objects.create(fair=fair, project=overall[0].project, place=Award.Place.BEST)
            placed += 1
    return {"placed": placed, "advanced": advanced}
