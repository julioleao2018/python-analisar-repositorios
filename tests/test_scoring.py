from pathlib import Path

from repo_ranker.metrics import RepoMetrics
from repo_ranker.scoring import score_repository


def test_score_repository_calculates_all_views() -> None:
    repo = RepoMetrics(
        name="payments-service",
        path=Path("/tmp/payments-service"),
        stacks=["java"],
        effective_loc=2500,
        code_files=30,
        test_loc=200,
        test_files=4,
        module_count=2,
        package_roots=5,
        complexity_tokens=180,
        large_files=2,
        max_file_loc=650,
        dependency_count=20,
        volatile_dependency_ratio=0.2,
        connector_count=0,
        topic_count=0,
        focus_term="cnpj",
        focus_occurrences=8,
        focus_files=3,
        focus_schema_hits=2,
        ci_present=False,
        build_wrapper_present=True,
        lint_present=False,
        deploy_manifest_present=True,
        test_framework_present=True,
        business_criticality=5,
        operational_exposure=4,
    )

    scored = score_repository(repo)

    assert scored.priority_score > 0
    assert scored.quick_wins_score > 0
    assert scored.risk_reduction_score > 0
    assert set(scored.metric_scores) == {
        "code_footprint",
        "repo_topology",
        "complexity_hotspots",
        "dependency_risk",
        "test_gap",
        "automation_gap",
        "business_criticality",
        "operational_exposure",
    }
    assert scored.metric_scores["business_criticality"] == 100.0
    assert scored.metric_scores["automation_gap"] == 60.0
    assert scored.category_scores["impact_score"] > scored.category_scores["effort_score"]
    assert scored.category_scores["focus_change_score"] > 0
    assert scored.category_scores["focus_refactor_score"] > 0
