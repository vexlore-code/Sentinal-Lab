"""Prevent infrastructure libraries from creeping into the domain core."""

import ast
from pathlib import Path


def test_domain_core_has_no_infrastructure_imports():
    forbidden = {
        "fastapi",
        "pydantic",
        "sqlite3",
        "yaml",
        "httpx",
        "requests",
        "anthropic",
        "kubernetes",
        "sqlalchemy",
        "opentelemetry",
        "prometheus_client",
        "subprocess",
        "urllib",
        "http",
        "git",
    }
    for path in Path("backend/core").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            )
            assert not any(
                name.split(".")[0] in forbidden
                or name.startswith("backend.adapters")
                or name.startswith("backend.api")
                for name in names
            ), path
