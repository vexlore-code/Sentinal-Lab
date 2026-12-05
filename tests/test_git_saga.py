import subprocess
from pathlib import Path
import yaml
from fastapi.testclient import TestClient
from backend.api.main import create_app

HUMAN = {
    "actor": "reviewer",
    "role": "operator",
    "note": "Review field-scoped desired-state change.",
}


def configured(tmp_path):
    repo = tmp_path / "desired-state"
    repo.mkdir()
    subprocess.run(
        ["git", "init", "-b", "main", str(repo)], check=True, capture_output=True
    )
    directory = repo / "destinationrules"
    directory.mkdir()
    document = {
        "apiVersion": "networking.istio.io/v1",
        "kind": "DestinationRule",
        "metadata": {"name": "ledger-service"},
        "spec": {
            "host": "ledger-service",
            "trafficPolicy": {
                "connectionPool": {
                    "tcp": {"maxConnections": 20},
                    "http": {"http1MaxPendingRequests": 10},
                }
            },
        },
    }
    (directory / "ledger-service.yaml").write_text(yaml.safe_dump(document))
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@local.invalid",
            "commit",
            "-m",
            "Initial desired state",
        ],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    policy = yaml.safe_load(Path("config/agent.yaml").read_text())
    policy["gitops"].update(
        mode="local", repository_path=str(repo), workspace=str(tmp_path / "workspaces")
    )
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(policy))
    app = create_app(database_path=tmp_path / "saga.db", recovery_path=path)
    client = TestClient(app)
    incident = client.get("/scenarios/G/incident").json()
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    return app, client, repo, incident, action


def test_git_field_change_preserves_emergency_sibling_and_waits_for_humans(tmp_path):
    app, client, repo, incident, action = configured(tmp_path)
    field = next(
        c["field"] for c in action["changes"] if c["field"].endswith("maxConnections")
    )
    body = {
        **HUMAN,
        "action_id": action["action_id"],
        "idempotency_key": "one-pr",
        "fields": [field],
    }
    path = f"/gitops/incidents/{incident['incident_id']}/prepare"
    prepared = client.post(path, json=body)
    assert prepared.status_code == 200, prepared.text
    saga = prepared.json()
    assert saga["phase"] == "PR_PREPARED" and saga["simulation"]
    assert saga["prepared"]["url"] is None
    output = yaml.safe_load(
        (Path(saga["prepared"]["workspace"]) / saga["path"]).read_text()
    )
    pool = output["spec"]["trafficPolicy"]["connectionPool"]
    assert pool["tcp"]["maxConnections"] == 200
    assert pool["http"]["http1MaxPendingRequests"] == 10
    assert (
        yaml.safe_load((repo / saga["path"]).read_text())["spec"]["trafficPolicy"][
            "connectionPool"
        ]["tcp"]["maxConnections"]
        == 20
    )
    assert client.post(path, json=body).json()["saga_id"] == saga["saga_id"]
    advance = f"/gitops/sagas/{saga['saga_id']}/advance"
    assert client.post(advance, json={**HUMAN, "stage": "sync"}).status_code == 409
    for stage, expected in [
        ("approve", "APPROVED"),
        ("ci", "CI_PASSED"),
        ("sync", "SYNC_CONFIRMED"),
    ]:
        response = client.post(advance, json={**HUMAN, "stage": stage})
        assert response.json()["phase"] == expected, response.text
    assert (
        client.get(f"/incidents/{incident['incident_id']}").json()["status"]
        == "VERIFYING"
    )
    assert (
        client.get(f"/incidents/{incident['incident_id']}").json()["verification"]
        is None
    )
    # A synced Git proposal alone must not invent symptom recovery or human closure.
    assert (
        client.get(f"/gitops/sagas/{saga['saga_id']}").json()["proofs"][-1]["source"]
        == "simulated local sync"
    )


def test_git_ci_failure_compensates_and_forbidden_fields_never_prepare(tmp_path):
    app, client, repo, incident, action = configured(tmp_path)
    path = f"/gitops/incidents/{incident['incident_id']}/prepare"
    assert (
        client.post(
            path,
            json={
                **HUMAN,
                "action_id": action["action_id"],
                "idempotency_key": "bad",
                "fields": ["namespace"],
            },
        ).status_code
        == 409
    )
    saga = client.post(
        path,
        json={**HUMAN, "action_id": action["action_id"], "idempotency_key": "good"},
    ).json()
    app.state.git_sagas.adapter.ci = lambda _: {
        "passed": False,
        "source": "injected CI failure",
    }
    advance = f"/gitops/sagas/{saga['saga_id']}/advance"
    client.post(advance, json={**HUMAN, "stage": "approve"})
    failed = client.post(advance, json={**HUMAN, "stage": "ci"}).json()
    assert failed["phase"] == "COMPENSATED"
    assert failed["proofs"][-1]["compensated"]


