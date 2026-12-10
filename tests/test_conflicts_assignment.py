from judgeroom.judging.assignment import auto_assign, clear_automatic
from judgeroom.judging.conflicts import BLOCK, WARN, find_conflicts
from judgeroom.judging.models import Assignment
from judgeroom.judging.scoring import save_score
from judgeroom.projects.models import Project

APPROVED = Project.Status.APPROVED


def test_same_school_is_blocked(make_project, make_judge, schools):
    project = make_project(school="lincoln")
    judge = make_judge(school=schools["lincoln"])
    conflicts = find_conflicts(judge, project)
    assert [c.severity for c in conflicts] == [BLOCK]
    assert "own school" in conflicts[0].reason


def test_declared_conflict_and_sponsor_are_blocked(make_project, make_judge):
    project = make_project(sponsor_email="mentor@example.org")
    judge = make_judge(email="mentor@example.org")
    judge.declared_conflicts.add(project)
    reasons = [c.reason for c in find_conflicts(judge, project)]
    assert "Declared conflict of interest" in reasons
    assert "Judge is this project's adult sponsor" in reasons


def test_shared_last_name_is_a_warning(make_project, make_judge):
    project = make_project(students=(("Maya", "Okafor", 10),))
    judge = make_judge("David", "Okafor")
    conflicts = find_conflicts(judge, project)
    assert [c.severity for c in conflicts] == [WARN]


def test_no_conflict(make_project, make_judge, schools):
    assert find_conflicts(make_judge(school=schools["oak"]), make_project()) == []


def test_auto_assign_covers_projects_and_respects_rules(fair, make_project, make_judge, schools):
    fair.judges_per_project = 2
    fair.max_projects_per_judge = 3
    fair.save()
    chem = [make_project(category="CHEM", status=APPROVED, title=f"Chem {i}") for i in range(3)]
    phys = make_project(category="PHYS", school="oak", status=APPROVED, title="Physics")
    make_project(category="CHEM", status=Project.Status.SUBMITTED, title="Not cleared")
    conflicted = make_judge("Lin", "Coln", categories=["CHEM"], school=schools["lincoln"])
    chemists = [make_judge(f"C{i}", "Chemist", categories=["CHEM"]) for i in range(2)]
    generalist = make_judge("Gen", "Eralist")

    report = auto_assign(fair)

    assert report.projects == 4
    assert not Assignment.objects.filter(judge=conflicted).exists()  # every chem project is Lincoln
    for project in chem:
        judges = set(project.assignments.values_list("judge", flat=True))
        assert len(judges) == 2
        assert judges <= {j.pk for j in chemists} | {generalist.pk}
    # Specialists are preferred, generalists fill the gaps; PHYS has only the generalist.
    assert phys.assignments.count() == 1
    assert [s.project for s in report.shortfalls] == [phys]
    for judge in [*chemists, generalist]:
        assert judge.assignments.count() <= 3
    # Running again creates nothing new.
    assert auto_assign(fair).created == 0


def test_auto_assign_skips_warn_conflicts(fair, make_project, make_judge):
    fair.judges_per_project = 1
    fair.save()
    make_project(status=APPROVED, students=(("Ana", "Ruiz", 11),))
    relative = make_judge("Ana", "Ruiz")
    report = auto_assign(fair)
    assert report.created == 0
    assert not relative.assignments.exists()


def test_clear_automatic_keeps_scored(fair, make_project, make_judge):
    fair.judges_per_project = 1
    fair.save()
    p1 = make_project(status=APPROVED, title="One")
    p2 = make_project(status=APPROVED, title="Two", school="oak")
    judge = make_judge()
    auto_assign(fair)
    criteria = list(fair.rubrics.get().criteria.all())
    save_score(judge, p1, {c.pk: 1 for c in criteria})
    assert clear_automatic(fair) == 1
    assert Assignment.objects.filter(project=p1).exists()
    assert not Assignment.objects.filter(project=p2).exists()
