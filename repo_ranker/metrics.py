from __future__ import annotations

from dataclasses import dataclass, field
import re
from pathlib import Path
from typing import Iterable

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None


IGNORED_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "target",
    "build",
    "dist",
    "out",
}

CODE_SUFFIXES = {".py", ".java", ".kt"}
TEXT_SUFFIXES = {
    ".py",
    ".java",
    ".kt",
    ".gradle",
    ".kts",
    ".xml",
    ".properties",
    ".yaml",
    ".yml",
    ".json",
    ".ini",
    ".cfg",
    ".toml",
    ".txt",
}

MODULE_MARKERS = {
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "settings.gradle",
    "settings.gradle.kts",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
}

BUILD_HINTS = {
    "mvnw",
    "gradlew",
    "Makefile",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
}

LINT_FILE_HINTS = {
    ".flake8",
    ".pylintrc",
    "ruff.toml",
    "mypy.ini",
    "checkstyle.xml",
    "pmd.xml",
    "spotbugs-exclude.xml",
    ".editorconfig",
}

LINT_TEXT_HINTS = ("ruff", "flake8", "pylint", "mypy", "black", "checkstyle", "spotbugs", "pmd")
TEST_TEXT_HINTS = ("pytest", "unittest", "nose", "junit", "testng", "mockito")
CI_FILE_HINTS = {"Jenkinsfile", "azure-pipelines.yml", ".gitlab-ci.yml"}
DEPLOY_HINTS = {"Dockerfile", "docker-compose.yml", "docker-compose.yaml", "Chart.yaml"}
CONTROL_FLOW_PATTERN = re.compile(
    r"\b(if|elif|else|for|while|case|catch|switch|except|with)\b|&&|\|\|"
)
DEPENDENCY_LINE_PATTERN = re.compile(
    r"^\s*(implementation|api|compileOnly|runtimeOnly|testImplementation|testRuntimeOnly|annotationProcessor|kapt)\b",
    re.MULTILINE,
)
VOLATILE_GRADLE_PATTERN = re.compile(r"SNAPSHOT|latest\.|:\s*['\"][^'\"]+\+['\"]", re.IGNORECASE)
TOPIC_PATTERN = re.compile(r"topics?\s*[:=]\s*['\"]?([^'\"]+)")
TOPIC_REGEX_PATTERN = re.compile(r"topics?\.regex\s*[:=]\s*['\"]?([^'\"]+)")
JSON_TOPIC_PATTERN = re.compile(r'"topics?"\s*:\s*"([^"]+)"')
JSON_TOPIC_REGEX_PATTERN = re.compile(r'"topics?\.regex"\s*:\s*"([^"]+)"')


@dataclass
class RepoMetrics:
    name: str
    path: Path
    stacks: list[str] = field(default_factory=list)
    effective_loc: int = 0
    code_files: int = 0
    test_loc: int = 0
    test_files: int = 0
    module_count: int = 0
    package_roots: int = 0
    complexity_tokens: int = 0
    large_files: int = 0
    max_file_loc: int = 0
    dependency_count: int = 0
    volatile_dependency_ratio: float = 0.0
    connector_count: int = 0
    topic_count: int = 0
    ci_present: bool = False
    build_wrapper_present: bool = False
    lint_present: bool = False
    deploy_manifest_present: bool = False
    test_framework_present: bool = False
    business_criticality: int = 3
    operational_exposure: int = 3
    focus_term: str = ""
    focus_occurrences: int = 0
    focus_files: int = 0
    focus_schema_hits: int = 0
    notes: str = ""
    input_warnings: list[str] = field(default_factory=list)
    metric_scores: dict[str, float] = field(default_factory=dict)
    category_scores: dict[str, float] = field(default_factory=dict)
    priority_score: float = 0.0
    quick_wins_score: float = 0.0
    risk_reduction_score: float = 0.0


def _iter_files(repo_root: Path) -> Iterable[Path]:
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        yield path


