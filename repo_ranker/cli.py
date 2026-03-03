from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .discovery import discover_repositories
from .metrics import analyze_repository
from .scoring import DEFAULT_WEIGHTS, score_repository

COLUNAS_EXPORTACAO = [
    ("posicao", "Posicao"),
    ("nome", "Nome"),
    ("caminho", "Caminho"),
    ("stacks", "Stacks"),
    ("loc_efetivo", "LOC Efetivo"),
    ("arquivos_codigo", "Arquivos Codigo"),
    ("loc_testes", "LOC Testes"),
    ("arquivos_teste", "Arquivos Teste"),
    ("quantidade_modulos", "Quantidade Modulos"),
    ("raizes_pacote", "Raizes de Pacote"),
    ("quantidade_dependencias", "Quantidade Dependencias"),
    ("proporcao_dependencias_volateis", "Proporcao Dependencias Volateis"),
    ("quantidade_conectores", "Quantidade Conectores"),
    ("quantidade_topicos", "Quantidade Topicos"),
    ("termo_foco", "Termo Foco"),
    ("ocorrencias_foco", "Ocorrencias Foco"),
    ("arquivos_com_foco", "Arquivos com Foco"),
    ("sinais_tipagem_foco", "Sinais Tipagem Foco"),
    ("criticidade_negocio_input", "Criticidade Negocio Input"),
    ("exposicao_operacional_input", "Exposicao Operacional Input"),
    ("score_code_footprint", "Score Code Footprint"),
    ("score_repo_topology", "Score Repo Topology"),
    ("score_complexity_hotspots", "Score Complexity Hotspots"),
    ("score_dependency_risk", "Score Dependency Risk"),
    ("score_test_gap", "Score Test Gap"),
    ("score_automation_gap", "Score Automation Gap"),
    ("score_business_criticality", "Score Business Criticality"),
    ("score_operational_exposure", "Score Operational Exposure"),
    ("score_esforco", "Score Esforco"),
    ("score_risco", "Score Risco"),
    ("score_saude", "Score Saude"),
    ("score_impacto", "Score Impacto"),
    ("score_prioridade", "Score Prioridade"),
    ("score_quick_wins", "Score Quick Wins"),
    ("score_reducao_risco", "Score Reducao Risco"),
    ("score_mudanca_foco", "Score Mudanca Foco"),
    ("score_inicio_refatoracao_foco", "Score Inicio Refatoracao Foco"),
    ("faixa_prioridade", "Faixa Prioridade"),
    ("estrategia_sugerida", "Estrategia Sugerida"),
    ("candidato_refatoracao", "Candidato Refatoracao"),
    ("recomendado_comecar_agora", "Recomendado Comecar Agora"),
    ("motivo_recomendacao", "Motivo Recomendacao"),
    ("avisos", "Avisos"),
    ("observacoes", "Observacoes"),
]

PREENCHIMENTO_CABECALHO = PatternFill(fill_type="solid", fgColor="D9EAF7")
PREENCHIMENTO_DESTAQUE = PatternFill(fill_type="solid", fgColor="E2F0D9")


def _load_metadata(metadata_path: Path | None) -> dict:
    if metadata_path is None:
        return {}
    with metadata_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _faixa_prioridade(score: float) -> str:
    if score >= 80:
        return "Comecar Agora"
    if score >= 60:
        return "Proxima Onda"
    if score >= 40:
        return "Planejar"
    return "Monitorar"


def _estrategia_sugerida(repo) -> str:
    impacto = repo.category_scores["impact_score"]
    esforco = repo.category_scores["effort_score"]
    risco = repo.category_scores["risk_score"]
    saude = repo.category_scores["health_score"]
    foco = repo.category_scores.get("focus_refactor_score", 0.0)

    if repo.focus_term and repo.focus_occurrences > 0 and foco >= 35:
        return f"Campanha {repo.focus_term}"

    if impacto >= 70 and (risco >= 60 or saude >= 60):
        return "Reducao de Risco"
    if impacto >= 65 and esforco <= 55:
        return "Quick Wins"
    if repo.priority_score >= 60:
        return "Prioridade Balanceada"
    return "Monitorar"