def test_gitops_default_refuses_to_claim_a_pr_without_configuration(tmp_path):
    client = TestClient(create_app(database_path=tmp_path / "disabled.db"))
    incident = client.get("/scenarios/A/incident").json()
    action = next(
        a for a in incident["plan"]["actions"] if a["ladder_level"] == "roll_back"
    )
    response = client.post(
        f"/gitops/incidents/{incident['incident_id']}/prepare",
        json={**HUMAN, "action_id": action["action_id"], "idempotency_key": "disabled"},
    )
    assert response.status_code == 503


def test_two_api_phase_advance_cannot_dispatch_twice_and_uncertain_outcome_is_held(
    tmp_path,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    app, client, repo, incident, action = configured(tmp_path)
    saga = client.post(
        f"/gitops/incidents/{incident['incident_id']}/prepare",
        json={
            **HUMAN,
            "action_id": action["action_id"],
            "idempotency_key": "phase-lock",
        },
    ).json()
    advance = f"/gitops/sagas/{saga['saga_id']}/advance"
    client.post(advance, json={**HUMAN, "stage": "approve"})
    entered, release = Event(), Event()
    calls = []

    def slow_ci(prepared):
        calls.append(prepared)
        entered.set()
        assert release.wait(5)
        raise TimeoutError("remote acknowledgement unavailable")

    app.state.git_sagas.adapter.ci = slow_ci
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(client.post, advance, json={**HUMAN, "stage": "ci"})
        assert entered.wait(5)
        assert client.post(advance, json={**HUMAN, "stage": "ci"}).status_code == 409
        release.set()
        result = running.result().json()
    assert len(calls) == 1 and result["phase"] == "HUMAN_REVIEW"
    assert result["operation"]["stage"] == "ci"
    assert client.post(advance, json={**HUMAN, "stage": "ci"}).status_code == 409


def test_git_sync_verify_human_close_and_reverse_compensation(tmp_path):
    app, client, repo, incident, action = configured(tmp_path)
    base = f"/gitops/incidents/{incident['incident_id']}/prepare"
    saga = client.post(
        base,
        json={
            **HUMAN,
            "action_id": action["action_id"],
            "idempotency_key": "complete-git",
        },
    ).json()
    advance = f"/gitops/sagas/{saga['saga_id']}/advance"
    for stage, phase in [
        ("approve", "APPROVED"),
        ("ci", "CI_PASSED"),
        ("sync", "SYNC_CONFIRMED"),
        ("verify", "RECOVERY_VERIFIED"),
    ]:
        response = client.post(advance, json={**HUMAN, "stage": stage})
        assert response.json()["phase"] == phase, response.text
    root = f"/incidents/{incident['incident_id']}"
    assert client.get(root).json()["status"] == "VERIFYING"
    assert client.post(root + "/close", json=HUMAN).json()["status"] == "RESOLVED"


def test_git_compensation_undoes_synced_simulator_fields_once(tmp_path):
    app, client, repo, incident, action = configured(tmp_path)
    saga = client.post(
        f"/gitops/incidents/{incident['incident_id']}/prepare",
        json={**HUMAN, "action_id": action["action_id"], "idempotency_key": "undo-git"},
    ).json()
    advance = f"/gitops/sagas/{saga['saga_id']}/advance"
    for stage in ["approve", "ci", "sync"]:
        client.post(advance, json={**HUMAN, "stage": stage})
    response = client.post(advance, json={**HUMAN, "stage": "compensate"})
    assert response.json()["phase"] == "COMPENSATED", response.text
    with app.state.incidents.store.transaction() as tx:
        for change in action["changes"]:
            assert (
                tx.cluster_value(
                    incident["incident_id"], change["target"], change["field"]
                )
                == change["before"]
            )
    assert (
        client.post(advance, json={**HUMAN, "stage": "compensate"}).status_code == 409
    )


def test_merged_github_change_prepares_a_separate_reviewed_inverse_without_silent_revert(
    tmp_path, monkeypatch
):
    from backend.adapters.git_remediation import GitPullRequestAdapter

    policy = yaml.safe_load(Path("config/agent.yaml").read_text())["gitops"]
    policy.update(mode="github", repository_path=str(tmp_path))
    adapter = GitPullRequestAdapter(policy, Path.cwd())
    monkeypatch.setattr(
        adapter, "command", lambda *args, **kwargs: '{"state":"MERGED"}'
    )
    created = []

    def prepare_inverse(saga):
        created.append(saga)
        return {
            "url": "https://example.invalid/reviewed-compensation",
            "commit": "new-reviewed-commit",
        }

    monkeypatch.setattr(adapter, "create", prepare_inverse)
    prepared = {
        "url": "https://example.invalid/original",
        "workspace": str(tmp_path),
        "commit": "original-commit",
        "target": "DestinationRule/renamed-target",
        "path": "destinationrules/renamed-target.yaml",
        "changes": [
            {
                "target": "DestinationRule/renamed-target",
                "field": "pool",
                "before": "20",
                "after": "200",
            }
        ],
    }
    proof = adapter.compensate(prepared)
    assert not proof["compensated"] and proof["compensating_pr"].endswith(
        "reviewed-compensation"
    )
    assert (
        created[0]["changes"][0]["before"] == "200"
        and created[0]["changes"][0]["after"] == "20"
    )
    adapter.compensate(prepared)
    assert len(created) == 1


def test_git_write_supports_dry_run_without_creating_saga_or_commit(tmp_path):
    app, client, repo, incident, action = configured(tmp_path)
    response = client.post(
        f"/gitops/incidents/{incident['incident_id']}/prepare",
        json={
            **HUMAN,
            "action_id": action["action_id"],
            "idempotency_key": "dry-git",
            "dry_run": True,
        },
    )
    assert response.json()["dry_run"] and not response.json()["effects"]
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT count(*) FROM git_sagas").fetchone()[0] == 0
        )