def _safe_read_text(path: Path) -> str:
    try:
        if path.stat().st_size > 1_500_000:
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _count_effective_loc(text: str) -> int:
    loc = 0
    in_block = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if in_block:
            if "*/" in line:
                in_block = False
            continue
        if line.startswith("/*"):
            if "*/" not in line:
                in_block = True
            continue
        if line.startswith("//") or line.startswith("#"):
            continue
        if line.startswith("*"):
            continue
        if line.startswith('"""') or line.startswith("'''"):
            continue
        loc += 1
    return loc


def _is_test_path(relative_path: Path) -> bool:
    lowered = [part.lower() for part in relative_path.parts]
    normalized = str(relative_path).replace("\\", "/")
    return "test" in lowered or "tests" in lowered or "src/test" in normalized


def _topology_bucket(relative_path: Path) -> str:
    generic_parts = {
        "src",
        "main",
        "java",
        "kotlin",
        "python",
        "app",
        "apps",
        "lib",
        "tests",
        "test",
        "unit",
        "integration",
    }
    parts = [part.lower() for part in relative_path.parts[:-1] if part.lower() not in generic_parts]
    if parts:
        return parts[0]
    if len(relative_path.parts) > 1:
        return relative_path.parts[0].lower()
    return "(root)"


def _count_topics(text: str) -> int:
    count = 0
    for pattern in (TOPIC_PATTERN, JSON_TOPIC_PATTERN):
        for match in pattern.findall(text):
            values = [item.strip() for item in match.split(",") if item.strip()]
            count += len(values) if values else 1
    count += len(TOPIC_REGEX_PATTERN.findall(text))
    count += len(JSON_TOPIC_REGEX_PATTERN.findall(text))
    return count


def _looks_like_connector_config(path: Path, text: str) -> bool:
    if path.suffix.lower() not in {".json", ".properties", ".yaml", ".yml"}:
        return False
    lowered_name = path.name.lower()
    if "connector" in lowered_name or "connect" in lowered_name:
        return True
    return "connector.class" in text or "tasks.max" in text


def _count_focus_schema_hits(text: str, focus_term: str) -> int:
    if not focus_term:
        return 0

    escaped = re.escape(focus_term.lower())
    lowered = text.lower()
    patterns = [
        rf"{escaped}[^\n]{{0,120}}type\s*[:=]\s*[\"']?(integer|number|numeric|bigint|int|float|decimal)",
        rf"type\s*[:=]\s*[\"']?(integer|number|numeric|bigint|int|float|decimal)[^\n]{{0,120}}{escaped}",
        rf"\b{escaped}\b\s*:\s*(int|float|decimal)",
        rf"\b{escaped}\b[^\n]{{0,120}}column\((integer|biginteger|numeric|float|decimal)",
        rf"\b{escaped}\b[^\n,]{{0,80}}(int|integer|bigint|numeric|decimal|float)",
    ]
    return sum(len(re.findall(pattern, lowered, re.IGNORECASE)) for pattern in patterns)


def _parse_pom(text: str) -> tuple[int, int, bool]:
    dependency_count = len(re.findall(r"<dependency\b", text))
    volatile_hits = len(re.findall(r"SNAPSHOT", text, re.IGNORECASE))
    has_tests = bool(re.search(r"junit|testng|mockito", text, re.IGNORECASE))
    return dependency_count, volatile_hits, has_tests


def _parse_gradle(text: str) -> tuple[int, int, bool]:
    dependency_count = len(DEPENDENCY_LINE_PATTERN.findall(text))
    volatile_hits = len(VOLATILE_GRADLE_PATTERN.findall(text))
    has_tests = bool(re.search(r"junit|testng|mockito", text, re.IGNORECASE))
    return dependency_count, volatile_hits, has_tests


def _parse_requirements(text: str) -> tuple[int, int, bool]:
    dependency_count = 0
    volatile_hits = 0
    has_tests = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("-r"):
            continue
        dependency_count += 1
        if not any(operator in line for operator in ("==", "~=", ">=", "<=", "!=", ">", "<")):
            volatile_hits += 1
        if any(tool in line.lower() for tool in TEST_TEXT_HINTS):
            has_tests = True
    return dependency_count, volatile_hits, has_tests


