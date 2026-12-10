from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Max
from django.urls import reverse

from judgeroom.fairs.models import Fair


class Project(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Awaiting safety review"
        CHANGES = "changes", "Changes requested"
        APPROVED = "approved", "Cleared"
        WITHDRAWN = "withdrawn", "Withdrawn"

    fair = models.ForeignKey("fairs.Fair", on_delete=models.CASCADE, related_name="projects")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="projects"
    )
    number = models.PositiveIntegerField(editable=False)
    title = models.CharField(max_length=200)
    summary = models.TextField(
        "short summary", blank=True, help_text="Two or three sentences in plain language."
    )
    category = models.ForeignKey(
        "fairs.Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="projects",
    )
    school = models.ForeignKey(
        "fairs.School", on_delete=models.SET_NULL, null=True, blank=True, related_name="projects"
    )
    adult_sponsor_name = models.CharField(max_length=160, blank=True)
    adult_sponsor_email = models.EmailField(blank=True)
    qualified_scientist_name = models.CharField(max_length=160, blank=True)
    qualified_scientist_email = models.EmailField(blank=True)
    answers = models.JSONField(default=dict, blank=True)
    answered_at = models.DateTimeField(
        null=True, blank=True, help_text="When the student last saved the safety questions."
    )
    flags = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    cleared_at = models.DateTimeField(null=True, blank=True)
    advances = models.BooleanField(default=False, help_text="Advances to the next-level fair.")
    imported_from = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["fair", "number"], name="unique_project_number"),
        ]
        indexes = [models.Index(fields=["fair", "status"])]

    def __str__(self) -> str:
        return f"{self.code} {self.title}"

    def save(self, *args, **kwargs):
        if not self.number:
            with transaction.atomic():
                # Lock the fair row so concurrent registrations get distinct numbers.
                Fair.objects.select_for_update().filter(pk=self.fair_id).first()
                last = Project.objects.filter(fair_id=self.fair_id).aggregate(m=Max("number"))
                self.number = (last["m"] or 0) + 1
                super().save(*args, **kwargs)
            return
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("projects:detail", args=[self.fair.slug, self.pk])

    @property
    def code(self) -> str:
        """Board code, for example CHEM-007. Printed on labels and encoded in QR codes."""
        prefix = self.category.code if self.category_id and self.category else "P"
        return f"{prefix}-{self.number:03d}"

    @property
    def board_url(self) -> str:
        return reverse("judging:board", args=[self.fair.slug, self.code])

    @property
    def is_cleared(self) -> bool:
        return self.status == self.Status.APPROVED

    @property
    def has_answers(self) -> bool:
        return self.answered_at is not None

    @property
    def safety_editable(self) -> bool:
        return self.status in (self.Status.DRAFT, self.Status.CHANGES)

    @property
    def student_names(self) -> str:
        return ", ".join(s.full_name for s in self.students.all())

    def flag_labels(self) -> list[str]:
        ruleset = self.fair.ruleset
        return [ruleset.flag_label(key) for key in self.flags]


class Student(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="students")
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    grade = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    email = models.EmailField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return self.full_name

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()
