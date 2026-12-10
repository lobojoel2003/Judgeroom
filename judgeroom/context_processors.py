from __future__ import annotations

from django.conf import settings
from django.urls import reverse

from judgeroom.fairs.access import DIRECTOR, JUDGE, REVIEWER, STUDENT
from judgeroom.version import get_build_info


def judgeroom(request):
    fair = getattr(request, "fair", None)
    roles = getattr(request, "roles", frozenset())
    nav = []
    if fair is not None:
        slug = fair.slug
        if STUDENT in roles:
            nav.append(("My project", reverse("projects:mine", args=[slug]), "projects"))
        if JUDGE in roles:
            nav.append(("Judging", reverse("judging:home", args=[slug]), "judge"))
        if roles & {DIRECTOR, REVIEWER}:
            nav.append(("Safety review", reverse("safety:queue", args=[slug]), "safety"))
        if DIRECTOR in roles:
            nav.append(("Dashboard", reverse("fairs:dashboard", args=[slug]), "dashboard"))
            nav.append(("Judges", reverse("judging:judges", args=[slug]), "judges"))
            nav.append(("Results", reverse("awards:results", args=[slug]), "results"))
    return {
        "build": get_build_info(),
        "site_name": settings.JUDGEROOM_SITE_NAME,
        "current_fair": fair,
        "fair_roles": roles,
        "fair_nav": nav,
        "is_director": DIRECTOR in roles,
        "is_reviewer": bool(roles & {DIRECTOR, REVIEWER}),
        "is_judge": JUDGE in roles,
    }
