"""Per-judge score normalization.

Some judges score everything high, others everything low. Comparing raw scores
rewards projects that happened to draw lenient judges. Judgeroom rescales each
judge's scores to the fair-wide distribution:

1. Every score becomes a percentage of its rubric's maximum, so rubrics with
   different totals are comparable.
2. For each judge we estimate their personal mean and spread, shrunk toward the
   fair-wide mean ``M`` and spread ``S`` with a prior weight ``k`` (default 2
   scores). A judge who scored only one or two projects is mostly trusted as-is;
   a judge who scored ten is fully calibrated::

       m_j = (n_j * mean_j + k * M) / (n_j + k)
       s_j = sqrt((n_j * var_j + k * S^2) / (n_j + k))

3. Each score is mapped onto the fair-wide scale::

       normalized = M + (raw - m_j) / s_j * S

4. A project's normalized score is the mean of its judges' normalized scores.

The method is pure Python and has no database access, so it is easy to audit.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass, field

DEFAULT_PRIOR_WEIGHT = 2.0


@dataclass(frozen=True)
class RawScore:
    judge: Hashable
    project: Hashable
    percent: float
    key: Hashable = None


@dataclass(frozen=True)
class JudgeCalibration:
    judge: Hashable
    count: int
    mean: float
    spread: float
    adjusted_mean: float
    adjusted_spread: float
    offset: float  # how far this judge's mean sits from the fair mean (negative = harsh)


@dataclass
class ProjectStanding:
    project: Hashable
    raw_mean: float
    normalized: float
    judge_count: int
    scores: list[float] = field(default_factory=list)
    rank: int = 0


@dataclass
class NormalizationResult:
    fair_mean: float
    fair_spread: float
    judges: dict[Hashable, JudgeCalibration]
    normalized: dict[Hashable, float]  # RawScore.key (or index) -> normalized percent
    standings: dict[Hashable, ProjectStanding]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _pvariance(values: list[float], mean: float) -> float:
    return sum((v - mean) ** 2 for v in values) / len(values) if values else 0.0


def normalize(
    scores: Iterable[RawScore], *, prior_weight: float = DEFAULT_PRIOR_WEIGHT
) -> NormalizationResult:
    scores = list(scores)
    values = [s.percent for s in scores]
    fair_mean = _mean(values)
    fair_spread = math.sqrt(_pvariance(values, fair_mean))
    k = max(prior_weight, 0.0)

    by_judge: dict[Hashable, list[float]] = defaultdict(list)
    for s in scores:
        by_judge[s.judge].append(s.percent)

    judges: dict[Hashable, JudgeCalibration] = {}
    for judge, judge_values in by_judge.items():
        n = len(judge_values)
        mean = _mean(judge_values)
        var = _pvariance(judge_values, mean)
        adj_mean = (n * mean + k * fair_mean) / (n + k) if (n + k) else mean
        adj_var = (n * var + k * fair_spread**2) / (n + k) if (n + k) else var
        judges[judge] = JudgeCalibration(
            judge=judge,
            count=n,
            mean=mean,
            spread=math.sqrt(var),
            adjusted_mean=adj_mean,
            adjusted_spread=math.sqrt(adj_var),
            offset=mean - fair_mean,
        )

    normalized: dict[Hashable, float] = {}
    per_project_norm: dict[Hashable, list[float]] = defaultdict(list)
    per_project_raw: dict[Hashable, list[float]] = defaultdict(list)
    for index, s in enumerate(scores):
        cal = judges[s.judge]
        if fair_spread == 0 or cal.adjusted_spread == 0:
            value = s.percent - cal.adjusted_mean + fair_mean
        else:
            value = fair_mean + (s.percent - cal.adjusted_mean) / cal.adjusted_spread * fair_spread
        value = min(100.0, max(0.0, value))
        normalized[s.key if s.key is not None else index] = value
        per_project_norm[s.project].append(value)
        per_project_raw[s.project].append(s.percent)

    standings = {
        project: ProjectStanding(
            project=project,
            raw_mean=_mean(per_project_raw[project]),
            normalized=_mean(values),
            judge_count=len(values),
            scores=values,
        )
        for project, values in per_project_norm.items()
    }
    return NormalizationResult(fair_mean, fair_spread, judges, normalized, standings)


def rank(standings: Iterable[ProjectStanding]) -> list[ProjectStanding]:
    """Order by normalized score, then raw mean, then number of judges; assign ranks.

    Projects with identical keys share a rank (1, 2, 2, 4).
    """
    ordered = sorted(
        standings, key=lambda s: (-round(s.normalized, 6), -round(s.raw_mean, 6), -s.judge_count)
    )
    previous = None
    for position, standing in enumerate(ordered, start=1):
        key = (round(standing.normalized, 6), round(standing.raw_mean, 6), standing.judge_count)
        standing.rank = previous[1] if previous and previous[0] == key else position
        previous = (key, standing.rank)
    return ordered
