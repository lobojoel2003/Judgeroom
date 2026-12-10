"""Who may do what at a fair.

Roles are per fair: a person can be a judge at one fair and a director at another.
Site superusers act as directors and reviewers everywhere.
"""

from __future__ import annotations

from functools import wraps

from django.apps import apps
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import get_object_or_404, render

DIRECTOR = "director"
REVIEWER = "reviewer"
JUDGE = "judge"
STUDENT = "student"

STAFF_ROLES = frozenset({DIRECTOR, REVIEWER})


def roles_for(user, fair) -> frozenset[str]:
    if not getattr(user, "is_authenticated", False) or fair is None:
        return frozenset()
    cache = user.__dict__.setdefault("_judgeroom_roles", {})
    if fair.pk in cache:
        return cache[fair.pk]
    StaffRole = apps.get_model("fairs", "StaffRole")
    Judge = apps.get_model("judging", "Judge")
    Project = apps.get_model("projects", "Project")
    roles = set(StaffRole.objects.filter(fair=fair, user=user).values_list("role", flat=True))
    if user.is_superuser:
        roles |= STAFF_ROLES
    if Judge.objects.filter(fair=fair, user=user).exists():
        roles.add(JUDGE)
    if Project.objects.filter(fair=fair, owner=user).exists():
        roles.add(STUDENT)
    cache[fair.pk] = frozenset(roles)
    return cache[fair.pk]


def forget_roles(user) -> None:
    user.__dict__.pop("_judgeroom_roles", None)


def can_review(roles) -> bool:
    return bool(roles & STAFF_ROLES)


def fair_view(*allowed: str):
    """Load ``request.fair`` from the ``slug`` URL argument and check roles.

    With no roles given the view is public. Otherwise the user needs one of the
    given roles at this fair; anonymous visitors are sent to sign in.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(request, slug, *args, **kwargs):
            Fair = apps.get_model("fairs", "Fair")
            fair = get_object_or_404(Fair, slug=slug)
            request.fair = fair
            request.roles = roles_for(request.user, fair)
            if allowed and not (request.roles & set(allowed)):
                if not request.user.is_authenticated:
                    return redirect_to_login(request.get_full_path())
                return render(
                    request,
                    "403.html",
                    {"fair": fair, "needed": sorted(allowed)},
                    status=403,
                )
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
