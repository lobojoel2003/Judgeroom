"""Safety paperwork workflow.

Students answer plain questions, the fair's rules file turns the answers into a
list of required forms, students upload signed forms, and the Scientific Review
Committee (SRC) approves or returns each form before clearing the project.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from judgeroom.projects.models import Project

from .models import RequiredForm, ReviewEvent

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".heic", ".webp"}


@dataclass(frozen=True)
class Readiness:
    required: int
    approved: int
    submitted: int
    missing: int
    returned: int

    @property
    def complete(self) -> bool:
        return self.required > 0 and self.approved == self.required

    @property
    def percent(self) -> int:
        return round(100 * self.approved / self.required) if self.required else 0


def readiness(project: Project, forms=None) -> Readiness:
    forms = [f for f in (forms if forms is not None else project.forms.all()) if f.required]
    count = dict.fromkeys(RequiredForm.Status.values, 0)
    for form in forms:
        count[form.status] += 1
    return Readiness(
        required=len(forms),
        approved=count[RequiredForm.Status.APPROVED],
        submitted=count[RequiredForm.Status.SUBMITTED],
        missing=count[RequiredForm.Status.MISSING],
        returned=count[RequiredForm.Status.RETURNED],
    )


@transaction.atomic
def sync_required_forms(project: Project) -> list[RequiredForm]:
    """Bring a project's form checklist in line with its answers and the fair's rules."""
    fair = project.fair
    ruleset = fair.ruleset
    answers = ruleset.clean_answers(project.answers or {})
    project.answers = answers
    project.flags = [flag.key for flag in ruleset.flags_for(answers)]
    project.save(update_fields=["answers", "flags", "updated_at"])

    specs = {spec.code: spec for spec in ruleset.required_forms(answers, fair.deadlines)}
    existing = {form.code: form for form in project.forms.all()}

    for code, form in existing.items():
        if code not in specs:
            if form.file:
                if form.required:
                    form.required = False
                    form.save(update_fields=["required"])
            else:
                form.delete()

    for code, spec in specs.items():
        form = existing.get(code) or RequiredForm(project=project, code=code)
        form.title = spec.title
        form.reason = spec.reason
        form.due_key = spec.due_key
        form.due_on = spec.due_on
        form.timing = spec.timing
        form.signers = list(spec.signers)
        form.prior_approval = spec.prior_approval
        form.order = spec.order
        form.required = True
        form.save()

    return list(project.forms.all())


def refresh_due_dates(fair) -> int:
    """Update every form's due date after the director changes fair deadlines."""
    updated = 0
    for form in RequiredForm.objects.filter(project__fair=fair).exclude(due_key=""):
        due_on = fair.deadlines.get(form.due_key)
        if form.due_on != due_on:
            form.due_on = due_on
            form.save(update_fields=["due_on"])
            updated += 1
    return updated


def _log(project, actor, kind, message="", form_code=""):
    return ReviewEvent.objects.create(
        project=project, actor=actor, kind=kind, message=message, form_code=form_code
    )


@transaction.atomic
def submit_project(project: Project, actor) -> Project:
    if project.status not in (Project.Status.DRAFT, Project.Status.CHANGES):
        raise ValidationError("This project has already been submitted.")
    if not project.category_id:
        raise ValidationError("Choose a category before submitting.")
    if not project.students.exists():
        raise ValidationError("Add at least one student before submitting.")
    if not project.has_answers:
        raise ValidationError("Answer the safety questions before submitting.")
    sync_required_forms(project)
    now = timezone.now()
    project.submitted_at = project.submitted_at or now
    if project.fair.affiliated:
        project.status = Project.Status.SUBMITTED
        _log(project, actor, ReviewEvent.Kind.SUBMITTED)
    else:
        project.status = Project.Status.APPROVED
        project.cleared_at = now
        _log(project, actor, ReviewEvent.Kind.SUBMITTED)
        _log(project, None, ReviewEvent.Kind.CLEARED, "Cleared automatically (unaffiliated fair).")
    project.save(update_fields=["status", "submitted_at", "cleared_at", "updated_at"])
    return project


def validate_upload(uploaded) -> None:
    ext = Path(uploaded.name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValidationError("Upload a PDF or a photo (PNG, JPG, HEIC or WebP).")
    limit = settings.JUDGEROOM_MAX_FORM_UPLOAD_MB * 1024 * 1024
    if uploaded.size > limit:
        raise ValidationError(
            f"That file is too large. The limit is {settings.JUDGEROOM_MAX_FORM_UPLOAD_MB} MB."
        )


@transaction.atomic
def upload_form(form: RequiredForm, uploaded, actor) -> RequiredForm:
    project = form.project
    if project.status == Project.Status.WITHDRAWN:
        raise ValidationError("This project was withdrawn.")
    if form.status == RequiredForm.Status.APPROVED:
        raise ValidationError("This form is already approved. Ask the committee to return it.")
    validate_upload(uploaded)
    old = form.file.name if form.file else None
    form.file.save(uploaded.name, uploaded, save=False)
    form.original_filename = Path(uploaded.name).name[:255]
    form.uploaded_at = timezone.now()
    form.status = RequiredForm.Status.SUBMITTED
    form.save()
    if old and old != form.file.name:
        form.file.storage.delete(old)
    _log(project, actor, ReviewEvent.Kind.UPLOADED, form.original_filename, form.code)
    return form


@transaction.atomic
def review_form(form: RequiredForm, reviewer, *, approve: bool, note: str = "") -> RequiredForm:
    if approve and not form.file:
        raise ValidationError("Nothing has been uploaded for this form yet.")
    if not approve and not note.strip():
        raise ValidationError("Tell the student what to fix.")
    form.status = RequiredForm.Status.APPROVED if approve else RequiredForm.Status.RETURNED
    form.reviewed_by = reviewer
    form.reviewed_at = timezone.now()
    form.reviewer_note = note.strip()
    form.save()
    kind = ReviewEvent.Kind.FORM_APPROVED if approve else ReviewEvent.Kind.FORM_RETURNED
    _log(form.project, reviewer, kind, form.reviewer_note, form.code)
    project = form.project
    if not approve and project.status == Project.Status.APPROVED:
        project.status = Project.Status.CHANGES
        project.cleared_at = None
        project.save(update_fields=["status", "cleared_at", "updated_at"])
    return form


@transaction.atomic
def clear_project(project: Project, reviewer, message: str = "") -> Project:
    state = readiness(project)
    if not state.complete:
        raise ValidationError(
            "Every required form must be approved before the project can be cleared."
        )
    project.status = Project.Status.APPROVED
    project.cleared_at = timezone.now()
    project.save(update_fields=["status", "cleared_at", "updated_at"])
    _log(project, reviewer, ReviewEvent.Kind.CLEARED, message.strip())
    return project


@transaction.atomic
def request_changes(project: Project, reviewer, message: str) -> Project:
    if not message.strip():
        raise ValidationError("Explain what the student needs to change.")
    project.status = Project.Status.CHANGES
    project.cleared_at = None
    project.save(update_fields=["status", "cleared_at", "updated_at"])
    _log(project, reviewer, ReviewEvent.Kind.CHANGES, message.strip())
    return project


def comment(project: Project, actor, message: str) -> ReviewEvent:
    if not message.strip():
        raise ValidationError("Write a comment first.")
    return _log(project, actor, ReviewEvent.Kind.COMMENT, message.strip())
