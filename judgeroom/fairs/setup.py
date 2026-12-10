"""Starting data for a new fair, taken from the season's rules file."""

from __future__ import annotations

from django.db import transaction

from judgeroom.judging.models import Criterion, Rubric

from .models import Category, Fair


@transaction.atomic
def load_defaults(fair: Fair, *, categories: bool = True, rubric: bool = True) -> None:
    ruleset = fair.ruleset
    if categories and not fair.categories.exists():
        Category.objects.bulk_create(
            Category(fair=fair, code=c["code"], name=c["name"], order=i)
            for i, c in enumerate(ruleset.default_categories)
        )
    if rubric and not fair.rubrics.exists() and ruleset.default_rubric:
        data = ruleset.default_rubric
        r = Rubric.objects.create(fair=fair, name=data.get("name", "Rubric"), is_default=True)
        Criterion.objects.bulk_create(
            Criterion(
                rubric=r,
                name=c["name"],
                description=c.get("description", ""),
                max_points=c["max_points"],
                order=i,
            )
            for i, c in enumerate(data.get("criteria", []))
        )
