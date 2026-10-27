"""The CLI must stay an independent HTTP client, not a server re-user."""

from __future__ import annotations

import ast
from pathlib import Path

CLI_ROOT = Path(__file__).resolve().parents[3] / "src" / "translaguard" / "cli"

SERVER_PACKAGES = {
    "translaguard.application",
    "translaguard.domain",
    "translaguard.infrastructure",
    "translaguard.presentation",
}
SERVER_LIBRARIES = {
    "fastapi",
    "google",
    "redis",
    "sqlalchemy",
    "starlette",
}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                modules.add("translaguard.cli")
            elif node.module:
                modules.add(node.module)
    return modules


def _cli_modules() -> list[Path]:
    return sorted(CLI_ROOT.glob("*.py"))


def test_cli_modules_exist() -> None:
    names = {path.name for path in _cli_modules()}

    assert {
        "__init__.py",
        "__main__.py",
        "auth.py",
        "client.py",
        "credentials.py",
        "errors.py",
        "inputs.py",
        "main.py",
    } <= names


def test_cli_imports_no_server_application_or_infrastructure_code() -> None:
    violations: dict[str, set[str]] = {}

    for path in _cli_modules():
        offenders = {
            module
            for module in _imported_modules(path)
            if module in SERVER_PACKAGES
            or any(module.startswith(f"{package}.") for package in SERVER_PACKAGES)
        }
        if offenders:
            violations[path.name] = offenders

    assert violations == {}


def test_cli_imports_no_server_frameworks() -> None:
    violations: dict[str, set[str]] = {}

    for path in _cli_modules():
        offenders = {
            module
            for module in _imported_modules(path)
            if module.split(".", maxsplit=1)[0] in SERVER_LIBRARIES
        }
        if offenders:
            violations[path.name] = offenders

    assert violations == {}
