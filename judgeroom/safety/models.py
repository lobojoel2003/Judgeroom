from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models


def form_upload_path(instance: RequiredForm, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:8] or ".pdf"
    return (
        f"forms/{instance.project.fair_id}/{instance.project_id}/"
        f"{instance.code}-{uuid.uuid4().hex[:12]}{ext}"
    )


class RequiredForm(models.Model):
    """One approval form a project needs, as decided by the fair's rules file."""

    class Status(models.TextChoices):
        MISSING = "missing", "Not uploaded"
        SUBMITTED = "submitted", "Waiting for review"
        APPROVED = "approved", "Approved"
        RETURNED = "returned", "Returned for changes"

    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="forms")
    code = models.CharField(max_length=12)
    title = models.CharField(max_length=200)
    reason = models.CharField(max_length=300, blank=True)
    due_key = models.CharField(max_length=40, blank=True)
    due_on = models.DateField(null=True, blank=True)
    timing = models.CharField(max_length=200, blank=True)
    signers = models.JSONField(default=list, blank=True)
    prior_approval = models.BooleanField(default=False)
    required = models.BooleanField(
        default=True,
        help_text="False when a changed answer means this uploaded form is no longer needed.",
    )
    order = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.MISSING)
    file = models.FileField(upload_to=form_upload_path, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-required", "order", "code"]
        constraints = [
            models.UniqueConstraint(fields=["project", "code"], name="unique_project_form"),
        ]

    def __str__(self) -> str:
        return f"Form {self.code} — {self.title}"

    @property
    def is_done(self) -> bool:
        return self.status == self.Status.APPROVED

    @property
    def needs_student(self) -> bool:
        return self.required and self.status in (self.Status.MISSING, self.Status.RETURNED)


class ReviewEvent(models.Model):
    """Audit trail of everything that happens to a project's safety paperwork."""

    class Kind(models.TextChoices):
        SUBMITTED = "submitted", "Submitted for review"
        UPLOADED = "uploaded", "Uploaded a form"
        FORM_APPROVED = "form_approved", "Approved a form"
        FORM_RETURNED = "form_returned", "Returned a form"
        CLEARED = "cleared", "Cleared the project"
        CHANGES = "changes", "Requested changes"
        REOPENED = "reopened", "Reopened review"
        COMMENT = "comment", "Commented"
        IMPORTED = "imported", "Imported from another fair"

    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="review_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    form_code = models.CharField(max_length=12, blank=True)
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} ({self.project.code})"
