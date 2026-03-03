from pathlib import Path

from openpyxl import load_workbook

from repo_ranker.cli import main


def test_cli_generates_xlsx_for_single_repository(tmp_path: Path) -> None:
    repo = tmp_path / "inventory-api"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(
        """
[project]
name = "inventory-api"
dependencies = ["fastapi==0.115.0"]
""".strip(),
        encoding="utf-8",
    )
    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text("def ping(cnpj: int):\n    return str(cnpj)\n", encoding="utf-8")

    metadata = tmp_path / "metadata.json"
    metadata.write_text(
        """
{
  "overrides": {
    "inventory-api": {
      "business_criticality": 4,
      "operational_exposure": 3
    }
  }
}
""".strip(),
        encoding="utf-8",
    )
    output = tmp_path / "out" / "ranking.xlsx"

    exit_code = main([str(repo), "--metadata", str(metadata), "--output", str(output), "--focus-term", "cnpj"])

    assert exit_code == 0
    assert output.exists()

    workbook = load_workbook(output)
    resumo = workbook["Resumo"]
    ranking = workbook["Ranking"]
    refatoracao = workbook["Refatoracao Agora"]

    assert workbook.sheetnames == ["Resumo", "Ranking", "Refatoracao Agora"]
    assert resumo["A1"].value == "Resumo Executivo"
    assert resumo["A6"].value == "Repositorio recomendado para iniciar"
    assert resumo["B6"].value == "inventory-api"
    assert ranking["A1"].value == "Posicao"
    assert ranking["B2"].value == "inventory-api"
    assert ranking["D2"].value == "python"
    assert ranking["O2"].value == "cnpj"
    assert refatoracao["A1"].value == "Posicao"
    assert refatoracao["B2"].value == "inventory-api"
