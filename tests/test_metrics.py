from pathlib import Path

import pytest

from repo_ranker.metrics import analyze_repository


def test_analyze_repository_python_repo_extracts_core_metrics(tmp_path: Path) -> None:
    repo = tmp_path / "customer-api"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(
        """
[project]
name = "customer-api"
dependencies = ["fastapi==0.115.0", "httpx"]

[project.optional-dependencies]
test = ["pytest>=8.0"]

[tool.pytest.ini_options]
testpaths = ["tests"]
""".strip(),
        encoding="utf-8",
    )
    (repo / ".github" / "workflows").mkdir(parents=True)
    (repo / ".github" / "workflows" / "ci.yml").write_text("name: ci", encoding="utf-8")
    (repo / "Dockerfile").write_text("FROM python:3.12-slim", encoding="utf-8")
    (repo / ".flake8").write_text("[flake8]\nmax-line-length = 100\n", encoding="utf-8")
    (repo / "src").mkdir()
    (repo / "src" / "service.py").write_text(
        """
def run(items, cnpj: int):
    total = 0
    for item in items:
        if item > 0:
            total += item
    return total
""".strip(),
        encoding="utf-8",
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_service.py").write_text(
        """
def test_run():
    assert True
""".strip(),
        encoding="utf-8",
    )

    metadata = {"overrides": {"customer-api": {"business_criticality": 4, "operational_exposure": 2}}}
    result = analyze_repository(repo, metadata=metadata, focus_term="cnpj")

    assert result.stacks == ["python"]
    assert result.code_files == 1
    assert result.test_files == 1
    assert result.dependency_count == 3
    assert result.volatile_dependency_ratio == pytest.approx(1 / 3, rel=1e-6)
    assert result.ci_present is True
    assert result.lint_present is True
    assert result.deploy_manifest_present is True
    assert result.business_criticality == 4
    assert result.operational_exposure == 2
    assert result.input_warnings == []
    assert result.focus_term == "cnpj"
    assert result.focus_occurrences >= 1
    assert result.focus_files >= 1
    assert result.focus_schema_hits >= 1


def test_analyze_repository_kafka_connect_counts_connectors_and_topics(tmp_path: Path) -> None:
    repo = tmp_path / "crm-connect"
    repo.mkdir()
    (repo / "connector.json").write_text(
        """
{
  "name": "crm-sync",
  "config": {
    "connector.class": "io.confluent.connect.jdbc.JdbcSourceConnector",
    "tasks.max": "1",
    "topics": "crm.accounts,crm.contacts"
  }
}
""".strip(),
        encoding="utf-8",
    )

    result = analyze_repository(repo)

    assert result.stacks == ["kafka-connect"]
    assert result.connector_count == 1
    assert result.topic_count == 2
    assert result.module_count == 1
    assert result.input_warnings == []
