"""Conflict-of-interest checks between judges and projects.

``block`` conflicts are enforced everywhere: automatic assignment skips them,
manual assignment refuses them and a judge scanning the board's QR code is
stopped. ``warn`` conflicts (a shared last name) are skipped by automatic
assignment and shown to the judge, who can still score if the director assigned
them deliberately.
"""

from __future__ import annotations

from dataclasses import dataclass

BLOCK = "block"
WARN = "warn"


@dataclass(frozen=True)
class Conflict:
    severity: str
    reason: str

    @property
    def blocks(self) -> bool:
        return self.severity == BLOCK


def find_conflicts(judge, project) -> list[Conflict]:
    """Return every conflict between a judge and a project.

    Uses prefetched ``declared_conflicts`` and ``students`` when available, so
    callers checking many pairs should prefetch them.
    """
    conflicts: list[Conflict] = []
    if judge.school_id and judge.school_id == project.school_id:
        conflicts.append(Conflict(BLOCK, f"Judge's own school ({project.school.name})"))

    declared_ids = _declared_ids(judge)
    if project.pk in declared_ids:
        conflicts.append(Conflict(BLOCK, "Declared conflict of interest"))

    email = (judge.user.email or "").lower()
    if email:
        if email == (project.adult_sponsor_email or "").lower():
            conflicts.append(Conflict(BLOCK, "Judge is this project's adult sponsor"))
        if email == (project.qualified_scientist_email or "").lower():
            conflicts.append(Conflict(BLOCK, "Judge is this project's qualified scientist"))
        if any(email == (s.email or "").lower() for s in project.students.all()):
            conflicts.append(Conflict(BLOCK, "Judge is a student on this project"))

    last_name = (judge.user.last_name or "").strip().lower()
    if last_name:
        for student in project.students.all():
            if student.last_name.strip().lower() == last_name:
                conflicts.append(
                    Conflict(WARN, f"Shares a last name with student {student.full_name}")
                )
                break
    return conflicts


def _declared_ids(judge) -> set[int]:
    cache = judge.__dict__.get("_declared_ids")
    if cache is None:
        cache = {p.pk for p in judge.declared_conflicts.all()}
        judge.__dict__["_declared_ids"] = cache
    return cache


def blocking(conflicts: list[Conflict]) -> list[Conflict]:
    return [c for c in conflicts if c.blocks]