def test_uncertain_ci_can_be_reconciled_by_a_named_human_without_repeating_a_write(
    tmp_path, monkeypatch
):
    app, client, repo, incident, action = configured(tmp_path)
    saga = client.post(
        f"/gitops/incidents/{incident['incident_id']}/prepare",
        json={
            **HUMAN,
            "action_id": action["action_id"],
            "idempotency_key": "reconcile-ci",
        },
    ).json()
    advance = f"/gitops/sagas/{saga['saga_id']}/advance"
    client.post(advance, json={**HUMAN, "stage": "approve"})

    def unavailable(_):
        raise TimeoutError("uncertain check response")

    monkeypatch.setattr(app.state.git_sagas.adapter, "ci", unavailable)
    assert (
        client.post(advance, json={**HUMAN, "stage": "ci"}).json()["phase"]
        == "HUMAN_REVIEW"
    )
    monkeypatch.setattr(
        app.state.git_sagas.adapter,
        "ci",
        lambda _: {"passed": True, "source": "rechecked local CI"},
    )
    response = client.post(f"/gitops/sagas/{saga['saga_id']}/reconcile", json=HUMAN)
    assert response.json()["phase"] == "CI_PASSED" and not response.json().get(
        "operation"
    ), response.text
    with app.state.incidents.store.transaction() as tx:
        assert (
            tx.connection.execute("SELECT count(*) FROM executions").fetchone()[0] == 0
        )


def test_lost_prepare_ack_is_recovered_from_exact_local_git_artifact(
    tmp_path, monkeypatch
):
    app, client, repo, incident, action = configured(tmp_path)
    original = app.state.git_sagas.adapter.create

    def lost_ack(saga):
        original(saga)
        raise TimeoutError("commit persisted before acknowledgement")

    monkeypatch.setattr(app.state.git_sagas.adapter, "create", lost_ack)
    saga = client.post(
        f"/gitops/incidents/{incident['incident_id']}/prepare",
        json={
            **HUMAN,
            "action_id": action["action_id"],
            "idempotency_key": "lost-prepare",
        },
    ).json()
    assert saga["phase"] == "FAILED"
    response = client.post(f"/gitops/sagas/{saga['saga_id']}/reconcile", json=HUMAN)
    assert response.json()["phase"] == "PR_PREPARED", response.text
    assert response.json()["prepared"]["branch"] == "sentinal/" + saga["saga_id"]
