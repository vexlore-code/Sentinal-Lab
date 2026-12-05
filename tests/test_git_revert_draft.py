"""Dry-run GitOps proposals use fixture data, preserve incidents and never use a remote."""

from copy import deepcopy
import socket
import subprocess

from fastapi.testclient import TestClient
import pytest
import yaml

from backend.api.main import create_app
from backend.adapters.dry_run_git_remediation import DryRunGitRemediation


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("REASONING_ADAPTER", "rules")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(create_app(database_path=tmp_path / "git-draft.db"))


def raw_g(client):
    incident = client.get("/scenarios/G/incident").json()
    with client.app.state.incidents.store.transaction() as tx:
        raw = deepcopy(client.app.state.incidents._get(tx, incident["incident_id"]))
    revisions = deepcopy(list(client.app.state.fixture_repository.load("G").config_revisions))
    return raw, revisions


def projected_documents(diff):
    """Read both sides of a single fixture-fragment unified diff."""
    before, after = [], []
    for line in diff.splitlines(keepends=True):
        if line.startswith(("---", "+++", "@@")):
            continue
        if line.startswith((" ", "-")):
            before.append(line[1:])
        if line.startswith((" ", "+")):
            after.append(line[1:])
    return yaml.safe_load("".join(before)), yaml.safe_load("".join(after))


def test_g_draft_restores_both_fields_and_records_history_without_changing_incident(client, monkeypatch):
    raw, revisions = raw_g(client)
    root = f"/incidents/{raw['incident_id']}"
    before = client.get(root).json()
    history = client.get(root + "/history").json()

    def forbidden(*args, **kwargs):
        raise AssertionError("Drafting must not start a process or connect to a remote.")

    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    response = client.get(root + "/revert-pr-draft")
    assert response.status_code == 200
    draft = response.json()
    assert draft["dry_run"] and draft["draft"] and draft["opened"] is False
    assert draft["repository"] == revisions[0]["repository"]
    assert draft["path"] == revisions[0]["path"]
    assert draft["commit_sha"] == revisions[0]["commit_sha"]
    assert draft["target_branch"] == "main"
    assert draft["diff"].startswith(f"--- a/{draft['path']}\n+++ b/{draft['path']}\n@@")
    current, restored = projected_documents(draft["diff"])
    pool_before = current["spec"]["trafficPolicy"]["connectionPool"]
    pool_after = restored["spec"]["trafficPolicy"]["connectionPool"]
    assert pool_before["tcp"]["maxConnections"] == 20
    assert pool_after["tcp"]["maxConnections"] == 200
    assert pool_before["http"]["http1MaxPendingRequests"] == 10
    assert pool_after["http"]["http1MaxPendingRequests"] == 1024
    assert len(draft["changes"]) == 2
    assert raw["incident_id"] in draft["body"]
    for evidence in raw["_attribution"]["evidence"]:
        assert evidence["id"] in draft["evidence_ids"] and evidence["id"] in draft["body"]
    assert all(approval in draft["body"] for approval in draft["required_approvals"])
    assert "self-heal" in draft["body"] and "full repository file is unavailable" in draft["diff_scope"]
    assert client.get(root).json() == before
    after = client.get(root + "/history").json()
    assert after[:-1] == history
    assert after[-1]["event_type"] == "revert_pr_drafted"
    assert after[-1]["after"] == draft


@pytest.mark.parametrize("scenario", ["A", "F", "H"])
def test_other_incidents_have_no_draft_or_new_history(client, scenario):
    before = client.get(f"/scenarios/{scenario}/incident").json()
    root = f"/incidents/{before['incident_id']}"
    history = client.get(root + "/history").json()
    assert client.get(root + "/revert-pr-draft").status_code == 404
    assert client.get(root).json() == before
    assert client.get(root + "/history").json() == history


def test_unknown_incident_is_not_substituted(client):
    assert client.get("/incidents/missing/revert-pr-draft").status_code == 404


def test_draft_uses_renamed_fixture_identifiers_and_excludes_other_commits_and_files(client):
    raw, revisions = raw_g(client)
    candidate = raw["_attribution"]["candidates"][0]
    candidate.update(change_id="renamed-revision", commit_sha="changed-sha", object_name="renamed-service")
    for index, revision in enumerate(revisions):
        revision.update(id="renamed-revision" if index == 0 else "renamed-sibling", commit_sha="changed-sha",
                        object_name="renamed-service", repository="team/config", path="mesh/renamed.yaml")
    revisions[0].update(current_value="31", previous_value="432")
    revisions.extend([{**revisions[0], "id": "different-commit", "commit_sha": "another-sha"},
                      {**revisions[0], "id": "different-file", "path": "unrelated.yaml"}])
    draft = DryRunGitRemediation("release").draft_revert(raw, revisions, ["operator"])
    assert draft["target_branch"] == "release" and draft["repository"] == "team/config"
    assert draft["path"] == "mesh/renamed.yaml" and "changed-sha" in draft["title"]
    assert "renamed-service" in draft["title"]
    assert {c["revision_id"] for c in draft["changes"]} == {"renamed-revision", "renamed-sibling"}
    current, restored = projected_documents(draft["diff"])
    assert current["spec"]["trafficPolicy"]["connectionPool"]["tcp"]["maxConnections"] == 31
    assert restored["spec"]["trafficPolicy"]["connectionPool"]["tcp"]["maxConnections"] == 432


def test_incomplete_revision_data_does_not_create_a_misleading_draft(client):
    raw, revisions = raw_g(client)
    del revisions[1]["previous_value"]
    assert DryRunGitRemediation("main").draft_revert(raw, revisions, ["operator"]) is None


def test_target_branch_is_loaded_from_configuration(tmp_path):
    path = tmp_path / "agent.yaml"
    path.write_text("git_remediation:\n  target_branch: release-review\n")
    assert DryRunGitRemediation.from_config(path).target_branch == "release-review"
