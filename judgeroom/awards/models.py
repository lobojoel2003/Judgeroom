from __future__ import annotations

from django.db import models


class Award(models.Model):
    class Place(models.TextChoices):
        FIRST = "1", "First place"
        SECOND = "2", "Second place"
        THIRD = "3", "Third place"
        HONORABLE = "hm", "Honorable mention"
        BEST = "best", "Best in fair"
        SPECIAL = "special", "Special award"

    PLACE_ORDER = {"best": 0, "1": 1, "2": 2, "3": 3, "hm": 4, "special": 5}

    fair = models.ForeignKey("fairs.Fair", on_delete=models.CASCADE, related_name="awards")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="awards")
    place = models.CharField(max_length=10, choices=Place.choices)
    name = models.CharField(
        max_length=200, blank=True, help_text="Name of a special award, or its sponsor."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["project__category__order", "place"]

    def __str__(self) -> str:
        return f"{self.label} — {self.project.code}"

    @property
    def label(self) -> str:
        if self.place == self.Place.SPECIAL:
            return self.name or "Special award"
        if self.place == self.Place.BEST:
            return "Best in fair"
        category = self.project.category.name if self.project.category_id else ""
        return f"{self.get_place_display()}, {category}" if category else self.get_place_display()

    @property
    def sort_key(self) -> int:
        return self.PLACE_ORDER.get(self.place, 9)
