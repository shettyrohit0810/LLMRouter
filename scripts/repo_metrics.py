#!/usr/bin/env python3
"""Rerunnable repository metrics for LLMRouter.

Walks the repo tree (excluding venvs, VCS metadata, caches, and its own
output directory) and computes file/class/function/LOC counts, the
largest modules/classes/functions, external dependencies (parsed from
pyproject.toml), and counts of routers, CLI commands, configs, and
tests. Writes docs/metrics/repository_metrics.json (machine-readable)
and docs/metrics/repository_metrics.md (human-readable).

Usage: python scripts/repo_metrics.py
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "docs" / "metrics"

EXCLUDED_DIR_NAMES = {
    ".venv",
    ".git",
    "__pycache__",
    ".code-review-graph",
    "node_modules",
}
EXCLUDED_DIR_SUFFIXES = (".egg-info",)
EXCLUDED_PATH_PREFIXES = (OUTPUT_DIR,)

SOURCE_EXTENSIONS = {".py", ".yaml", ".yml", ".md", ".sh", ".toml"}


def is_excluded(path: Path) -> bool:
    for part in path.parts:
        if part in EXCLUDED_DIR_NAMES or part.endswith(EXCLUDED_DIR_SUFFIXES):
            return True
    for prefix in EXCLUDED_PATH_PREFIXES:
        try:
            path.relative_to(prefix)
            return True
        except ValueError:
            continue
    return False


def iter_files(extensions: set[str] | None = None) -> list[Path]:
    files = []
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file() or is_excluded(path):
            continue
        if extensions is not None and path.suffix not in extensions:
            continue
        files.append(path)
    return files


def node_loc(node: ast.AST) -> int:
    end = getattr(node, "end_lineno", None)
    start = getattr(node, "lineno", None)
    if end is None or start is None:
        return 0
    return end - start + 1


def analyze_python_files(py_files: list[Path]) -> dict:
    total_loc = 0
    total_classes = 0
    total_functions = 0
    total_methods = 0
    module_loc: list[tuple[str, int]] = []
    class_loc: list[tuple[str, int]] = []
    function_loc: list[tuple[str, int]] = []
    parse_errors: list[str] = []

    for path in py_files:
        rel = str(path.relative_to(REPO_ROOT))
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as exc:
            parse_errors.append(f"{rel}: {exc}")
            continue

        loc = len(text.splitlines())
        total_loc += loc
        module_loc.append((rel, loc))

        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            parse_errors.append(f"{rel}: {exc}")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                total_classes += 1
                class_loc.append((f"{rel}:{node.name}", node_loc(node)))
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        total_methods += 1
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total_functions += 1
                function_loc.append((f"{rel}:{node.name}", node_loc(node)))

    module_loc.sort(key=lambda item: item[1], reverse=True)
    class_loc.sort(key=lambda item: item[1], reverse=True)
    function_loc.sort(key=lambda item: item[1], reverse=True)

    return {
        "total_python_files": len(py_files),
        "total_lines_of_code": total_loc,
        "total_classes": total_classes,
        "total_functions": total_functions,
        "total_methods": total_methods,
        "total_free_functions": total_functions - total_methods,
        "largest_modules": [{"file": f, "loc": n} for f, n in module_loc[:10]],
        "largest_classes": [{"class": c, "loc": n} for c, n in class_loc[:10]],
        "largest_functions": [{"function": f, "loc": n} for f, n in function_loc[:10]],
        "parse_errors": parse_errors,
    }


def parse_external_dependencies() -> dict:
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    base_match = re.search(r"\ndependencies\s*=\s*\[(.*?)\]", text, re.DOTALL)
    base_deps = re.findall(r'"([^"]+)"', base_match.group(1)) if base_match else []

    optional_deps: dict[str, list[str]] = {}
    opt_section = re.search(r"\[project\.optional-dependencies\](.*?)(?=\n\[|\Z)", text, re.DOTALL)
    if opt_section:
        for key_match in re.finditer(
            r"(\w[\w-]*)\s*=\s*\[(.*?)\]", opt_section.group(1), re.DOTALL
        ):
            key, body = key_match.groups()
            optional_deps[key] = re.findall(r'"([^"]+)"', body)

    return {"base": sorted(base_deps), "optional": optional_deps}


def count_routers() -> dict:
    models_dir = REPO_ROOT / "llmrouter" / "models"
    builtin = sorted(
        p.name
        for p in models_dir.iterdir()
        if p.is_dir()
        and p.name != "__pycache__"
        and ((p / "__init__.py").exists() or (p / "router.py").exists())
    )
    custom_dir = REPO_ROOT / "custom_routers"
    plugin_examples = sorted(
        p.name
        for p in custom_dir.iterdir()
        if p.is_dir() and p.name != "__pycache__" and (p / "router.py").exists()
    )
    return {
        "builtin_router_packages": builtin,
        "builtin_router_count": len(builtin),
        "plugin_example_routers": plugin_examples,
        "plugin_example_router_count": len(plugin_examples),
        "total_router_implementations": len(builtin) + len(plugin_examples),
    }


def count_cli_commands() -> dict:
    main_cli = REPO_ROOT / "llmrouter" / "cli" / "router_main.py"
    text = main_cli.read_text(encoding="utf-8")
    commands = re.findall(r'add_parser\(\s*\n?\s*["\']([\w-]+)["\']', text)
    return {"cli_command_count": len(commands), "cli_commands": commands}


def count_configs() -> dict:
    configs_yaml = list((REPO_ROOT / "configs").rglob("*.yaml"))
    custom_router_configs = list((REPO_ROOT / "custom_routers").rglob("config.yaml"))
    return {
        "configs_dir_yaml_count": len(configs_yaml),
        "custom_router_config_count": len(custom_router_configs),
        "total_config_count": len(configs_yaml) + len(custom_router_configs),
    }


def count_tests() -> dict:
    plugin_test = REPO_ROOT / "tests" / "test_plugin_system.py"
    openclaw_test = REPO_ROOT / "tests" / "test_openclaw_http_tool_calls.py"

    pytest_collectible = 0
    for test_file in (plugin_test, openclaw_test):
        if not test_file.exists():
            continue
        tree = ast.parse(test_file.read_text(encoding="utf-8"), filename=str(test_file))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith(
                "test_"
            ):
                pytest_collectible += 1

    standalone_dirs = [REPO_ROOT / "tests" / "train_test", REPO_ROOT / "tests" / "inference_test"]
    standalone_scripts = 0
    for d in standalone_dirs:
        if d.exists():
            standalone_scripts += len(list(d.glob("*.py")))

    other_test_files = [
        p for p in (REPO_ROOT / "tests").glob("*.py") if p not in (plugin_test, openclaw_test)
    ]

    return {
        "pytest_collectible_test_functions": pytest_collectible,
        "pytest_collectible_files": [
            str(p.relative_to(REPO_ROOT)) for p in (plugin_test, openclaw_test) if p.exists()
        ],
        "standalone_verification_scripts": standalone_scripts,
        "standalone_script_dirs": [str(d.relative_to(REPO_ROOT)) for d in standalone_dirs],
        "other_top_level_test_files": [str(p.relative_to(REPO_ROOT)) for p in other_test_files],
    }


def build_metrics() -> dict:
    all_source_files = iter_files(SOURCE_EXTENSIONS)
    py_files = [p for p in all_source_files if p.suffix == ".py"]

    return {
        "repo_root": str(REPO_ROOT),
        "totals": {
            "total_source_files": len(all_source_files),
            "source_extensions_counted": sorted(SOURCE_EXTENSIONS),
        },
        "python_analysis": analyze_python_files(py_files),
        "external_dependencies": parse_external_dependencies(),
        "routers": count_routers(),
        "cli": count_cli_commands(),
        "configs": count_configs(),
        "tests": count_tests(),
    }


def render_markdown(m: dict) -> str:
    lines = [
        "# Repository Metrics",
        "",
        "Generated by `scripts/repo_metrics.py`. Rerun after any",
        "structural change to keep this file current.",
        "",
    ]

    lines += [
        "## Totals",
        "",
        f"- Total source files ({', '.join(m['totals']['source_extensions_counted'])}): "
        f"**{m['totals']['total_source_files']}**",
        f"- Python files: **{m['python_analysis']['total_python_files']}**",
        f"- Lines of code (Python): **{m['python_analysis']['total_lines_of_code']}**",
        f"- Classes: **{m['python_analysis']['total_classes']}**",
        f"- Functions (total): **{m['python_analysis']['total_functions']}** "
        f"({m['python_analysis']['total_methods']} methods, "
        f"{m['python_analysis']['total_free_functions']} free functions)",
        "",
    ]

    for key, title in (
        ("largest_modules", "Largest Modules (by LOC)"),
        ("largest_classes", "Largest Classes (by LOC)"),
        ("largest_functions", "Largest Functions (by LOC)"),
    ):
        lines.append(f"## {title}")
        lines.append("")
        id_key = {
            "largest_modules": "file",
            "largest_classes": "class",
            "largest_functions": "function",
        }[key]
        lines.append(f"| {id_key.capitalize()} | LOC |")
        lines.append("|---|---|")
        for entry in m["python_analysis"][key]:
            lines.append(f"| `{entry[id_key]}` | {entry['loc']} |")
        lines.append("")

    if m["python_analysis"]["parse_errors"]:
        lines.append("## Parse Errors")
        lines.append("")
        for err in m["python_analysis"]["parse_errors"]:
            lines.append(f"- {err}")
        lines.append("")

    lines.append("## External Dependencies")
    lines.append("")
    lines.append(f"Base ({len(m['external_dependencies']['base'])}):")
    lines.append("")
    for dep in m["external_dependencies"]["base"]:
        lines.append(f"- `{dep}`")
    lines.append("")
    for extra, deps in m["external_dependencies"]["optional"].items():
        lines.append(f"Optional extra `{extra}`:")
        lines.append("")
        for dep in deps:
            lines.append(f"- `{dep}`")
        lines.append("")

    r = m["routers"]
    lines += [
        "## Routers",
        "",
        f"- Built-in router packages (`llmrouter/models/*`): **{r['builtin_router_count']}** "
        f"({', '.join(r['builtin_router_packages'])})",
        f"- Plugin example routers (`custom_routers/*`): **{r['plugin_example_router_count']}** "
        f"({', '.join(r['plugin_example_routers'])})",
        f"- Total router implementations: **{r['total_router_implementations']}**",
        "",
        "Note: `llmrouter list-routers` reports 25 inference-registered names because "
        "several routers are registered under multiple aliases (e.g. `causallm_router` / "
        "`causallmrouter`) that map to the same class. This count is of distinct "
        "implementations, not registry entries.",
        "",
    ]

    c = m["cli"]
    lines += [
        "## CLI Commands",
        "",
        f"- Count: **{c['cli_command_count']}**",
        f"- Commands: {', '.join('`' + x + '`' for x in c['cli_commands'])}",
        "",
    ]

    cfg = m["configs"]
    lines += [
        "## Configurations",
        "",
        f"- `configs/**/*.yaml`: **{cfg['configs_dir_yaml_count']}**",
        f"- `custom_routers/*/config.yaml`: **{cfg['custom_router_config_count']}**",
        f"- Total: **{cfg['total_config_count']}**",
        "",
    ]

    t = m["tests"]
    lines += [
        "## Tests",
        "",
        f"- Pytest-collectible test functions: **{t['pytest_collectible_test_functions']}** "
        f"(in {', '.join('`' + x + '`' for x in t['pytest_collectible_files'])})",
        f"- Standalone verification scripts (not pytest-collectible): "
        f"**{t['standalone_verification_scripts']}** "
        f"(in {', '.join('`' + x + '`' for x in t['standalone_script_dirs'])})",
        "",
    ]

    return "\n".join(lines) + "\n"


def main() -> None:
    metrics = build_metrics()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = OUTPUT_DIR / "repository_metrics.json"
    json_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    md_path = OUTPUT_DIR / "repository_metrics.md"
    md_path.write_text(render_markdown(metrics), encoding="utf-8")

    pa = metrics["python_analysis"]
    print(
        f"Analyzed {metrics['totals']['total_source_files']} source files "
        f"({pa['total_python_files']} Python, {pa['total_lines_of_code']} LOC, "
        f"{pa['total_classes']} classes, {pa['total_functions']} functions)."
    )
    print(f"Wrote {json_path.relative_to(REPO_ROOT)} and {md_path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
