"""Build a fixture-derived PR proposal. No Git process, remote or cluster access."""

from difflib import unified_diff
import json
from pathlib import Path, PurePosixPath
import re

import yaml


def _value(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def _fragment(revision, changes, value_key):
    # Fixtures contain field deltas, not the complete repository manifest.
    document = {"kind": revision["object_kind"], "metadata": {"name": revision["object_name"]}, "spec": {}}
    for change in changes:
        parts = change["field"].split(".")
        if not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", part) for part in parts):
            raise ValueError("Only evidenced dotted field paths can be projected.")
        node = document if parts[0] == "spec" else document["spec"]
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise ValueError("Overlapping field deltas need manual reconciliation.")
        if parts[-1] in node:
            raise ValueError("Duplicate field deltas need manual reconciliation.")
        node[parts[-1]] = _value(change[value_key])
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)


class DryRunGitRemediation:
    def __init__(self, target_branch):
        self.target_branch = target_branch

    @classmethod
    def from_config(cls, path):
        config = yaml.safe_load(Path(path).read_text()) or {}
        return cls(config.get("git_remediation", {}).get("target_branch"))

    def draft_revert(self, incident, revisions, approval_roles):
        attribution = incident["_attribution"]
        candidates = attribution.get("candidates", [])
        if attribution.get("status") != "ATTRIBUTED" or not candidates or not self.target_branch:
            return None
        candidate = candidates[0]
        primary = next((r for r in revisions if r.get("id") == candidate.get("change_id")
                        and all(r.get(key) == candidate.get(key) for key in
                                ("commit_sha", "object_kind", "object_name", "field"))), None)
        if not primary or not all(primary.get(key) for key in ("repository", "path", "commit_sha")):
            return None
        path = primary["path"]
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts or "\n" in path or "\r" in path:
            return None
        siblings = [r for r in revisions if all(r.get(key) == primary.get(key) for key in
                    ("repository", "path", "commit_sha", "object_kind", "object_name"))]
        if any(not all(key in r for key in ("id", "field", "current_value", "previous_value")) for r in siblings):
            return None
        changes = [{"revision_id": r["id"], "field": r["field"],
                    "before": r["current_value"], "after": r["previous_value"]} for r in siblings]
        try:
            current = _fragment(primary, changes, "before")
            restored = _fragment(primary, changes, "after")
        except (ValueError, TypeError):
            return None
        before_lines, after_lines = current.splitlines(keepends=True), restored.splitlines(keepends=True)
        diff = "".join(unified_diff(before_lines, after_lines, fromfile=f"a/{path}", tofile=f"b/{path}",
                                    n=max(len(before_lines), len(after_lines))))
        if not diff:
            return None
        rollback = next((a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"), {})
        ownership = next((f for f in rollback.get("evidence", []) if f["guard"] == "self-heal-ownership"), None)
        if ownership is None:
            return None
        controller = ownership.get("controller", {})
        evidence_ids = list(dict.fromkeys([e["id"] for e in attribution["evidence"]] + [r["id"] for r in siblings]))
        approvals = [f"Repository maintainer for {primary['repository']}",
                     f"GitOps application owner for {controller.get('app') or controller.get('name') or 'the owning controller'}",
                     "Incident approver with a configured role: " + ", ".join(approval_roles)]
        note = "Fixture-projected YAML fragment only; the full repository file is unavailable. Verify context and later changes on the target branch before applying or opening a PR."
        title = f"Revert {primary['commit_sha']} for {primary['object_kind']}/{primary['object_name']}"
        body = "\n".join([
            "Dry run — not opened. Draft proposal only; no approval has been granted.",
            f"Incident: {incident['incident_id']}",
            f"Repository: {primary['repository']}", f"File: {path}",
            f"Target branch: {self.target_branch}", f"Attributed commit: {primary['commit_sha']}",
            "", "Why the cluster was not patched directly:", ownership["reason"],
            "", "Restore the fixture-supported fields of this object/file from the attributed commit:",
            *[f"- {c['field']}: {c['before']} → {c['after']} ({c['revision_id']})" for c in changes],
            "", "Evidence IDs: " + ", ".join(evidence_ids),
            "", "Required approvals before opening/merging and controller sync:",
            *[f"- {approval}" for approval in approvals],
            "Specific reviewer identities are not supplied by the fixture; the operator must confirm them.",
            "", note,
            "No Git command, push, GitHub request or cluster patch was performed. CI, conflicts and sync safety are not evaluated by this draft.",
        ])
        return {"incident_id": incident["incident_id"], "repository": primary["repository"], "path": path,
                "target_branch": self.target_branch, "commit_sha": primary["commit_sha"],
                "title": title, "body": body, "diff": diff, "changes": changes,
                "evidence_ids": evidence_ids, "required_approvals": approvals,
                "dry_run": True, "draft": True, "opened": False, "diff_scope": note}