def _parse_setup_cfg(text: str) -> tuple[int, int, bool]:
    dependency_count = 0
    volatile_hits = 0
    has_tests = False
    capture = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("["):
            capture = stripped in {"[options]", "[options.extras_require]"}
            continue
        if not capture or not stripped or "=" in stripped:
            continue
        dependency_count += 1
        if not any(operator in stripped for operator in ("==", "~=", ">=", "<=", "!=", ">", "<")):
            volatile_hits += 1
        if any(tool in stripped.lower() for tool in TEST_TEXT_HINTS):
            has_tests = True
    return dependency_count, volatile_hits, has_tests


def _parse_setup_py(text: str) -> tuple[int, int, bool]:
    matches = re.findall(r"['\"]([A-Za-z0-9_.-]+(?:[<>=!~].+?)?)['\"]", text)
    dependency_count = len(matches)
    volatile_hits = 0
    has_tests = False
    for match in matches:
        if not any(operator in match for operator in ("==", "~=", ">=", "<=", "!=", ">", "<")):
            volatile_hits += 1
        if any(tool in match.lower() for tool in TEST_TEXT_HINTS):
            has_tests = True
    return dependency_count, volatile_hits, has_tests


def _parse_pyproject(text: str) -> tuple[int, int, bool]:
    if tomllib is None:
        return _parse_requirements(text)

    try:
        data = tomllib.loads(text)
    except Exception:
        return _parse_requirements(text)

    dependencies: list[str] = []
    has_tests = False

    project = data.get("project", {})
    project_dependencies = project.get("dependencies", [])
    if isinstance(project_dependencies, list):
        dependencies.extend(item for item in project_dependencies if isinstance(item, str))

    optional_dependencies = project.get("optional-dependencies", {})
    if isinstance(optional_dependencies, dict):
        for group_name, group_dependencies in optional_dependencies.items():
            if isinstance(group_dependencies, list):
                dependencies.extend(item for item in group_dependencies if isinstance(item, str))
                if "test" in group_name.lower():
                    has_tests = True

    tool = data.get("tool", {})
    if isinstance(tool, dict) and "pytest" in tool:
        has_tests = True

    dependency_count = len(dependencies)
    volatile_hits = 0
    for dependency in dependencies:
        if not any(operator in dependency for operator in ("==", "~=", ">=", "<=", "!=", ">", "<")):
            volatile_hits += 1
        if any(tool_name in dependency.lower() for tool_name in TEST_TEXT_HINTS):
            has_tests = True

    return dependency_count, volatile_hits, has_tests


def _apply_metadata(repo: RepoMetrics, metadata: dict | None) -> None:
    defaults = {}
    overrides = {}

    if metadata:
        defaults = metadata.get("default_values", {})
        overrides = metadata.get("overrides", {})

    repo_override = overrides.get(repo.name, {})

    business = repo_override.get("business_criticality", defaults.get("business_criticality", 3))
    exposure = repo_override.get("operational_exposure", defaults.get("operational_exposure", 3))

    repo.business_criticality = int(business)
    repo.operational_exposure = int(exposure)
    repo.notes = str(repo_override.get("notes", ""))

    if metadata and repo.name not in overrides:
        repo.input_warnings.append("metadata manual ausente; usando criticidade/exposicao padrao")


