# Modelo de Priorizacao de Repositorios

Este repositorio contem um modelo pragmatico de avaliacao e um CLI em Python para classificar repositorios Java, Python e Kafka Connect.

A ideia nao e fazer uma analise academica. A ideia e responder de forma objetiva: "por qual repositorio comecamos?"

## Como funciona

Voce informa um diretorio raiz que contenha varios repositorios.

Exemplo:

```text
C:\repos
  \pagamentos-service
  \clientes-api
  \kafka-connect-salesforce
```

O CLI vai:

- varrer esse diretorio
- identificar quais pastas parecem repositorios
- extrair metricas tecnicas automaticamente
- aplicar os pesos definidos
- gerar um Excel com resumo executivo, ranking completo e filtro de refatoracao

Entao, na pratica, o mais comum e passar uma pasta com varios repositorios.

Se quiser analisar apenas um repositorio, tambem funciona: basta passar a pasta desse repositorio como `scan_root`.

## O que voce precisa passar

Obrigatorio:

- um caminho raiz com um ou varios repositorios

Opcional:

- um arquivo JSON com criticidade de negocio e exposicao operacional por repositorio
- o caminho do arquivo de saida em Excel `.xlsx` ou CSV `.csv`
- o tipo de ordenacao: balanceada, quick wins ou reducao de risco

## Exemplo de uso

Quando Python estiver disponivel:

```bash
python -m repo_ranker C:\repos --metadata sample_metadata.json --output ranking.xlsx
```

Para analisar um unico repositorio:

```bash
python -m repo_ranker C:\repos\pagamentos-service --output ranking.xlsx
```

Para ordenar por estrategia:

```bash
python -m repo_ranker C:\repos --metadata sample_metadata.json --sort-by quick-wins
python -m repo_ranker C:\repos --metadata sample_metadata.json --sort-by risk-reduction
```

Se voce informar `.csv`, o sistema tambem exporta CSV. Se nao informar extensao, ele assume `.xlsx`.

O arquivo Excel `.xlsx` sai com 3 abas:

- `Resumo`: mostra o repositorio recomendado para iniciar e os top 5 de quick wins e reducao de risco
- `Ranking`: traz o ranking completo com scores e classificacoes
- `Refatoracao Agora`: mostra apenas os repositorios filtrados como candidatos para iniciar refatoracao

## Testes automatizados

Os testes usam `pytest` e cobrem:

- descoberta de repositorios
- extracao de metricas
- calculo de scores
- geracao de Excel pelo CLI
- recomendacao automatica de por onde iniciar a refatoracao

Se voce tiver Python local:

```bash
pip install -e .[test]
pytest
```

## Rodando com Docker

O projeto tem um [Dockerfile](c:/Users/julio/OneDrive/Documentos/GitHub/analisar-repositorios/Dockerfile) para executar o CLI sem instalar Python na maquina.

### 1. Build da imagem

```bash
docker build -t repo-ranker .
```

### 2. Rodar o ranking apontando para uma pasta com repositorios

Exemplo no PowerShell:

```bash
docker run --rm -v C:\repos:/scan -v ${PWD}:/work repo-ranker /scan --metadata /work/sample_metadata.json --output /work/ranking.xlsx
```

Nesse exemplo:

- `C:\repos` e a pasta que contem os repositorios a serem analisados
- `${PWD}` monta a pasta atual para salvar o arquivo final
- o resultado sai em `ranking.xlsx` no diretorio atual

No Excel gerado:

- a aba `Resumo` aponta qual repositorio deve iniciar a frente de refatoracao
- a aba `Refatoracao Agora` ja vem filtrada com os candidatos prioritarios

### 3. Rodar os testes no container

```bash
docker run --rm --entrypoint pytest repo-ranker
```

Observacao:

- para os comandos acima funcionarem, o Docker Desktop precisa estar ligado e com o daemon em execucao

## Modelo de avaliacao