def _candidato_refatoracao(repo) -> bool:
    impacto = repo.category_scores["impact_score"]
    esforco = repo.category_scores["effort_score"]
    risco = repo.category_scores["risk_score"]
    saude = repo.category_scores["health_score"]
    foco = repo.category_scores.get("focus_change_score", 0.0)

    if repo.focus_term:
        return repo.focus_occurrences > 0 and (foco >= 20 or repo.category_scores["focus_refactor_score"] >= 35)

    return repo.priority_score >= 60 and impacto >= 65 and (risco >= 55 or saude >= 55 or esforco <= 55)


def _score_inicio_refatoracao(repo) -> float:
    estrategia = _estrategia_sugerida(repo)
    impacto = repo.category_scores["impact_score"]
    if repo.focus_term and repo.focus_occurrences > 0:
        return repo.category_scores["focus_refactor_score"]
    if estrategia == "Quick Wins":
        return 0.45 * repo.quick_wins_score + 0.35 * repo.priority_score + 0.20 * impacto
    if estrategia == "Reducao de Risco":
        return 0.45 * repo.risk_reduction_score + 0.35 * repo.priority_score + 0.20 * impacto
    return 0.60 * repo.priority_score + 0.40 * impacto


def _motivo_recomendacao(repo) -> str:
    estrategia = _estrategia_sugerida(repo)
    impacto = repo.category_scores["impact_score"]
    esforco = repo.category_scores["effort_score"]
    risco = repo.category_scores["risk_score"]
    saude = repo.category_scores["health_score"]
    foco = repo.category_scores.get("focus_change_score", 0.0)

    if repo.focus_term and repo.focus_occurrences > 0:
        return (
            f"termo '{repo.focus_term}' encontrado em {repo.focus_files} arquivo(s), "
            f"{repo.focus_occurrences} ocorrencia(s) e score de mudanca {foco:.1f}"
        )

    if estrategia == "Quick Wins":
        return (
            f"alto impacto ({impacto:.1f}) com esforco relativamente baixo ({esforco:.1f}); "
            f"bom candidato para gerar resultado rapido"
        )
    if estrategia == "Reducao de Risco":
        return (
            f"alto impacto ({impacto:.1f}) com risco/saude exigindo atencao "
            f"(risco {risco:.1f}, saude {saude:.1f})"
        )
    if repo.priority_score >= 60:
        return f"score balanceado forte ({repo.priority_score:.1f}) e relevancia suficiente para entrar na proxima onda"
    return "nao entra no filtro principal de refatoracao agora"


def _repositorio_inicial(repositories: list):
    candidatos = [repo for repo in repositories if _candidato_refatoracao(repo)]
    universo = candidatos if candidatos else repositories
    return max(universo, key=_score_inicio_refatoracao) if universo else None


