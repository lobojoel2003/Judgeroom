import pytest

from judgeroom.judging.normalization import RawScore, normalize, rank


def scores_for(judge, bias, qualities):
    return [RawScore(judge, project, q + bias) for project, q in qualities.items()]


def test_harsh_and_lenient_judges_even_out():
    # Two panels see different projects of identical underlying quality.
    # Panel A is harsh (-15), panel B is lenient (+15).
    qualities_a = {"A1": 60, "A2": 70, "A3": 80, "A4": 90}
    qualities_b = {"B1": 60, "B2": 70, "B3": 80, "B4": 90}
    raw = scores_for("harsh", -15, qualities_a) + scores_for("lenient", 15, qualities_b)
    result = normalize(raw, prior_weight=0)
    s = result.standings
    # Raw scores favor the lenient panel by 30 points...
    assert s["B1"].raw_mean - s["A1"].raw_mean == pytest.approx(30)
    # ...normalized scores put equal projects level.
    for a, b in [("A1", "B1"), ("A2", "B2"), ("A3", "B3"), ("A4", "B4")]:
        assert s[a].normalized == pytest.approx(s[b].normalized, abs=1e-6)
    assert result.judges["harsh"].offset < 0 < result.judges["lenient"].offset


def test_normalization_preserves_each_judges_order():
    raw = scores_for("j1", 0, {"p1": 50, "p2": 65, "p3": 80}) + scores_for(
        "j2", 5, {"p4": 40, "p5": 90}
    )
    result = normalize(raw)
    s = result.standings
    assert s["p1"].normalized < s["p2"].normalized < s["p3"].normalized
    assert s["p4"].normalized < s["p5"].normalized


def test_single_score_judge_is_shrunk_not_erased():
    raw = [
        *scores_for("many", 0, {f"p{i}": 50 + 5 * i for i in range(8)}),
        RawScore("once", "solo", 95),
    ]
    result = normalize(raw, prior_weight=2)
    solo = result.standings["solo"].normalized
    assert result.fair_mean < solo < 95  # still above average, pulled toward the mean


def test_identical_scores_are_left_alone():
    raw = [RawScore("j", f"p{i}", 70) for i in range(4)]
    result = normalize(raw)
    assert all(st.normalized == pytest.approx(70) for st in result.standings.values())


def test_empty_input():
    result = normalize([])
    assert result.standings == {}
    assert result.fair_mean == 0


def test_rank_handles_ties():
    raw = [
        RawScore("j", "a", 80),
        RawScore("j", "b", 80),
        RawScore("j", "c", 60),
    ]
    ordered = rank(normalize(raw).standings.values())
    assert [s.rank for s in ordered] == [1, 1, 3]
    assert ordered[-1].project == "c"


def test_values_stay_in_range():
    raw = scores_for("a", 0, {"x": 0, "y": 100}) + scores_for("b", 0, {"z": 99, "w": 100})
    result = normalize(raw)
    assert all(0 <= v <= 100 for v in result.normalized.values())