O modelo usa 8 metricas. Todas sao normalizadas para `0-100`, onde um valor maior significa "merece mais atencao".

| Categoria | Metrica | Peso | Significado |
| --- | --- | ---: | --- |
| Tamanho / Esforco | Code footprint | 12% | Mais LOC e mais arquivos costumam significar mais esforco. |
| Tamanho / Esforco | Repo topology | 8% | Mais modulos, pacotes ou conectores aumentam o custo de coordenacao. |
| Complexidade / Risco tecnico | Complexity hotspots | 14% | Fluxo de controle denso e arquivos grandes aumentam risco de mudanca. |
| Complexidade / Risco tecnico | Dependency risk | 10% | Muitas dependencias e versoes instaveis aumentam fragilidade. |
| Saude do projeto | Test gap | 14% | Falta de testes reduz seguranca para mexer. |
| Saude do projeto | Automation gap | 10% | Falta de CI, lint, wrappers ou manifests atrasa entrega. |
| Impacto / Criticidade | Business criticality | 18% | Importancia para receita, compliance, jornada critica ou plataforma central. |
| Impacto / Criticidade | Operational exposure | 14% | Quantidade de integracoes, conectores, topicos ou superficie operacional. |

## Formulas

### 1. Code footprint

```text
code_footprint =
100 * (
  0.75 * normalize_log(effective_loc, 300, 20000) +
  0.25 * normalize_log(code_files, 10, 500)
)
```

### 2. Repo topology

```text
topology_units = max(module_count, connector_count, 1)

repo_topology =
100 * (
  0.60 * normalize_linear(topology_units, 1, 15) +
  0.40 * normalize_linear(package_roots, 1, 20)
)
```

### 3. Complexity hotspots

```text
complexity_density = complexity_tokens / max(effective_loc, 1) * 1000
large_file_ratio = large_files / max(code_files, 1)

complexity_hotspots =
100 * (
  0.50 * normalize_linear(complexity_density, 10, 120) +
  0.30 * large_file_ratio +
  0.20 * normalize_linear(max_file_loc, 200, 1500)
)
```

### 4. Dependency risk

```text
dependency_risk =
100 * (
  0.70 * normalize_linear(dependency_count, 5, 80) +
  0.30 * volatile_dependency_ratio
)
```

### 5. Test gap

```text
test_ratio = test_loc / max(effective_loc, 1)

test_gap =
100 * (
  0.80 * (1 - min(test_ratio / 0.30, 1)) +
  0.20 * (0 if has_tests else 1)
)
```

### 6. Automation gap

```text
automation_gap =
  40 if no_ci
+ 20 if no_build_wrapper_or_manifest
+ 20 if no_lint_or_static_checks
+ 20 if no_container_or_deploy_manifest
```

### 7. Business criticality

Esta metrica e manual, porque a empresa conhece melhor a criticidade do que o scanner de codigo.

```text
business_criticality = 20 * criticality_level
criticality_level in [1..5]
```

### 8. Operational exposure

Tambem e uma entrada manual, com pequeno ajuste automatico para Kafka Connect.

```text
operational_exposure =
min(
  100,
  20 * exposure_level +
  10 * normalize_linear(connector_count, 1, 10) +
  10 * normalize_linear(topic_count, 1, 20)
)
```

## Score final

O score balanceado e a soma ponderada das 8 metricas.

```text
priority_score =
  0.12 * code_footprint +
  0.08 * repo_topology +
  0.14 * complexity_hotspots +
  0.10 * dependency_risk +
  0.14 * test_gap +
  0.10 * automation_gap +
  0.18 * business_criticality +
  0.14 * operational_exposure
```

Interpretacao:

- `80-100`: comecar agora
- `60-79`: proxima onda
- `40-59`: planejar depois dos itens mais valiosos
- `0-39`: monitorar ou deixar em backlog

## Estrategias de priorizacao

O CLI tambem calcula duas estrategias especificas.

### Quick Wins