def analyze_repository(
    repo_root: Path,
    metadata: dict | None = None,
    focus_term: str | None = None,
) -> RepoMetrics:
    repo = RepoMetrics(name=repo_root.name, path=repo_root.resolve())
    _apply_metadata(repo, metadata)
    repo.focus_term = (focus_term or "").strip().lower()

    stacks: set[str] = set()
    package_buckets: set[str] = set()
    module_dirs: set[Path] = set()
    volatile_dependency_hits = 0

    for path in _iter_files(repo_root):
        relative_path = path.relative_to(repo_root)
        text = _safe_read_text(path) if path.suffix.lower() in TEXT_SUFFIXES or path.name in MODULE_MARKERS else ""
        lowered_name = path.name.lower()

        if path.name in MODULE_MARKERS:
            module_dirs.add(path.parent)

        if path.name in BUILD_HINTS:
            repo.build_wrapper_present = True

        if path.name in CI_FILE_HINTS:
            repo.ci_present = True

        if ".github" in path.parts and "workflows" in path.parts:
            repo.ci_present = True

        if path.name in DEPLOY_HINTS or any(part.lower() in {"helm", "charts", "k8s", "deploy", "manifests"} for part in path.parts):
            repo.deploy_manifest_present = True

        if path.name in LINT_FILE_HINTS:
            repo.lint_present = True

        if text and any(hint in text.lower() for hint in LINT_TEXT_HINTS):
            repo.lint_present = True

        if text and _looks_like_connector_config(path, text):
            stacks.add("kafka-connect")
            repo.connector_count += 1
            repo.topic_count += _count_topics(text)

        if text and repo.focus_term:
            occurrences = text.lower().count(repo.focus_term)
            if occurrences > 0:
                repo.focus_occurrences += occurrences
                repo.focus_files += 1
                repo.focus_schema_hits += _count_focus_schema_hits(text, repo.focus_term)

        if lowered_name == "pom.xml":
            stacks.add("java")
            dependency_count, volatile_hits, has_tests = _parse_pom(text)
            repo.dependency_count += dependency_count
            volatile_dependency_hits += volatile_hits
            repo.test_framework_present = repo.test_framework_present or has_tests
        elif lowered_name in {"build.gradle", "build.gradle.kts"}:
            stacks.add("java")
            dependency_count, volatile_hits, has_tests = _parse_gradle(text)
            repo.dependency_count += dependency_count
            volatile_dependency_hits += volatile_hits
            repo.test_framework_present = repo.test_framework_present or has_tests
        elif lowered_name == "requirements.txt" or lowered_name.startswith("requirements-"):
            stacks.add("python")
            dependency_count, volatile_hits, has_tests = _parse_requirements(text)
            repo.dependency_count += dependency_count
            volatile_dependency_hits += volatile_hits
            repo.test_framework_present = repo.test_framework_present or has_tests
        elif lowered_name == "setup.cfg":
            stacks.add("python")
            dependency_count, volatile_hits, has_tests = _parse_setup_cfg(text)
            repo.dependency_count += dependency_count
            volatile_dependency_hits += volatile_hits
            repo.test_framework_present = repo.test_framework_present or has_tests
        elif lowered_name == "setup.py":
            stacks.add("python")
            dependency_count, volatile_hits, has_tests = _parse_setup_py(text)
            repo.dependency_count += dependency_count
            volatile_dependency_hits += volatile_hits
            repo.test_framework_present = repo.test_framework_present or has_tests
        elif lowered_name == "pyproject.toml":
            stacks.add("python")
            dependency_count, volatile_hits, has_tests = _parse_pyproject(text)
            repo.dependency_count += dependency_count
            volatile_dependency_hits += volatile_hits
            repo.test_framework_present = repo.test_framework_present or has_tests

        if path.suffix.lower() not in CODE_SUFFIXES:
            continue

        if path.suffix.lower() in {".java", ".kt"}:
            stacks.add("java")
        elif path.suffix.lower() == ".py":
            stacks.add("python")

        file_loc = _count_effective_loc(text)
        repo.max_file_loc = max(repo.max_file_loc, file_loc)
        if file_loc > 400:
            repo.large_files += 1

        if _is_test_path(relative_path):
            repo.test_files += 1
            repo.test_loc += file_loc
        else:
            repo.code_files += 1
            repo.effective_loc += file_loc
            repo.complexity_tokens += len(CONTROL_FLOW_PATTERN.findall(text))
            package_buckets.add(_topology_bucket(relative_path))

    if repo.code_files > 0 and not module_dirs:
        module_dirs.add(repo_root)

    if repo.connector_count > 0 and not module_dirs:
        module_dirs.add(repo_root)

    repo.module_count = len(module_dirs)
    repo.package_roots = len(package_buckets) if package_buckets else max(repo.connector_count, 1 if repo.code_files else 0)
    repo.stacks = sorted(stacks) if stacks else ["unknown"]

    if repo.dependency_count > 0:
        repo.volatile_dependency_ratio = min(1.0, volatile_dependency_hits / repo.dependency_count)
    else:
        repo.volatile_dependency_ratio = 0.0

    return repo
