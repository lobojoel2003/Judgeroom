import json

import pytest
from django.urls import reverse

from judgeroom.awards.handoff import HandoffError, build_handoff, import_handoff
from judgeroom.awards.models import Award
from judgeroom.awards.results import fair_results, set_best_in_fair, set_place, suggest_awards
from judgeroom.awards.slides import build_slides
from judgeroom.fairs.models import Fair
from judgeroom.fairs.setup import load_defaults
from judgeroom.judging.scoring import save_score
from judgeroom.projects.models import Project

APPROVED = Project.Status.APPROVED


@pytest.fixture
def scored(fair, make_project, make_judge, assign):
    """Eight chemistry projects. A harsh judge sees "Best"; a lenient judge sees "Middle"."""
    criteria = list(fair.rubrics.get().criteria.all())
    harsh = make_judge("Harsh", "Hal")
    lenient = make_judge("Lenient", "Lou")
    titles = ["Best", "Middle", "Weak", "Other", "H1", "H2", "L1", "L2"]
    projects = {
        t: make_project(status=APPROVED, school="oak", title=t, students=((f"S{i}", f"L{i}", 10),))
        for i, t in enumerate(titles)
    }

    def score(judge, title, frac):
        assign(judge, projects[title])
        points = {c.pk: round(c.max_points * frac) for c in criteria}
        save_score(judge, projects[title], points)

    for title, frac in [("Best", 0.72), ("Other", 0.50), ("H1", 0.45), ("H2", 0.40)]:
        score(harsh, title, frac)
    for title, frac in [("Middle", 0.90), ("Weak", 0.88), ("L1", 0.86), ("L2", 0.84)]:
        score(lenient, title, frac)
    return [projects[t] for t in titles]


def test_results_rank_by_normalized_score(fair, scored):
    results = fair_results(fair)
    (cat,) = results.categories
    order = [row.project.title for row in cat.rows]
    # Raw ranking would put the lenient judge's "Middle" (90) first.
    raw_order = sorted(cat.rows, key=lambda r: -r.standing.raw_mean)
    assert raw_order[0].project.title == "Middle"
    assert order[0] == "Best"
    assert results.score_count == 8
    assert {row.judge.name for row in results.judges} == {"Harsh Hal", "Lenient Lou"}


def test_suggest_awards_fills_empty_places_only(fair, scored):
    set_place(scored[2], "1")  # the director overrides first place
    counts = suggest_awards(fair)
    places = dict(
        Award.objects.filter(place__in=["1", "2", "3"]).values_list("place", "project__title")
    )
    assert places["1"] == "Weak"
    assert "Best" in (places["2"], places["3"])
    assert counts["advanced"] == 1
    assert Project.objects.get(title="Best").advances
    assert Award.objects.filter(place="best").count() == 1


def test_set_place_moves_podium_place(fair, scored):
    set_place(scored[0], "1")
    set_place(scored[1], "1")
    assert list(Award.objects.filter(place="1").values_list("project__title", flat=True)) == [
        "Middle"
    ]
    set_place(scored[1], "")
    assert not Award.objects.filter(place="1").exists()
    set_best_in_fair(scored[0], True)
    set_best_in_fair(scored[1], True)
    assert Award.objects.get(place="best").project == scored[1]
    with pytest.raises(ValueError):
        set_place(scored[0], "gold")


