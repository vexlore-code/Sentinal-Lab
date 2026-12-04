"""GitOps adapter: reads desired state from config/ git history.

Surfaces the last N commits to config/ as a stream of ChangeEvent-shaped
dicts that the attribution pipeline can consume alongside fixture revisions.
No real GitOps controller required — the repo itself is the desired-state store.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    return result.stdout.strip()


def config_change_events(limit: int = 20) -> list[dict]:
    """Return the last `limit` commits that touched config/ as ChangeEvent dicts."""
    log = _git(
        "log",
        f"-{limit}",
        "--pretty=format:%H\t%ae\t%ai\t%s",
        "--",
        "config/",
    )
    if not log:
        return []

    events = []
    for line in log.splitlines():
        parts = line.split("\t", 3)
        if len(parts) < 4:
            continue
        sha, author, committed_at, message = parts
        diff_stat = _git("diff-tree", "--no-commit-id", "-r", "--name-only", sha)
        paths = [p.strip() for p in diff_stat.splitlines() if p.strip().startswith("config/")]
        for path in paths:
            events.append(
                {
                    "source": "gitops",
                    "commit_sha": sha,
                    "author": author,
                    "committed_at": committed_at,
                    "merged_at": committed_at,
                    "synced_at": committed_at,
                    "path": path,
                    "repository": "config",
                    "message": message,
                    "is_emergency": message.upper().startswith("EMERGENCY"),
                    "simulation": "implemented",
                }
            )
    return events