Alto impacto, baixo esforco e baixo risco de execucao.

```text
effort_score = 0.60 * code_footprint + 0.40 * repo_topology
risk_score =
  0.45 * complexity_hotspots +
  0.25 * dependency_risk +
  0.20 * test_gap +
  0.10 * automation_gap
impact_score = 0.56 * business_criticality + 0.44 * operational_exposure

quick_wins_score =
  0.45 * impact_score +
  0.35 * (100 - effort_score) +
  0.20 * (100 - risk_score)
```

### Reducao de Risco

Alto impacto, alto risco e baixa saude tecnica.

```text
health_score = 0.60 * test_gap + 0.40 * automation_gap

risk_reduction_score =
  0.50 * impact_score +
  0.35 * risk_score +
  0.15 * health_score
```

## Exemplo de calculo

Exemplo: `payments-service`

| Metrica | Score |
| --- | ---: |
| Code footprint | 62 |
| Repo topology | 45 |
| Complexity hotspots | 70 |
| Dependency risk | 55 |
| Test gap | 80 |
| Automation gap | 40 |
| Business criticality | 100 |
| Operational exposure | 80 |

```text
priority_score =
0.12*62 + 0.08*45 + 0.14*70 + 0.10*55 +
0.14*80 + 0.10*40 + 0.18*100 + 0.14*80
= 70.74
```

```text
effort_score = 55.20
risk_score = 65.25
impact_score = 91.20
health_score = 64.00

quick_wins_score = 63.67
risk_reduction_score = 78.04
```

Leitura do exemplo:

- nao seria o primeiro quick win
- e um forte candidato para frente de reducao de risco

## Ferramentas praticas por stack

O CLI atual usa heuristicas leves para funcionar rapido, inclusive quando o repositorio nao tem testes ou CI.

### Java

- Maven: `mvn -q -DskipTests dependency:tree`
- Maven: `mvn -q help:effective-pom`
- Gradle: `./gradlew dependencies`
- Gradle: `./gradlew projects`
- Analise estatica opcional: SpotBugs, PMD, Checkstyle

### Python

- Inventario de dependencias: `pyproject.toml`, `requirements*.txt`, `setup.cfg`, `setup.py`
- Complexidade: `radon cc -s`
- Descoberta de testes: `pytest --collect-only`
- Saude opcional: `coverage`, `ruff`, `mypy`

### Kafka Connect

- Ler JSON ou properties com `connector.class`, `tasks.max`, `topics`, `topics.regex`
- Contar plugins em `plugins/` ou `libs/`
- Ler manifests de deploy para estimar conectores, topicos e superficie operacional

## Estrutura da aplicacao

```text
repo_ranker/
  __init__.py
  __main__.py
  cli.py
  discovery.py
  metrics.py
  scoring.py
sample_metadata.json
README.md
pyproject.toml
```

Responsabilidades:

- `discovery.py`: encontra repositorios abaixo do diretorio raiz
- `metrics.py`: coleta sinais tecnicos de Java, Python e Kafka Connect
- `scoring.py`: normaliza metricas e calcula os scores
- `cli.py`: executa a varredura, ordena e exporta Excel/CSV com resumo executivo

## Arquivo de metadata

Use [sample_metadata.json](c:/Users/julio/OneDrive/Documentos/GitHub/analisar-repositorios/sample_metadata.json) como ponto de partida.

As entradas manuais sao pequenas de proposito:

- `business_criticality`: de 1 a 5
- `operational_exposure`: de 1 a 5
- `notes`: contexto opcional

Se um repositorio nao tiver entrada manual, o CLI usa `3` como padrao e registra aviso no CSV.

## Por que isso e pragmatico

- nao depende de cobertura real ou CI existente
- mistura sinais tecnicos automaticos com 2 entradas de negocio
- funciona em Java, Python e Kafka Connect sem exigir SonarQube no primeiro dia
- e simples o suficiente para implantar em poucos dias
