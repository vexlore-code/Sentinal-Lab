"""Field-level Git changes in isolated clones; GitHub writes require explicit config.

The default mode is disabled. Local mode creates a real local commit, but labels
the PR/CI/sync stand-in simulated. It never claims a GitHub PR was opened.
"""

from copy import deepcopy
import difflib
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4
from urllib.request import Request, urlopen
import yaml

from backend.core.lifecycle import IncidentError
from backend.adapters.outbound import outbound


def field_location(document, field):
    current = document.get("spec", document)
    tokens = field.split(".")
    for index, token in enumerate(tokens):
        match = re.fullmatch(r"([^\[\]]+)(?:\[([^\]]+)\])?", token)
        if match is None:
            raise ValueError("Unsupported configuration field path")
        key, selector = match.groups()
        if index == len(tokens) - 1 and selector is None:
            if not isinstance(current, dict) or key not in current:
                raise ValueError("Target field does not exist")
            return current, key
        current = current[key]
        if selector is not None:
            current = (
                current[int(selector)]
                if selector.isdigit()
                else next(item for item in current if item.get("name") == selector)
            )
    raise ValueError("The target must be an existing scalar field")


class GitPullRequestAdapter:
    def __init__(self, config, root):
        self.config, self.root = config, root

    def command(self, args, cwd, allowed_codes=(0,)):
        with outbound.call(
            "git:" + str(self.config["repository_path"]), self.config["outbound"]
        ):
            result = subprocess.run(
                args,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=self.config["timeout_seconds"],
            )
            if result.returncode not in allowed_codes:
                raise RuntimeError(
                    f"{args[0]} operation failed (exit {result.returncode})"
                )
        if result.returncode not in allowed_codes:
            raise RuntimeError(f"{args[0]} operation failed (exit {result.returncode})")
        return result.stdout.strip()

    def create(self, saga):
        if self.config["mode"] not in ("local", "github"):
            raise IncidentError(
                "GITOPS_NOT_CONFIGURED",
                "Configure a GitOps repository before creating a change",
                503,
            )
        source = Path(self.config["repository_path"]).expanduser().resolve()
        if not self.config["repository_path"] or not source.is_dir():
            raise IncidentError(
                "GITOPS_NOT_CONFIGURED",
                "GitOps repository directory is unavailable",
                503,
            )
        relative = saga["path"]
        if (
            Path(relative).is_absolute()
            or ".." in Path(relative).parts
            or not any(relative.startswith(p) for p in self.config["allowed_paths"])
        ):
            raise IncidentError(
                "GIT_PATH_REFUSED", "Path is outside configured GitOps resources"
            )
        workspace = self.root / self.config["workspace"] / saga["saga_id"]
        workspace.parent.mkdir(parents=True, exist_ok=True)
        clone_source = str(source)
        if self.config["mode"] == "github":
            remote = self.command(["git", "remote", "get-url", "origin"], source)
            normalized = remote.removesuffix(".git").replace(
                "git@github.com:", "https://github.com/"
            )
            if normalized != "https://github.com/" + self.config["github_repository"]:
                raise IncidentError(
                    "GIT_REPOSITORY_REFUSED",
                    "Configured target repository and origin differ",
                )
            clone_source = remote
        if not workspace.exists():
            self.command(
                [
                    "git",
                    "clone",
                    "--no-hardlinks",
                    "--branch",
                    self.config["base_branch"],
                    clone_source,
                    str(workspace),
                ],
                self.root,
            )
        branch = "sentinal/" + saga["saga_id"]
        self.command(["git", "checkout", "-B", branch], workspace)
        path = (workspace / relative).resolve()
        if not path.is_relative_to(workspace.resolve()):
            raise IncidentError(
                "GIT_PATH_REFUSED", "Symlink escapes the isolated checkout"
            )
        original = path.read_text()
        document = yaml.safe_load(original)
        target = f"{document.get('kind')}/{document.get('metadata',{}).get('name')}"
        if target != saga["target"]:
            raise IncidentError(
                "GIT_TARGET_REFUSED", "YAML object differs from the evidenced target"
            )
        after = deepcopy(document)
        for change in saga["changes"]:
            node, key = field_location(after, change["field"])
            if str(node[key]) != str(change["before"]):
                raise IncidentError(
                    "GIT_CONFLICT",
                    "Field changed after the proposal; human field-level review required",
                )
            old = node[key]
            value = change["after"]
            node[key] = (
                int(value)
                if isinstance(old, int) and not isinstance(old, bool)
                else float(value) if isinstance(old, float) else value
            )
        rendered = yaml.safe_dump(after, sort_keys=False)
        diff = "".join(
            difflib.unified_diff(
                original.splitlines(True),
                rendered.splitlines(True),
                fromfile=relative,
                tofile=relative,
            )
        )
        if not diff:
            raise IncidentError(
                "GIT_NO_CHANGE", "The proposed field values already match desired state"
            )
        path.write_text(rendered)
        self.command(["git", "add", "--", relative], workspace)
        self.command(
            [
                "git",
                "-c",
                "user.name=Sentinal Ops",
                "-c",
                "user.email=sentinal@local.invalid",
                "commit",
                "-m",
                f"Restore reviewed fields for incident {saga['incident_id']}",
            ],
            workspace,
        )
        commit = self.command(["git", "rev-parse", "HEAD"], workspace)
        result = {
            "branch": branch,
            "commit": commit,
            "workspace": str(workspace),
            "diff": diff,
            "simulation": (
                "local PR/CI/sync stand-in" if self.config["mode"] == "local" else None
            ),
            "url": None,
            "target": saga["target"],
            "path": saga["path"],
            "changes": deepcopy(saga["changes"]),
        }
        if self.config["mode"] == "github":
            remote = self.command(["git", "remote", "get-url", "origin"], source)
            self.command(["git", "remote", "set-url", "origin", remote], workspace)
            self.command(["git", "push", "origin", branch], workspace)
            body = workspace / ".git" / "sentinal-pr-body.txt"
            body.write_text(
                f"Field-level recovery for incident {saga['incident_id']}.\n\nHuman approval, CI and GitOps sync must complete before recovery verification.\n"
            )
            try:
                result["url"] = self.command(
                    [
                        "gh",
                        "pr",
                        "create",
                        "--repo",
                        self.config["github_repository"],
                        "--base",
                        self.config["base_branch"],
                        "--head",
                        branch,
                        "--draft",
                        "--title",
                        f"Review incident recovery {saga['incident_id']}",
                        "--body-file",
                        str(body),
                    ],
                    workspace,
                )
            except Exception:
                self.command(["git", "push", "origin", "--delete", branch], workspace)
                raise
        return result

    def ci(self, prepared):
        if self.config["mode"] == "local":
            return {"passed": True, "source": "simulated local CI"}
        rows = json.loads(
            self.command(
                [
                    "gh",
                    "pr",
                    "checks",
                    prepared["url"],
                    "--repo",
                    self.config["github_repository"],
                    "--json",
                    "state",
                ],
                prepared["workspace"],
                allowed_codes=(0, 8),
            )
        )
        return {
            "passed": bool(rows) and all(row["state"] == "SUCCESS" for row in rows),
            "waiting": not rows
            or any(
                row["state"] in ("PENDING", "QUEUED", "IN_PROGRESS") for row in rows
            ),
            "source": "GitHub checks",
        }

    def inspect(self, saga):
        if self.config["mode"] not in ("local", "github"):
            return None
        workspace = self.root / self.config["workspace"] / saga["saga_id"]
        if not workspace.is_dir():
            return None
        branch = "sentinal/" + saga["saga_id"]
        if self.command(["git", "branch", "--show-current"], workspace) != branch:
            return None
        path = (workspace / saga["path"]).resolve()
        if not path.is_relative_to(workspace.resolve()):
            return None
        document = yaml.safe_load(path.read_text())
        if (
            f"{document.get('kind')}/{document.get('metadata',{}).get('name')}"
            != saga["target"]
        ):
            return None
        for change in saga["changes"]:
            node, key = field_location(document, change["field"])
            if str(node[key]) != str(change["after"]):
                return None
        commit = self.command(["git", "rev-parse", "HEAD"], workspace)
        diff = self.command(
            ["git", "show", "--format=", "HEAD", "--", saga["path"]], workspace
        )
        if not diff:
            return None
        url = None
        if self.config["mode"] == "github":
            rows = json.loads(
                self.command(
                    [
                        "gh",
                        "pr",
                        "list",
                        "--repo",
                        self.config["github_repository"],
                        "--head",
                        branch,
                        "--state",
                        "open",
                        "--json",
                        "url,headRefOid",
                    ],
                    workspace,
                )
            )
            if len(rows) != 1 or rows[0]["headRefOid"] != commit:
                return None
            url = rows[0]["url"]
        return {
            "branch": branch,
            "commit": commit,
            "workspace": str(workspace),
            "url": url,
            "diff": diff,
            "target": saga["target"],
            "path": saga["path"],
            "changes": saga["changes"],
            "simulation": (
                "local PR/CI/sync stand-in" if self.config["mode"] == "local" else None
            ),
        }

    def sync(self, prepared):
        if self.config["sync_adapter"] == "manual":
            return {
                "synced": self.config["mode"] == "local",
                "source": "simulated local sync",
            }
        if self.config["sync_adapter"] != "argocd" or not self.config["argocd_url"]:
            return {"synced": False, "source": "sync adapter not configured"}
        pr = json.loads(
            self.command(
                [
                    "gh",
                    "pr",
                    "view",
                    prepared["url"],
                    "--repo",
                    self.config["github_repository"],
                    "--json",
                    "state,mergeCommit",
                ],
                prepared["workspace"],
            )
        )
        if pr["state"] != "MERGED":
            return {"synced": False, "source": "GitHub PR not merged"}
        token = os.environ.get("ARGOCD_TOKEN", "")
        from urllib.parse import quote

        url = (
            self.config["argocd_url"].rstrip("/")
            + "/api/v1/applications/"
            + quote(self.config["argocd_application"], safe="")
        )
        with outbound.call(
            "argocd:" + self.config["argocd_url"], self.config["outbound"]
        ), urlopen(
            Request(url, headers={"Authorization": "Bearer " + token}),
            timeout=self.config["timeout_seconds"],
        ) as response:
            status = json.load(response)["status"]
        revision = pr["mergeCommit"]["oid"]
        return {
            "synced": status["sync"]["status"] == "Synced"
            and status["sync"]["revision"] == revision
            and status["health"]["status"] == "Healthy",
            "source": "Argo CD API",
            "revision": revision,
        }

    def compensate(self, prepared):
        if self.config["mode"] == "github" and prepared.get("url"):
            pr = json.loads(
                self.command(
                    [
                        "gh",
                        "pr",
                        "view",
                        prepared["url"],
                        "--repo",
                        self.config["github_repository"],
                        "--json",
                        "state",
                    ],
                    prepared["workspace"],
                )
            )
            if pr["state"] == "MERGED":
                compensation = prepared.get("compensating_pr")
                if not compensation:
                    inverse = [
                        {**change, "before": change["after"], "after": change["before"]}
                        for change in prepared["changes"]
                    ]
                    compensation = self.create(
                        {
                            "saga_id": str(uuid4()),
                            "incident_id": "compensation-" + prepared["commit"],
                            "target": prepared["target"],
                            "path": prepared["path"],
                            "changes": inverse,
                        }
                    )
                    prepared["compensating_pr"] = compensation
                return {
                    "compensated": False,
                    "reason": "Merged desired state has a separate compensating draft; human review, CI and sync are required",
                    "compensating_pr": compensation["url"],
                    "compensating_commit": compensation["commit"],
                }
            self.command(
                [
                    "gh",
                    "pr",
                    "close",
                    prepared["url"],
                    "--repo",
                    self.config["github_repository"],
                    "--delete-branch",
                ],
                prepared["workspace"],
            )
        return {
            "compensated": True,
            "source": (
                "local branch retained for audit"
                if self.config["mode"] == "local"
                else "draft PR closed"
            ),
        }
