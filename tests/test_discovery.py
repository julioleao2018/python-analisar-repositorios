from pathlib import Path

from repo_ranker.discovery import discover_repositories


def test_discover_repositories_finds_direct_children(tmp_path: Path) -> None:
    java_repo = tmp_path / "billing-service"
    java_repo.mkdir()
    (java_repo / "pom.xml").write_text("<project/>", encoding="utf-8")

    py_repo = tmp_path / "customer-api"
    py_repo.mkdir()
    (py_repo / "pyproject.toml").write_text("[project]\nname='customer-api'\n", encoding="utf-8")

    nested = tmp_path / "group"
    nested.mkdir()
    connector_repo = nested / "salesforce-connect"
    connector_repo.mkdir()
    (connector_repo / "salesforce-connector.json").write_text(
        '{"connector.class":"io.confluent.X","topics":"a,b"}',
        encoding="utf-8",
    )

    discovered = discover_repositories(tmp_path)

    assert discovered == [java_repo.resolve(), py_repo.resolve(), connector_repo.resolve()]


def test_discover_repositories_non_recursive_stays_at_first_level(tmp_path: Path) -> None:
    root_repo = tmp_path / "root-repo"
    root_repo.mkdir()
    (root_repo / "pyproject.toml").write_text("[project]\nname='root'\n", encoding="utf-8")

    nested_parent = tmp_path / "group"
    nested_parent.mkdir()
    nested_repo = nested_parent / "nested-repo"
    nested_repo.mkdir()
    (nested_repo / "pom.xml").write_text("<project/>", encoding="utf-8")

    discovered = discover_repositories(tmp_path, recursive=False)

    assert discovered == [root_repo.resolve()]
