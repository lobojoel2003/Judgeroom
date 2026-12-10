from __future__ import annotations

import datetime as dt

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property

from judgeroom.rules.engine import Ruleset, load_ruleset


class School(models.Model):
    name = models.CharField(max_length=200)
    city = models.CharField(max_length=120, blank=True)
    region = models.CharField("state / region", max_length=120, blank=True)

    class Meta:
        ordering = ["name", "city"]
        constraints = [
            models.UniqueConstraint(fields=["name", "city"], name="unique_school_name_city")
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city})" if self.city else self.name


class Fair(models.Model):
    class Level(models.TextChoices):
        SCHOOL = "school", "School"
        DISTRICT = "district", "District"
        REGIONAL = "regional", "Regional"
        STATE = "state", "State"
        NATIONAL = "national", "National"

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.REGIONAL)
    season = models.CharField(
        max_length=20,
        help_text="Which forms rules file to use, for example 2026-27.",
    )
    affiliated = models.BooleanField(
        default=True,
        help_text=(
            "Affiliated fairs require the safety committee to clear each project's forms "
            "before it can be judged. Unaffiliated fairs clear projects on submission."
        ),
    )
    tagline = models.CharField(max_length=240, blank=True)
    location = models.CharField(max_length=200, blank=True)
    contact_email = models.EmailField(blank=True)
    fair_date = models.DateField()
    registration_deadline = models.DateField()
    paperwork_deadline = models.DateField(
        help_text="Signed forms are due to the safety committee by this date."
    )
    next_fair_name = models.CharField(
        "next-level fair",
        max_length=200,
        blank=True,
        help_text="Where winners advance to. Shown on awards slides and the hand-off file.",
    )
    judges_per_project = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    max_projects_per_judge = models.PositiveSmallIntegerField(
        default=8, validators=[MinValueValidator(1), MaxValueValidator(60)]
    )
    advance_per_category = models.PositiveSmallIntegerField(
        default=1,
        validators=[MaxValueValidator(20)],
        help_text="How many projects per category the awards suggestion marks as advancing.",
    )
    max_team_size = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(6)]
    )
    registration_open = models.BooleanField(default=True)
    judging_open = models.BooleanField(
        default=False, help_text="Judges can only submit scores while judging is open."
    )
    allow_unassigned_scoring = models.BooleanField(
        default=False,
        help_text="Let judges score boards they were not assigned to (conflicts still apply).",
    )
    results_published = models.BooleanField(
        default=False, help_text="Students see their awards on their project page."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fair_date", "name"]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("fairs:detail", args=[self.slug])

    @cached_property
    def ruleset(self) -> Ruleset:
        return load_ruleset(self.season)

    @property
    def deadlines(self) -> dict[str, dt.date | None]:
        return {
            "registration_deadline": self.registration_deadline,
            "paperwork_deadline": self.paperwork_deadline,
            "fair_date": self.fair_date,
        }

    @property
    def days_until_fair(self) -> int:
        return (self.fair_date - timezone.localdate()).days

    @property
    def registration_is_open(self) -> bool:
        return self.registration_open and timezone.localdate() <= self.registration_deadline

    def timeline(self) -> list[dict]:
        today = timezone.localdate()
        items = [
            ("Registration closes", self.registration_deadline),
            ("Signed forms due", self.paperwork_deadline),
            ("Fair day", self.fair_date),
        ]
        return [
            {"label": label, "date": date, "past": date < today, "days": (date - today).days}
            for label, date in items
        ]


class Category(models.Model):
    fair = models.ForeignKey(Fair, on_delete=models.CASCADE, related_name="categories")
    code = models.CharField(
        max_length=8,
        validators=[RegexValidator(r"^[A-Z0-9]+$", "Use capital letters and digits only.")],
        help_text="Short code printed on board labels, for example CHEM.",
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(fields=["fair", "code"], name="unique_category_code"),
        ]

    def __str__(self) -> str:
        return self.name


class StaffRole(models.Model):
    class Role(models.TextChoices):
        DIRECTOR = "director", "Fair director"
        REVIEWER = "reviewer", "Safety reviewer (SRC)"

    fair = models.ForeignKey(Fair, on_delete=models.CASCADE, related_name="staff")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fair_roles"
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["role", "user__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["fair", "user", "role"], name="unique_staff_role"),
        ]

    def __str__(self) -> str:
        return f"{self.user} — {self.get_role_display()} at {self.fair}"