def _build_rows(repositories: list) -> list[dict[str, object]]:
    recomendado = _repositorio_inicial(repositories)
    rows: list[dict[str, object]] = []
    for index, repo in enumerate(repositories, start=1):
        estrategia = _estrategia_sugerida(repo)
        candidato = _candidato_refatoracao(repo)
        rows.append(
            {
                "posicao": index,
                "nome": repo.name,
                "caminho": str(repo.path),
                "stacks": ",".join(repo.stacks),
                "loc_efetivo": repo.effective_loc,
                "arquivos_codigo": repo.code_files,
                "loc_testes": repo.test_loc,
                "arquivos_teste": repo.test_files,
                "quantidade_modulos": repo.module_count,
                "raizes_pacote": repo.package_roots,
                "quantidade_dependencias": repo.dependency_count,
                "proporcao_dependencias_volateis": round(repo.volatile_dependency_ratio, 2),
                "quantidade_conectores": repo.connector_count,
                "quantidade_topicos": repo.topic_count,
                "termo_foco": repo.focus_term,
                "ocorrencias_foco": repo.focus_occurrences,
                "arquivos_com_foco": repo.focus_files,
                "sinais_tipagem_foco": repo.focus_schema_hits,
                "criticidade_negocio_input": repo.business_criticality,
                "exposicao_operacional_input": repo.operational_exposure,
                "score_code_footprint": repo.metric_scores["code_footprint"],
                "score_repo_topology": repo.metric_scores["repo_topology"],
                "score_complexity_hotspots": repo.metric_scores["complexity_hotspots"],
                "score_dependency_risk": repo.metric_scores["dependency_risk"],
                "score_test_gap": repo.metric_scores["test_gap"],
                "score_automation_gap": repo.metric_scores["automation_gap"],
                "score_business_criticality": repo.metric_scores["business_criticality"],
                "score_operational_exposure": repo.metric_scores["operational_exposure"],
                "score_esforco": repo.category_scores["effort_score"],
                "score_risco": repo.category_scores["risk_score"],
                "score_saude": repo.category_scores["health_score"],
                "score_impacto": repo.category_scores["impact_score"],
                "score_prioridade": repo.priority_score,
                "score_quick_wins": repo.quick_wins_score,
                "score_reducao_risco": repo.risk_reduction_score,
                "score_mudanca_foco": repo.category_scores["focus_change_score"],
                "score_inicio_refatoracao_foco": repo.category_scores["focus_refactor_score"],
                "faixa_prioridade": _faixa_prioridade(repo.priority_score),
                "estrategia_sugerida": estrategia,
                "candidato_refatoracao": "Sim" if candidato else "Nao",
                "recomendado_comecar_agora": "Sim" if recomendado and repo.name == recomendado.name else "Nao",
                "motivo_recomendacao": _motivo_recomendacao(repo),
                "avisos": " | ".join(repo.input_warnings),
                "observacoes": repo.notes,
            }
        )
    return rows


