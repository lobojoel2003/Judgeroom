from __future__ import annotations

import json

from django.conf import settings
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from judgeroom.fairs.access import roles_for
from judgeroom.fairs.models import Fair
from judgeroom.rules.engine import available_seasons
from judgeroom.version import get_build_info


def home(request):
    fairs = list(Fair.objects.all())
    mine = []
    if request.user.is_authenticated:
        for fair in fairs:
            roles = roles_for(request.user, fair)
            if roles:
                mine.append({"fair": fair, "roles": sorted(roles)})
    open_fairs = [f for f in fairs if f.registration_is_open]
    return render(
        request,
        "home.html",
        {"mine": mine, "open_fairs": open_fairs, "all_fairs": fairs},
    )


def about(request):
    return render(request, "about.html", {"seasons": available_seasons()})


@never_cache
@require_GET
def healthz(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        database = "ok"
    except Exception:  # pragma: no cover - reported, not raised
        database = "unavailable"
    data = {"status": "ok" if database == "ok" else "degraded", "database": database}
    data.update(get_build_info().as_dict())
    return JsonResponse(data, status=200 if database == "ok" else 503)


@require_GET
def service_worker(request):
    build = get_build_info()
    precache = [
        static("judgeroom/css/app.css"),
        static("judgeroom/js/htmx.min.js"),
        static("judgeroom/js/app.js"),
        static("judgeroom/js/judge.js"),
        static("judgeroom/img/logo.svg"),
        reverse("offline"),
    ]
    body = render_to_string(
        "sw.js",
        {
            "cache_version": build.full,
            "cache_version_json": json.dumps(build.full),
            "precache_json": json.dumps(precache),
        },
    )
    response = HttpResponse(body, content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/"
    return response


@require_GET
def manifest(request):
    return JsonResponse(
        {
            "name": settings.JUDGEROOM_SITE_NAME,
            "short_name": "Judgeroom",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#f6f7f4",
            "theme_color": "#0e7c66",
            "icons": [
                {
                    "src": static("judgeroom/img/icon-192.png"),
                    "sizes": "192x192",
                    "type": "image/png",
                },
                {
                    "src": static("judgeroom/img/icon-512.png"),
                    "sizes": "512x512",
                    "type": "image/png",
                },
            ],
        },
        content_type="application/manifest+json",
    )


def offline(request):
    return render(request, "offline.html")


def not_found(request, exception=None):
    return render(request, "404.html", status=404)
