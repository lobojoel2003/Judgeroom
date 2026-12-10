from __future__ import annotations

import json

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_http_methods, require_POST

from judgeroom.fairs.access import DIRECTOR, fair_view
from judgeroom.projects.models import Project

from . import exports, handoff, results
from .models import Award
from .slides import build_slides, slides_pdf

CSV_EXPORTS = {
    "projects": (
        "Projects", "Every registered project with status and risk areas.", exports.projects_csv
    ),
    "safety": ("Safety forms", "One row per required form with review status.", exports.safety_csv),
    "judges": ("Judges", "Judges with categories, assignments and scores.", exports.judges_csv),
    "assignments": ("Assignments", "Which judge sees which board.", exports.assignments_csv),
    "scores": (
        "Scores", "Every score with criterion points and normalized value.", exports.scores_csv
    ),
    "results": ("Results", "Rankings per category with awards.", exports.results_csv),
    "handoff": (
        "Hand-off (CSV)", "Advancing projects for the next-level fair.", handoff.handoff_csv
    ),
}  # fmt: skip


@fair_view(DIRECTOR)
def results_view(request):
    fair = request.fair
    data = results.fair_results(fair)
    return render(
        request,
        "awards/results.html",
        {
            "fair": fair,
            "r": data,
            "places": [("", "—"), ("1", "1st"), ("2", "2nd"), ("3", "3rd"), ("hm", "HM")],
            "nav_active": "results",
        },
    )


@fair_view(DIRECTOR)
@require_POST
def update_project(request, project_id):
    """HTMX: change a project's place, best-in-fair or advancement and re-render its row."""
    fair = request.fair
    project = get_object_or_404(Project, pk=project_id, fair=fair)
    field = request.POST.get("field")
    if field == "place":
        place = request.POST.get("value", "")
        try:
            results.set_place(project, place)
        except ValueError as exc:
            return HttpResponse(str(exc), status=400)
    elif field == "advances":
        project.advances = request.POST.get("value") == "on"
        project.save(update_fields=["advances", "updated_at"])
    elif field == "best":
        results.set_best_in_fair(project, request.POST.get("value") == "on")
    elif field == "special":
        try:
            results.add_special(project, request.POST.get("value", ""))
        except ValueError as exc:
            messages.error(request, str(exc))
    else:
        return HttpResponse("Unknown field", status=400)

    if not request.headers.get("HX-Request"):
        return redirect("awards:results", fair.slug)
    # A podium change can move a place away from another row, so refresh the category.
    data = results.fair_results(fair)
    category = next(
        (c for c in data.categories if any(r.project.pk == project.pk for r in c.rows)), None
    )
    html = render_to_string(
        "awards/_category.html",
        {
            "fair": fair,
            "cat": category,
            "places": [("", "—"), ("1", "1st"), ("2", "2nd"), ("3", "3rd"), ("hm", "HM")],
        },
        request=request,
    )
    response = HttpResponse(html)
    if field == "best":
        response["HX-Refresh"] = "true"
    return response


@fair_view(DIRECTOR)
@require_POST
def delete_award(request, award_id):
    award = get_object_or_404(Award, pk=award_id, fair=request.fair)
    award.delete()
    messages.success(request, f"Removed “{award.label}”.")
    return redirect("awards:results", request.fair.slug)


@fair_view(DIRECTOR)
@require_POST
def suggest(request):
    counts = results.suggest_awards(request.fair)
    messages.success(
        request,
        f"Filled {counts['placed']} empty places and marked {counts['advanced']} projects "
        "as advancing. Review them before the ceremony.",
    )
    return redirect("awards:results", request.fair.slug)


@fair_view(DIRECTOR)
def slides(request):
    fair = request.fair
    return render(request, "awards/slides.html", {"fair": fair, "slides": build_slides(fair)})


@fair_view(DIRECTOR)
def slides_pdf_view(request):
    fair = request.fair
    response = HttpResponse(slides_pdf(fair), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{fair.slug}-awards.pdf"'
    return response


@fair_view(DIRECTOR)
def export_index(request):
    fair = request.fair
    return render(
        request,
        "awards/exports.html",
        {
            "fair": fair,
            "exports": [(k, v[0], v[1]) for k, v in CSV_EXPORTS.items()],
            "advancing": Project.objects.filter(fair=fair, advances=True).count(),
            "nav_active": "results",
        },
    )


@fair_view(DIRECTOR)
def export_csv(request, kind):
    if kind not in CSV_EXPORTS:
        raise Http404
    fair = request.fair
    body = CSV_EXPORTS[kind][2](fair)
    response = HttpResponse("﻿" + body, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{fair.slug}-{kind}.csv"'
    return response


@fair_view(DIRECTOR)
def export_handoff_json(request):
    fair = request.fair
    data = handoff.build_handoff(fair)
    response = HttpResponse(
        json.dumps(data, indent=2, ensure_ascii=False), content_type="application/json"
    )
    response["Content-Disposition"] = f'attachment; filename="{fair.slug}-handoff.json"'
    return response


@fair_view(DIRECTOR)
@require_http_methods(["GET", "POST"])
def import_view(request):
    fair = request.fair
    report = None
    if request.method == "POST":
        uploaded = request.FILES.get("file")
        if not uploaded:
            messages.error(request, "Choose a hand-off file (.json).")
        else:
            try:
                data = json.loads(uploaded.read().decode("utf-8-sig"))
                report = handoff.import_handoff(fair, data, actor=request.user)
            except (ValueError, UnicodeDecodeError) as exc:
                messages.error(request, f"Couldn't import that file: {exc}")
            else:
                messages.success(request, f"Imported {len(report.created)} projects.")
    return render(
        request,
        "awards/import.html",
        {"fair": fair, "report": report, "nav_active": "results"},
    )


@fair_view()
def winners(request):
    fair = request.fair
    if not fair.results_published and DIRECTOR not in request.roles:
        raise Http404
    return render(
        request,
        "awards/winners.html",
        {"fair": fair, "slides": build_slides(fair), "preview": not fair.results_published},
    )
