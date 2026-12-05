"""Create an ignored, isolated desired-state repository for the local Git demo.

Values come from the selected fixture's actual revisions, never expected answers.
Existing repositories are reused, not reset. No remote is created or pushed.
"""

import argparse
from pathlib import Path
import re
import subprocess
import yaml

from backend.adapters.fixture_loader import FixtureScenarioRepository


def setup(root, scenario, model=None):
    base = root / "backend/data/gitops"
    source = base / "demo-source"
    policy = yaml.safe_load((root / "config/agent.yaml").read_text())
    if not (source / ".git").exists():
        source.mkdir(parents=True, exist_ok=True)
        fixture = FixtureScenarioRepository(root / "problem/fixtures/corrected").load(
            scenario
        )
        documents = {}
        for revision in sorted(
            fixture.config_revisions, key=lambda r: r["committed_at"]
        ):
            path = revision.get("path", "")
            if not any(
                path.startswith(prefix) for prefix in policy["gitops"]["allowed_paths"]
            ):
                continue
            if ".." in Path(path).parts or Path(path).is_absolute():
                raise ValueError("Invalid desired-state path")
            document = documents.setdefault(
                path,
                {
                    "apiVersion": "networking.istio.io/v1",
                    "kind": revision["object_kind"],
                    "metadata": {"name": revision["object_name"]},
                    "spec": {"host": revision["object_name"]},
                },
            )
            current = document["spec"]
            tokens = revision["field"].split(".")
            for index, token in enumerate(tokens):
                if "[" in token:
                    raise ValueError("Use a pool-limit fixture for the local Git demo")
                if index == len(tokens) - 1:
                    raw = str(revision["current_value"])
                    current[token] = int(raw) if re.fullmatch(r"-?\d+", raw) else raw
                else:
                    current = current.setdefault(token, {})
        if not documents:
            raise ValueError("No supported desired-state resources in this fixture")
        for relative, document in documents.items():
            path = source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(yaml.safe_dump(document, sort_keys=False))
        subprocess.run(
            ["git", "init", "-b", "main", str(source)], check=True, capture_output=True
        )
        subprocess.run(["git", "add", "."], cwd=source, check=True, capture_output=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Sentinal Local Demo",
                "-c",
                "user.email=demo@local.invalid",
                "commit",
                "-m",
                "Import observed desired-state values",
            ],
            cwd=source,
            check=True,
            capture_output=True,
        )
    policy["gitops"].update(
        mode="local", repository_path=str(source), workspace=str(base / "workspaces")
    )
    if model:
        policy["reasoning"].update(
            adapter="ollama", ollama_model=model, **policy["reasoning"]["local_profile"]
        )
    path = base / "demo-agent.yaml"
    path.write_text(yaml.safe_dump(policy, sort_keys=False))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="G")
    parser.add_argument("--model")
    args = parser.parse_args()
    print(setup(Path(__file__).resolve().parents[1], args.scenario, args.model))


if __name__ == "__main__":
    main()
