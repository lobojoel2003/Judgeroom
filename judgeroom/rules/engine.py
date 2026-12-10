"""Forms rules engine.

A *ruleset* is a YAML file in ``judgeroom/rules/data`` that lists the plain
questions students answer, the risk flags shown to the safety committee, and
which approval forms each combination of answers requires. The engine is pure
Python (no database access) so it is easy to test and to validate in CI.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from django.conf import settings

DUE_KEYS = ("registration_deadline", "paperwork_deadline", "fair_date")
SUPPORTED_SCHEMA_VERSIONS = {1}


class RulesError(ValueError):
    """Raised when a rules file is missing or invalid."""


Condition = Any  # bool | str | dict[str, Any]


@dataclass(frozen=True)
class Question:
    key: str
    prompt: str
    help: str = ""
    show_if: Condition = None

    def is_visible(self, answers: Mapping[str, bool]) -> bool:
        return self.show_if is None or evaluate(self.show_if, answers)


@dataclass(frozen=True)
class Flag:
    key: str
    label: str
    when: Condition


@dataclass(frozen=True)
class FormRule:
    code: str
    title: str
    when: Condition
    reason: str
    due: str
    timing: str = ""
    signers: tuple[str, ...] = ()
    prior_approval: bool = False


@dataclass(frozen=True)
class RequiredFormSpec:
    """A form a particular project needs, with its concrete due date."""

    code: str
    title: str
    reason: str
    due_key: str
    due_on: dt.date | None
    timing: str
    signers: tuple[str, ...]
    prior_approval: bool
    order: int


@dataclass(frozen=True)
class Ruleset:
    season: str
    title: str
    source_name: str = ""
    source_url: str = ""
    questions: tuple[Question, ...] = ()
    flags: tuple[Flag, ...] = ()
    forms: tuple[FormRule, ...] = ()
    default_categories: tuple[dict[str, str], ...] = ()
    default_rubric: dict[str, Any] = field(default_factory=dict)

    @property
    def question_keys(self) -> list[str]:
        return [q.key for q in self.questions]

    def clean_answers(self, answers: Mapping[str, Any]) -> dict[str, bool]:
        """Keep known keys, coerce to bool and drop answers to hidden follow-ups."""
        cleaned = {q.key: _truthy(answers.get(q.key)) for q in self.questions}
        # Follow-up questions are only meaningful when their parent is "yes".
        # Iterate so chained follow-ups resolve regardless of declaration order.
        for _ in range(len(self.questions)):
            changed = False
            for q in self.questions:
                if cleaned[q.key] and not q.is_visible(cleaned):
                    cleaned[q.key] = False
                    changed = True
            if not changed:
                break
        return cleaned

    def visible_questions(self, answers: Mapping[str, Any]) -> list[Question]:
        cleaned = self.clean_answers(answers)
        return [q for q in self.questions if q.is_visible(cleaned)]

    def flags_for(self, answers: Mapping[str, Any]) -> list[Flag]:
        cleaned = self.clean_answers(answers)
        return [f for f in self.flags if evaluate(f.when, cleaned)]

    def flag_label(self, key: str) -> str:
        for flag in self.flags:
            if flag.key == key:
                return flag.label
        return key

    def required_forms(
        self, answers: Mapping[str, Any], deadlines: Mapping[str, dt.date | None] | None = None
    ) -> list[RequiredFormSpec]:
        cleaned = self.clean_answers(answers)
        deadlines = deadlines or {}
        result = []
        for order, rule in enumerate(self.forms):
            if evaluate(rule.when, cleaned):
                result.append(
                    RequiredFormSpec(
                        code=rule.code,
                        title=rule.title,
                        reason=rule.reason,
                        due_key=rule.due,
                        due_on=deadlines.get(rule.due),
                        timing=rule.timing,
                        signers=rule.signers,
                        prior_approval=rule.prior_approval,
                        order=order,
                    )
                )
        return result

    def form(self, code: str) -> FormRule | None:
        for rule in self.forms:
            if rule.code == code:
                return rule
        return None


def _truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "y"}
    return bool(value)


def evaluate(condition: Condition, answers: Mapping[str, bool]) -> bool:
    """Evaluate a condition from a rules file against cleaned answers."""
    if condition is True or condition == "always":
        return True
    if condition is False or condition is None or condition == "never":
        return False
    if isinstance(condition, str):
        return bool(answers.get(condition, False))
    if isinstance(condition, Mapping) and len(condition) == 1:
        ((op, value),) = condition.items()
        if op == "all":
            return all(evaluate(c, answers) for c in value)
        if op == "any":
            return any(evaluate(c, answers) for c in value)
        if op == "not":
            return not evaluate(value, answers)
    raise RulesError(f"Unrecognised condition: {condition!r}")


def condition_keys(condition: Condition) -> set[str]:
    """Return every question key a condition refers to."""
    if condition in (True, False, None, "always", "never"):
        return set()
    if isinstance(condition, str):
        return {condition}
    if isinstance(condition, Mapping) and len(condition) == 1:
        ((op, value),) = condition.items()
        if op in ("all", "any"):
            if not isinstance(value, list):
                raise RulesError(f"'{op}' needs a list, got {value!r}")
            keys: set[str] = set()
            for item in value:
                keys |= condition_keys(item)
            return keys
        if op == "not":
            return condition_keys(value)
    raise RulesError(f"Unrecognised condition: {condition!r}")


def parse_ruleset(data: Mapping[str, Any], *, name: str = "<memory>") -> Ruleset:
    """Build and validate a :class:`Ruleset` from parsed YAML data."""
    errors: list[str] = []

    def need(mapping: Mapping[str, Any], key: str, where: str) -> Any:
        if key not in mapping or mapping[key] in (None, ""):
            errors.append(f"{where}: missing '{key}'")
            return None
        return mapping[key]

    if not isinstance(data, Mapping):
        raise RulesError(f"{name}: top level must be a mapping")
    version = data.get("schema_version")
    if version not in SUPPORTED_SCHEMA_VERSIONS:
        errors.append(f"unsupported schema_version {version!r}")
    season = str(need(data, "season", "file") or "")

    questions: list[Question] = []
    seen_questions: set[str] = set()
    for i, raw in enumerate(data.get("questions") or []):
        where = f"questions[{i}]"
        key = need(raw, "key", where)
        prompt = need(raw, "prompt", where)
        if key in seen_questions:
            errors.append(f"{where}: duplicate question key '{key}'")
        seen_questions.add(key)
        questions.append(
            Question(
                key=str(key),
                prompt=str(prompt),
                help=str(raw.get("help") or "").strip(),
                show_if=raw.get("show_if"),
            )
        )
    if not questions:
        errors.append("file: at least one question is required")

    def check_condition(condition: Condition, where: str) -> None:
        try:
            unknown = condition_keys(condition) - seen_questions
        except RulesError as exc:
            errors.append(f"{where}: {exc}")
            return
        for key in sorted(unknown):
            errors.append(f"{where}: refers to unknown question '{key}'")

    for i, q in enumerate(questions):
        if q.show_if is not None:
            check_condition(q.show_if, f"questions[{i}].show_if")

    flags: list[Flag] = []
    for i, raw in enumerate(data.get("flags") or []):
        where = f"flags[{i}]"
        when = raw.get("when")
        check_condition(when, f"{where}.when")
        flags.append(
            Flag(key=str(need(raw, "key", where)), label=str(need(raw, "label", where)), when=when)
        )

    forms: list[FormRule] = []
    seen_forms: set[str] = set()
    for i, raw in enumerate(data.get("forms") or []):
        where = f"forms[{i}]"
        code = str(need(raw, "code", where))
        if code in seen_forms:
            errors.append(f"{where}: duplicate form code '{code}'")
        seen_forms.add(code)
        if "when" not in raw:
            errors.append(f"{where}: missing 'when'")
        when = raw.get("when")
        check_condition(when, f"{where}.when")
        due = str(raw.get("due") or "paperwork_deadline")
        if due not in DUE_KEYS:
            errors.append(f"{where}: due must be one of {', '.join(DUE_KEYS)}")
        signers = raw.get("signers") or []
        if not isinstance(signers, list):
            errors.append(f"{where}: signers must be a list")
            signers = []
        forms.append(
            FormRule(
                code=code,
                title=str(need(raw, "title", where)),
                when=when,
                reason=str(need(raw, "reason", where)),
                due=due,
                timing=str(raw.get("timing") or ""),
                signers=tuple(str(s) for s in signers),
                prior_approval=bool(raw.get("prior_approval", False)),
            )
        )
    if not forms:
        errors.append("file: at least one form is required")

    categories = []
    for i, raw in enumerate(data.get("default_categories") or []):
        code = need(raw, "code", f"default_categories[{i}]")
        cat_name = need(raw, "name", f"default_categories[{i}]")
        categories.append({"code": str(code), "name": str(cat_name)})

    rubric = data.get("default_rubric") or {}
    for i, raw in enumerate(rubric.get("criteria") or []):
        need(raw, "name", f"default_rubric.criteria[{i}]")
        points = raw.get("max_points")
        if not isinstance(points, int) or points <= 0:
            errors.append(f"default_rubric.criteria[{i}]: max_points must be a positive integer")

    if errors:
        raise RulesError(f"{name}:\n  - " + "\n  - ".join(errors))

    return Ruleset(
        season=season,
        title=str(data.get("title") or season),
        source_name=str(data.get("source_name") or ""),
        source_url=str(data.get("source_url") or ""),
        questions=tuple(questions),
        flags=tuple(flags),
        forms=tuple(forms),
        default_categories=tuple(categories),
        default_rubric=dict(rubric),
    )


def rules_dir() -> Path:
    return Path(settings.JUDGEROOM_RULES_DIR)


def available_seasons() -> list[str]:
    """Seasons with a rules file, newest first."""
    return sorted((p.stem for p in rules_dir().glob("*.yaml")), reverse=True)


@lru_cache(maxsize=16)
def _load(path: str, mtime: float) -> Ruleset:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RulesError(f"{path}: invalid YAML: {exc}") from exc
    ruleset = parse_ruleset(data, name=Path(path).name)
    if ruleset.season != Path(path).stem:
        raise RulesError(f"{Path(path).name}: season '{ruleset.season}' must match the file name")
    return ruleset


def load_ruleset(season: str) -> Ruleset:
    path = rules_dir() / f"{season}.yaml"
    if not path.exists():
        raise RulesError(f"No rules file for season '{season}' in {rules_dir()}")
    return _load(str(path), path.stat().st_mtime)


def validate_all(paths: Iterable[Path] | None = None) -> dict[str, str | None]:
    """Validate rules files. Returns {file name: error message or None}."""
    results: dict[str, str | None] = {}
    for path in sorted(paths or rules_dir().glob("*.yaml")):
        try:
            _load(str(path), path.stat().st_mtime)
        except RulesError as exc:
            results[path.name] = str(exc)
        else:
            results[path.name] = None
    return results
