from __future__ import annotations

from math import log10
from typing import Mapping

from .metrics import RepoMetrics


DEFAULT_WEIGHTS = {
    "code_footprint": 0.12,
    "repo_topology": 0.08,
    "complexity_hotspots": 0.14,
    "dependency_risk": 0.10,
    "test_gap": 0.14,
    "automation_gap": 0.10,
    "business_criticality": 0.18,
    "operational_exposure": 0.14,
}


def _bound(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _normalize_linear(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.0
    return _bound((value - low) / (high - low), 0.0, 1.0)


def _normalize_log(value: float, low: float, high: float) -> float:
    if value <= 0:
        return 0.0
    safe_low = max(low, 1.0)
    safe_high = max(high, safe_low + 1.0)
    numerator = log10(max(value, safe_low)) - log10(safe_low)
    denominator = log10(safe_high) - log10(safe_low)
    if denominator == 0:
        return 0.0
    return _bound(numerator / denominator, 0.0, 1.0)


def _normalize_weights(weights: Mapping[str, float] | None) -> dict[str, float]:
    if not weights:
        return dict(DEFAULT_WEIGHTS)
    selected = {key: float(weights.get(key, DEFAULT_WEIGHTS[key])) for key in DEFAULT_WEIGHTS}
    total = sum(selected.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {key: value / total for key, value in selected.items()}


def score_repository(repo: RepoMetrics, weights: Mapping[str, float] | None = None) -> RepoMetrics:
    weights = _normalize_weights(weights)

    code_footprint = 100.0 * (
        0.75 * _normalize_log(repo.effective_loc, 300, 20000)
        + 0.25 * _normalize_log(repo.code_files, 10, 500)
    )

    topology_units = max(repo.module_count, repo.connector_count, 1)
    repo_topology = 100.0 * (
        0.60 * _normalize_linear(topology_units, 1, 15)
        + 0.40 * _normalize_linear(repo.package_roots, 1, 20)
    )

    complexity_density = (repo.complexity_tokens / max(repo.effective_loc, 1)) * 1000.0
    large_file_ratio = repo.large_files / max(repo.code_files, 1)
    complexity_hotspots = 100.0 * (
        0.50 * _normalize_linear(complexity_density, 10, 120)
        + 0.30 * _bound(large_file_ratio, 0.0, 1.0)
        + 0.20 * _normalize_linear(repo.max_file_loc, 200, 1500)
    )

    dependency_risk = 100.0 * (
        0.70 * _normalize_linear(repo.dependency_count, 5, 80)
        + 0.30 * _bound(repo.volatile_dependency_ratio, 0.0, 1.0)
    )

    test_ratio = repo.test_loc / max(repo.effective_loc, 1)
    has_tests = repo.test_files > 0 or repo.test_framework_present
    test_gap = 100.0 * (
        0.80 * (1.0 - _bound(test_ratio / 0.30, 0.0, 1.0))
        + 0.20 * (0.0 if has_tests else 1.0)
    )

    automation_gap = 0.0
    if not repo.ci_present:
        automation_gap += 40.0
    if not repo.build_wrapper_present:
        automation_gap += 20.0
    if not repo.lint_present:
        automation_gap += 20.0
    if not repo.deploy_manifest_present:
        automation_gap += 20.0

    business_criticality = 20.0 * _bound(float(repo.business_criticality), 1.0, 5.0)
    operational_exposure = min(
        100.0,
        20.0 * _bound(float(repo.operational_exposure), 1.0, 5.0)
        + 10.0 * _normalize_linear(repo.connector_count, 1, 10)
        + 10.0 * _normalize_linear(repo.topic_count, 1, 20),
    )

    repo.metric_scores = {
        "code_footprint": round(code_footprint, 2),
        "repo_topology": round(repo_topology, 2),
        "complexity_hotspots": round(complexity_hotspots, 2),
        "dependency_risk": round(dependency_risk, 2),
        "test_gap": round(test_gap, 2),
        "automation_gap": round(automation_gap, 2),
        "business_criticality": round(business_criticality, 2),
        "operational_exposure": round(operational_exposure, 2),
    }

    effort_score = 0.60 * code_footprint + 0.40 * repo_topology
    risk_score = (
        0.45 * complexity_hotspots
        + 0.25 * dependency_risk
        + 0.20 * test_gap
        + 0.10 * automation_gap
    )
    health_score = 0.60 * test_gap + 0.40 * automation_gap
    impact_score = 0.56 * business_criticality + 0.44 * operational_exposure
    if repo.focus_term and repo.focus_occurrences > 0:
        focus_change_score = 100.0 * (
            0.50 * _normalize_log(repo.focus_occurrences, 1, 200)
            + 0.30 * _normalize_linear(repo.focus_files, 1, 20)
            + 0.20 * _normalize_linear(repo.focus_schema_hits, 0, 15)
        )
    else:
        focus_change_score = 0.0
    focus_refactor_score = (
        0.50 * focus_change_score
        + 0.25 * risk_score
        + 0.15 * health_score
        + 0.10 * (100.0 - effort_score)
    )

    repo.category_scores = {
        "effort_score": round(effort_score, 2),
        "risk_score": round(risk_score, 2),
        "health_score": round(health_score, 2),
        "impact_score": round(impact_score, 2),
        "focus_change_score": round(focus_change_score, 2),
        "focus_refactor_score": round(focus_refactor_score, 2),
    }

    repo.priority_score = round(
        sum(repo.metric_scores[name] * weight for name, weight in weights.items()),
        2,
    )
    repo.quick_wins_score = round(
        0.45 * impact_score + 0.35 * (100.0 - effort_score) + 0.20 * (100.0 - risk_score),
        2,
    )
    repo.risk_reduction_score = round(
        0.50 * impact_score + 0.35 * risk_score + 0.15 * health_score,
        2,
    )

    return repo
