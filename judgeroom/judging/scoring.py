"""Saving judges' scores, from the phone form or the offline sync queue."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from django.db import transaction

from judgeroom.projects.models import Project

from .conflicts import Conflict, find_conflicts
from .models import Assignment, CriterionScore, Rubric, Score


class ScoreError(Exception):
    """A score that can never be accepted (retrying will not help)."""


@dataclass
class Gate:
    allowed: bool
    reason: str = ""
    conflicts: list[Conflict] = field(default_factory=list)
    assigned: bool = False

    @property
    def warnings(self) -> list[Conflict]:
        return [c for c in self.conflicts if not c.blocks]


def scoring_gate(judge, project: Project) -> Gate:
    """Decide whether a judge may score a project right now, and why not."""
    fair = project.fair
    conflicts = find_conflicts(judge, project)
    assigned = Assignment.objects.filter(judge=judge, project=project).exists()
    blocking = [c for c in conflicts if c.blocks]
    if blocking:
        return Gate(False, blocking[0].reason, conflicts, assigned)
    if project.status != Project.Status.APPROVED:
        return Gate(False, "This project has not been cleared by the safety committee.", conflicts)
    if not assigned and not fair.allow_unassigned_scoring:
        return Gate(False, "You are not assigned to this project.", conflicts, assigned)
    if not assigned:
        # Walk-up judging: the director allows it, but soft conflicts still stop it.
        if conflicts:
            return Gate(False, conflicts[0].reason, conflicts, assigned)
        if (
            judge.categories.exists()
            and not judge.categories.filter(pk=project.category_id).exists()
        ):
            return Gate(False, "This project is outside your judging categories.", conflicts)
    if not fair.judging_open:
        return Gate(False, "Judging is closed right now.", conflicts, assigned)
    return Gate(True, "", conflicts, assigned)


@dataclass
class SaveResult:
    score: Score
    status: str  # saved | duplicate | stale


def save_score(
    judge,
    project: Project,
    points: dict,
    comments: str = "",
    *,
    client_id: uuid.UUID | str | None = None,
    client_saved_at=None,
) -> SaveResult:
    gate = scoring_gate(judge, project)
    if not gate.allowed:
        raise ScoreError(gate.reason)
    rubric = Rubric.for_project(project)
    if rubric is None:
        raise ScoreError("This fair has no rubric yet. Ask the fair director.")
    criteria = list(rubric.criteria.all())
    if not criteria:
        raise ScoreError("The rubric has no criteria yet. Ask the fair director.")

    clean: dict[int, int] = {}
    for criterion in criteria:
        raw = points.get(criterion.pk, points.get(str(criterion.pk)))
        if raw in (None, ""):
            raise ScoreError(f"Score every criterion ({criterion.name} is missing).")
        try:
            value = int(raw)
        except (TypeError, ValueError) as exc:
            raise ScoreError(f"{criterion.name}: enter a whole number.") from exc
        if not 0 <= value <= criterion.max_points:
            raise ScoreError(f"{criterion.name}: score between 0 and {criterion.max_points}.")
        clean[criterion.pk] = value

    if client_id is not None and not isinstance(client_id, uuid.UUID):
        try:
            client_id = uuid.UUID(str(client_id))
        except ValueError as exc:
            raise ScoreError("Invalid submission id.") from exc

    with transaction.atomic():
        score = Score.objects.select_for_update().filter(judge=judge, project=project).first()
        if score is not None:
            if client_id is not None and score.client_id == client_id:
                return SaveResult(score, "duplicate")
            if (
                client_saved_at is not None
                and score.client_saved_at is not None
                and client_saved_at < score.client_saved_at
            ):
                return SaveResult(score, "stale")
        else:
            score = Score(judge=judge, project=project)
        score.rubric = rubric
        score.total = sum(clean.values())
        score.max_total = sum(c.max_points for c in criteria)
        score.comments = (comments or "").strip()[:5000]
        score.client_id = client_id
        score.client_saved_at = client_saved_at
        score.save()
        existing = {item.criterion_id: item for item in score.items.all()}
        for criterion_id, value in clean.items():
            item = existing.pop(criterion_id, None)
            if item is None:
                CriterionScore.objects.create(score=score, criterion_id=criterion_id, points=value)
            elif item.points != value:
                item.points = value
                item.save(update_fields=["points"])
        for stale_item in existing.values():
            stale_item.delete()
    return SaveResult(score, "saved")