def test_results_views(client, fair, director, scored):
    client.force_login(director)
    assert client.get(reverse("awards:results", args=[fair.slug])).status_code == 200
    response = client.post(
        reverse("awards:update", args=[fair.slug, scored[0].pk]),
        {"field": "place", "value": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert b"cat-" in response.content
    client.post(
        reverse("awards:update", args=[fair.slug, scored[0].pk]),
        {"field": "advances", "value": "on"},
    )
    client.post(
        reverse("awards:update", args=[fair.slug, scored[1].pk]),
        {"field": "special", "value": "Sponsor Prize"},
    )
    assert Project.objects.get(pk=scored[0].pk).advances
    assert Award.objects.filter(name="Sponsor Prize").exists()
    slides = client.get(reverse("awards:slides", args=[fair.slug]))
    assert b"Sponsor Prize" in slides.content
    pdf = client.get(reverse("awards:slides-pdf", args=[fair.slug]))
    assert pdf.content.startswith(b"%PDF")


def test_slides_reveal_first_place_last(fair, scored):
    set_place(scored[0], "1")
    set_place(scored[1], "2")
    set_place(scored[2], "hm")
    category_slide = next(s for s in build_slides(fair) if s["kind"] == "category")
    assert [e["label"] for e in category_slide["entries"]] == [
        "Honorable mention",
        "Second place",
        "First place",
    ]


@pytest.mark.parametrize(
    "kind", ["projects", "safety", "judges", "assignments", "scores", "results", "handoff"]
)
def test_csv_exports(client, fair, director, scored, kind):
    scored[0].advances = True
    scored[0].save()
    client.force_login(director)
    response = client.get(reverse("awards:csv", args=[fair.slug, kind]))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    text = response.content.decode("utf-8-sig")
    assert text.count("\n") >= 2


def test_csv_neutralizes_formulas(client, fair, director, make_project):
    make_project(title='=HYPERLINK("http://evil")')
    client.force_login(director)
    text = client.get(reverse("awards:csv", args=[fair.slug, "projects"])).content.decode()
    assert "'=HYPERLINK" in text


def test_handoff_round_trip(client, fair, director, scored, make_user):
    scored[0].advances = True
    scored[0].save()
    set_place(scored[0], "1")
    client.force_login(director)
    response = client.get(reverse("awards:handoff-json", args=[fair.slug]))
    data = json.loads(response.content)
    assert data["format"] == "judgeroom.handoff"
    (project,) = data["projects"]
    assert project["title"] == "Best"
    assert project["awards"] == ["First place, Chemistry"]
    project["students"][0]["email"] = "best.student@example.org"

    state = Fair.objects.create(
        name="State Fair",
        slug="state",
        level="state",
        season="2026-27",
        registration_deadline=fair.registration_deadline,
        paperwork_deadline=fair.paperwork_deadline,
        fair_date=fair.fair_date,
    )
    load_defaults(state)
    report = import_handoff(state, data)
    (imported,) = report.created
    assert imported.title == "Best"
    assert imported.category.code == "CHEM"
    assert imported.status == Project.Status.SUBMITTED
    assert imported.owner.email == "best.student@example.org"
    assert not imported.owner.has_usable_password()
    assert imported.forms.exists()
    # Importing twice does not duplicate.
    assert import_handoff(state, data).skipped
    assert build_handoff(fair)["projects"][0]["source_code"] == scored[0].code


def test_import_rejects_other_files(fair):
    with pytest.raises(HandoffError):
        import_handoff(fair, {"format": "something-else"})


def test_import_view(client, fair, director, scored):
    from django.core.files.uploadedfile import SimpleUploadedFile

    scored[1].advances = True
    scored[1].save()
    payload = build_handoff(fair)
    payload["projects"][0]["students"][0]["email"] = "s@example.org"
    payload["source_fair"]["name"] = "Other fair"
    client.force_login(director)
    response = client.post(
        reverse("awards:import", args=[fair.slug]),
        {"file": SimpleUploadedFile("h.json", json.dumps(payload).encode())},
    )
    assert response.status_code == 200
    assert b"Imported 1 project" in response.content


def test_winners_page_requires_publication(client, fair, director, scored):
    url = reverse("awards:winners", args=[fair.slug])
    assert client.get(url).status_code == 404
    client.force_login(director)
    assert b"Preview" in client.get(url).content
    fair.results_published = True
    fair.save()
    client.logout()
    assert client.get(url).status_code == 200
