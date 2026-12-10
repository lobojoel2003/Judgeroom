import datetime as dt

import pytest

from judgeroom.rules.engine import (
    RulesError,
    available_seasons,
    condition_keys,
    evaluate,
    load_ruleset,
    parse_ruleset,
    validate_all,
)


@pytest.fixture
def ruleset():
    return load_ruleset("2026-27")


def codes(forms):
    return [f.code for f in forms]


def test_every_rules_file_is_valid():
    results = validate_all()
    assert results, "no rules files found"
    assert all(error is None for error in results.values()), results


def test_seasons_listed():
    assert "2026-27" in available_seasons()


def test_baseline_forms_for_a_simple_project(ruleset):
    forms = ruleset.required_forms({})
    assert codes(forms) == ["1", "1A", "RP", "1B", "ABS"]
    assert not any(f.prior_approval for f in forms)


def test_human_participants_need_irb_form(ruleset):
    forms = codes(ruleset.required_forms({"humans": True}))
    assert "4" in forms
    assert "2" not in forms  # minimal risk: no qualified scientist required


def test_more_than_minimal_risk_needs_qualified_scientist(ruleset):
    forms = codes(ruleset.required_forms({"humans": True, "humans_risk": True}))
    assert {"2", "4"} <= set(forms)


def test_follow_up_answer_ignored_when_parent_is_no(ruleset):
    cleaned = ruleset.clean_answers({"humans": False, "humans_risk": True})
    assert cleaned["humans_risk"] is False
    assert "2" not in codes(ruleset.required_forms({"humans_risk": True}))


@pytest.mark.parametrize(
    ("answers", "expected", "absent"),
    [
        ({"vertebrates": True}, {"5A"}, {"5B", "1C"}),
        ({"vertebrates": True, "institution": True}, {"5B", "1C", "2"}, {"5A"}),
        ({"microorganisms": True}, {"6A"}, {"6B"}),
        ({"tissues": True}, {"6A", "6B", "2"}, set()),
        ({"dna": True}, {"6A", "2"}, set()),
        ({"hazardous": True}, {"3"}, {"2"}),
        ({"hazardous": True, "hazardous_regulated": True}, {"3", "2"}, set()),
        ({"continuation": True}, {"7"}, set()),
    ],
)
def test_form_matrix(ruleset, answers, expected, absent):
    forms = set(codes(ruleset.required_forms(answers)))
    assert expected <= forms
    assert not (absent & forms)


def test_due_dates_come_from_fair_deadlines(ruleset):
    deadlines = {
        "registration_deadline": dt.date(2027, 2, 1),
        "paperwork_deadline": dt.date(2027, 2, 15),
        "fair_date": dt.date(2027, 3, 6),
    }
    forms = {f.code: f for f in ruleset.required_forms({"humans": True}, deadlines)}
    assert forms["4"].due_on == dt.date(2027, 2, 15)
    assert forms["4"].prior_approval
    assert forms["ABS"].due_on == dt.date(2027, 3, 6)


def test_flags_summarize_risk_areas(ruleset):
    keys = [f.key for f in ruleset.flags_for({"dna": True, "humans": True})]
    assert keys == ["humans", "phba"]


def test_visible_questions_hide_follow_ups(ruleset):
    hidden = {q.key for q in ruleset.visible_questions({})}
    assert "humans_risk" not in hidden
    shown = {q.key for q in ruleset.visible_questions({"humans": "yes"})}
    assert "humans_risk" in shown


def test_condition_evaluation():
    answers = {"a": True, "b": False}
    assert evaluate("always", answers)
    assert evaluate({"all": ["a", {"not": "b"}]}, answers)
    assert evaluate({"any": ["b", "a"]}, answers)
    assert not evaluate({"all": ["a", "b"]}, answers)
    assert condition_keys({"any": ["a", {"not": "c"}]}) == {"a", "c"}
    with pytest.raises(RulesError):
        evaluate({"xor": ["a"]}, answers)


def test_parse_reports_every_problem():
    data = {
        "schema_version": 1,
        "season": "x",
        "questions": [{"key": "q", "prompt": "Q?"}, {"key": "q", "prompt": "Again?"}],
        "forms": [
            {"code": "1", "title": "One", "when": "missing", "reason": "r"},
            {"code": "1", "title": "Dup", "when": "q", "reason": "r", "due": "someday"},
        ],
    }
    with pytest.raises(RulesError) as exc:
        parse_ruleset(data)
    message = str(exc.value)
    assert "duplicate question key 'q'" in message
    assert "unknown question 'missing'" in message
    assert "duplicate form code '1'" in message
    assert "due must be one of" in message


def test_missing_season_file():
    with pytest.raises(RulesError):
        load_ruleset("1999-00")