def _write_csv(output_path: Path, rows: list[dict[str, object]]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [key for key, _label in COLUNAS_EXPORTACAO]

    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writerow({key: label for key, label in COLUNAS_EXPORTACAO})
        writer.writerows(rows)


def _write_xlsx(output_path: Path, rows: list[dict[str, object]]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    resumo = workbook.active
    resumo.title = "Resumo"
    ranking = workbook.create_sheet("Ranking")
    refatoracao = workbook.create_sheet("Refatoracao Agora")
    linhas_refatoracao = [row for row in rows if row["candidato_refatoracao"] == "Sim"]
    if not linhas_refatoracao:
        linhas_refatoracao = [row for row in rows if row["recomendado_comecar_agora"] == "Sim"]

    _write_summary_sheet(resumo, rows)
    _write_table_sheet(ranking, rows)
    _write_table_sheet(refatoracao, linhas_refatoracao)

    workbook.save(output_path)


def _write_table_sheet(worksheet, rows: list[dict[str, object]]) -> None:
    headers = [label for _key, label in COLUNAS_EXPORTACAO]
    ordered_keys = [key for key, _label in COLUNAS_EXPORTACAO]

    worksheet.append(headers)
    for cell in worksheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PREENCHIMENTO_CABECALHO

    for row in rows:
        worksheet.append([row[key] for key in ordered_keys])

    worksheet.freeze_panes = "A2"
    if worksheet.max_row >= 1 and worksheet.max_column >= 1:
        worksheet.auto_filter.ref = worksheet.dimensions

    destaque_idx = ordered_keys.index("recomendado_comecar_agora") + 1
    for line in range(2, worksheet.max_row + 1):
        if worksheet.cell(line, destaque_idx).value == "Sim":
            for col in range(1, worksheet.max_column + 1):
                worksheet.cell(line, col).fill = PREENCHIMENTO_DESTAQUE

    for index, (_key, label) in enumerate(COLUNAS_EXPORTACAO, start=1):
        max_length = len(label)
        for cell in worksheet[get_column_letter(index)]:
            cell_value = "" if cell.value is None else str(cell.value)
            max_length = max(max_length, len(cell_value))
        worksheet.column_dimensions[get_column_letter(index)].width = min(max_length + 2, 55)


def _write_summary_sheet(worksheet, rows: list[dict[str, object]]) -> None:
    recomendados = [row for row in rows if row["recomendado_comecar_agora"] == "Sim"]
    recomendado = recomendados[0] if recomendados else None
    candidatos = [row for row in rows if row["candidato_refatoracao"] == "Sim"]
    quick_wins = sorted(rows, key=lambda row: float(row["score_quick_wins"]), reverse=True)[:5]
    reducao_risco = sorted(rows, key=lambda row: float(row["score_reducao_risco"]), reverse=True)[:5]
    termo_foco = next((row["termo_foco"] for row in rows if row["termo_foco"]), "")
    top_foco = sorted(rows, key=lambda row: float(row["score_inicio_refatoracao_foco"]), reverse=True)[:5] if termo_foco else []

    worksheet["A1"] = "Resumo Executivo"
    worksheet["A1"].font = Font(bold=True, size=14)

    resumo_linhas = [
        ("Total de repositorios analisados", len(rows)),
        ("Candidatos a iniciar refatoracao agora", len(candidatos)),
        ("Termo foco da campanha", termo_foco or "Nao informado"),
        ("Repositorio recomendado para iniciar", recomendado["nome"] if recomendado else "N/A"),
        ("Estrategia sugerida", recomendado["estrategia_sugerida"] if recomendado else "N/A"),
        ("Score prioridade do recomendado", recomendado["score_prioridade"] if recomendado else "N/A"),
        ("Motivo da recomendacao", recomendado["motivo_recomendacao"] if recomendado else "N/A"),
    ]

    for idx, (label, value) in enumerate(resumo_linhas, start=3):
        worksheet.cell(idx, 1, label).font = Font(bold=True)
        worksheet.cell(idx, 2, value)

    start_row = 11
    worksheet.cell(start_row, 1, "Top 5 Quick Wins").font = Font(bold=True)
    worksheet.cell(start_row, 5, "Top 5 Reducao de Risco").font = Font(bold=True)
    if termo_foco:
        worksheet.cell(start_row, 9, f"Top 5 Campanha {termo_foco}").font = Font(bold=True)

    for offset, row in enumerate(quick_wins, start=1):
        worksheet.cell(start_row + offset, 1, row["nome"])
        worksheet.cell(start_row + offset, 2, row["score_quick_wins"])
        worksheet.cell(start_row + offset, 3, row["score_prioridade"])

    for offset, row in enumerate(reducao_risco, start=1):
        worksheet.cell(start_row + offset, 5, row["nome"])
        worksheet.cell(start_row + offset, 6, row["score_reducao_risco"])
        worksheet.cell(start_row + offset, 7, row["score_prioridade"])

    for offset, row in enumerate(top_foco, start=1):
        worksheet.cell(start_row + offset, 9, row["nome"])
        worksheet.cell(start_row + offset, 10, row["score_inicio_refatoracao_foco"])
        worksheet.cell(start_row + offset, 11, row["ocorrencias_foco"])

    worksheet.column_dimensions["A"].width = 38
    worksheet.column_dimensions["B"].width = 25
    worksheet.column_dimensions["C"].width = 20
    worksheet.column_dimensions["D"].width = 5
    worksheet.column_dimensions["E"].width = 30
    worksheet.column_dimensions["F"].width = 25
    worksheet.column_dimensions["G"].width = 20
    worksheet.column_dimensions["H"].width = 5
    worksheet.column_dimensions["I"].width = 30
    worksheet.column_dimensions["J"].width = 28
    worksheet.column_dimensions["K"].width = 18


def _write_output(output_path: Path, repositories: list) -> None:
    rows = _build_rows(repositories)
    suffix = output_path.suffix.lower()

    if suffix == ".csv":
        _write_csv(output_path, rows)
        return
    if suffix in {".xlsx", ""}:
        final_path = output_path if suffix == ".xlsx" else output_path.with_suffix(".xlsx")
        _write_xlsx(final_path, rows)
        return

    raise ValueError("Formato de saida nao suportado. Use .xlsx ou .csv.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Classifica repositorios Java, Python e Kafka Connect com score ponderado."
    )
    parser.add_argument("scan_root", type=Path, help="Diretorio raiz contendo um ou mais repositorios.")
    parser.add_argument(
        "--metadata",
        type=Path,
        default=None,
        help="Arquivo JSON opcional com criticidade de negocio e exposicao operacional.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("ranking.xlsx"),
        help="Arquivo de saida .xlsx ou .csv. O padrao agora e ranking.xlsx.",
    )
    parser.add_argument(
        "--non-recursive",
        action="store_true",
        help="Inspeciona apenas os filhos diretos do diretorio raiz.",
    )
    parser.add_argument(
        "--sort-by",
        choices=["priority", "quick-wins", "risk-reduction", "focus-refactor"],
        default="priority",
        help="Define qual score sera usado para ordenar o ranking final.",
    )
    parser.add_argument(
        "--focus-term",
        default="",
        help="Termo opcional para priorizar uma campanha transversal, por exemplo: cnpj.",
    )
    return parser


def _sort_key(repo, sort_by: str) -> float:
    if sort_by == "focus-refactor":
        return repo.category_scores.get("focus_refactor_score", 0.0)
    if sort_by == "quick-wins":
        return repo.quick_wins_score
    if sort_by == "risk-reduction":
        return repo.risk_reduction_score
    return repo.priority_score


def _descricao_ordenacao(sort_by: str) -> str:
    if sort_by == "focus-refactor":
        return "campanha de refatoracao"
    if sort_by == "quick-wins":
        return "quick wins"
    if sort_by == "risk-reduction":
        return "reducao de risco"
    return "prioridade balanceada"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    metadata = _load_metadata(args.metadata)
    weights = metadata.get("weights", DEFAULT_WEIGHTS)
    repositories = discover_repositories(args.scan_root, recursive=not args.non_recursive)
    sort_by = "focus-refactor" if args.focus_term and args.sort_by == "priority" else args.sort_by

    if not repositories:
        print(f"Nenhum repositorio encontrado em {args.scan_root}")
        return 1

    ranked = []
    for repo_path in repositories:
        repo = analyze_repository(repo_path, metadata=metadata, focus_term=args.focus_term)
        ranked.append(score_repository(repo, weights=weights))

    ranked.sort(key=lambda item: _sort_key(item, sort_by), reverse=True)
    final_output = args.output if args.output.suffix.lower() in {".xlsx", ".csv"} else args.output.with_suffix(".xlsx")
    _write_output(final_output, ranked)
    recomendado = _repositorio_inicial(ranked)

    print(f"Foram analisados {len(ranked)} repositorios.")
    print(f"Arquivo gerado em: {final_output.resolve()}")
    print("")
    if recomendado is not None:
        print(
            f"Recomendado para iniciar a refatoracao: {recomendado.name} "
            f"({ _estrategia_sugerida(recomendado) })"
        )
        print(f"Motivo: {_motivo_recomendacao(recomendado)}")
        print("")
    print(f"Top 5 por {_descricao_ordenacao(sort_by)}:")
    for repo in ranked[:5]:
        print(
            f"- {repo.name}: prioridade={repo.priority_score:.2f}, "
            f"quick_wins={repo.quick_wins_score:.2f}, "
            f"reducao_risco={repo.risk_reduction_score:.2f}, "
            f"stacks={','.join(repo.stacks)}"
        )

    return 0
