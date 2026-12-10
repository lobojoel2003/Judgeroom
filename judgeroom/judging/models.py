from __future__ import annotations

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum


class Rubric(models.Model):
    fair = models.ForeignKey("fairs.Fair", on_delete=models.CASCADE, related_name="rubrics")
    name = models.CharField(max_length=160)
    is_default = models.BooleanField(
        default=True, help_text="Used for every category that has no rubric of its own."
    )
    categories = models.ManyToManyField(
        "fairs.Category",
        blank=True,
        related_name="rubrics",
        help_text="Categories that use this rubric instead of the default.",
    )

    class Meta:
        ordering = ["-is_default", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def max_total(self) -> int:
        return self.criteria.aggregate(total=Sum("max_points"))["total"] or 0

    @classmethod
    def for_project(cls, project) -> Rubric | None:
        rubrics = cls.objects.filter(fair_id=project.fair_id)
        if project.category_id:
            specific = rubrics.filter(categories=project.category_id).first()
            if specific:
                return specific
        return rubrics.filter(is_default=True).first() or rubrics.first()


class Criterion(models.Model):
    rubric = models.ForeignKey(Rubric, on_delete=models.CASCADE, related_name="criteria")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    max_points = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name_plural = "criteria"

    def __str__(self) -> str:
        return f"{self.name} ({self.max_points})"

    @property
    def quick_values(self) -> list[int]:
        """Five evenly spaced one-tap values for the phone scoring screen."""
        m = self.max_points
        return sorted({max(1, round(m * f)) for f in (0.2, 0.4, 0.6, 0.8, 1.0)})


class Judge(models.Model):
    fair = models.ForeignKey("fairs.Fair", on_delete=models.CASCADE, related_name="judges")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="judge_profiles"
    )
    organization = models.CharField(
        max_length=200, blank=True, help_text="Employer, university or other affiliation."
    )
    school = models.ForeignKey(
        "fairs.School",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="judges",
        help_text="A school the judge works at or a child attends. Its projects are blocked.",
    )
    categories = models.ManyToManyField(
        "fairs.Category",
        blank=True,
        related_name="judges",
        help_text="Categories this judge can judge. Leave empty for a generalist.",
    )
    declared_conflicts = models.ManyToManyField(
        "projects.Project",
        blank=True,
        related_name="declared_conflict_judges",
        help_text="Projects this judge must not judge (family, mentoring, and so on).",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["user__last_name", "user__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["fair", "user"], name="unique_judge_per_fair"),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def name(self) -> str:
        return self.user.get_full_name() or self.user.email

    @property
    def email(self) -> str:
        return self.user.email


class Assignment(models.Model):
    judge = models.ForeignKey(Judge, on_delete=models.CASCADE, related_name="assignments")
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="assignments"
    )
    automatic = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["project__number", "judge__user__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["judge", "project"], name="unique_assignment"),
        ]

    def __str__(self) -> str:
        return f"{self.judge} → {self.project.code}"


class Score(models.Model):
    judge = models.ForeignKey(Judge, on_delete=models.CASCADE, related_name="scores")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="scores")
    rubric = models.ForeignKey(Rubric, on_delete=models.PROTECT, related_name="scores")
    total = models.PositiveIntegerField(default=0)
    max_total = models.PositiveIntegerField(default=0)
    comments = models.TextField(
        blank=True, help_text="Feedback for the student. Shared after the fair."
    )
    client_id = models.UUIDField(
        null=True, blank=True, help_text="Id of the last offline submission, for idempotency."
    )
    client_saved_at = models.DateTimeField(
        null=True, blank=True, help_text="When the judge pressed save on their device."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project__number", "judge__user__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["judge", "project"], name="unique_score"),
        ]

    def __str__(self) -> str:
        return f"{self.judge} scored {self.project.code}: {self.total}/{self.max_total}"

    @property
    def percent(self) -> float:
        return 100.0 * self.total / self.max_total if self.max_total else 0.0


class CriterionScore(models.Model):
    score = models.ForeignKey(Score, on_delete=models.CASCADE, related_name="items")
    criterion = models.ForeignKey(Criterion, on_delete=models.CASCADE, related_name="+")
    points = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["score", "criterion"], name="unique_criterion_score"),
        ]

    def __str__(self) -> str:
        return f"{self.criterion.name}: {self.points}"
