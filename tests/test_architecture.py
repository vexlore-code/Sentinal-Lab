"""Architecture boundary test (Section 19): FAILS THE BUILD if src/domain/ imports any adapter or external framework."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMAIN_DIR = ROOT / "src" / "domain"

STDLIB = set(sys.stdlib_module_names)
FORBIDDEN_PREFIXES = (
    "src.adapters",
    "src.api",
    "src.worker",
    "fastapi",
    "starlette",
    "uvicorn",
    "httpx",
    "requests",
    "sqlite3",
    "yaml",
    "pydantic",
    "opentelemetry",
    "kubernetes",
    "git",
    "openai",
    "anthropic",
    "google",
)


def test_domain_core_imports_only_stdlib_and_domain():
    py_files = [p for p in DOMAIN_DIR.rglob("*.py") if not p.name.startswith("._")]
    assert py_files, "Expected domain core Python files in src/domain/"
    violations: list[str] = []

    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if alias.name.startswith(FORBIDDEN_PREFIXES) or top not in STDLIB:
                        violations.append(f"{path.name}: forbidden import '{alias.name}'")
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    # Relative import inside src.domain is allowed if it stays in domain
                    continue
                mod = node.module or ""
                top = mod.split(".")[0]
                if mod.startswith(FORBIDDEN_PREFIXES) or (top not in STDLIB and not mod.startswith("src.domain")):
                    violations.append(f"{path.name}: forbidden from-import '{mod}'")

    assert not violations, "Hexagonal Architecture violation in src/domain/:\n" + "\n".join(violations)
