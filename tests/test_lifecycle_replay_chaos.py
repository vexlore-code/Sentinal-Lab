"""API Lifecycle, Section 12 Validation Order, Event Sourcing Replay, and Chaos/HA Tests (R5, R6, R17)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.container import AppContainer
from src.worker.runner import OutboxWorker


def test_full_end_to_end_lifecycle_and_section12_errors(tmp_path):
    ctx = AppContainer(db_path=tmp_path / "api.db", use_fixed_clock=True)
    client = TestClient(create_app(ctx))

    # Unknown incident -> 404 (never substitute)
    r404 = client.get("/incidents/INC-999")
    assert r404.status_code == 404
    assert r404.json()["error"] == "NOT_FOUND"

    # Run Scenario F (recent human emergency change)
    r_run = client.post("/scenarios/F/run", json={"reading": "corrected"})
    assert r_run.status_code == 200
    inc_id = r_run.json()["incident"]["id"]
    act_id = r_run.json()["incident"]["plan"]["actions"][0]["id"]

    # Unpermitted role -> 403
    r403 = client.post(
        f"/incidents/{inc_id}/actions",
        json={"action_id": act_id, "idempotency_key": "k-unauth"},
        headers={"x-role": "viewer"},
    )
    assert r403.status_code == 403 and r403.json()["error"] == "FORBIDDEN"

    # Unapproved auto-agent execution on recent human change -> 409 RECENT_HUMAN_CHANGE (distinct 409!)
    r_human = client.post(
        f"/incidents/{inc_id}/actions",
        json={"action_id": act_id, "actor": "auto-agent", "idempotency_key": "k-f1"},
    )
    assert r_human.status_code == 409
    assert r_human.json()["error"] == "RECENT_HUMAN_CHANGE"

    # Closure without verification -> 409 VERIFICATION_REQUIRED (distinct 409!)
    r_nover = client.post(f"/incidents/{inc_id}/closure", json={"recovery_summary": "trying early close"})
    assert r_nover.status_code == 409
    assert r_nover.json()["error"] == "VERIFICATION_REQUIRED"

    # Human approves -> executes -> replays idempotently -> verifies -> closes -> replays AGAIN after RESOLVED!
    r_app = client.post(f"/incidents/{inc_id}/approvals", json={"decision": "approve", "rationale": "Owner confirmed safe"})
    assert r_app.status_code == 200

    r_exec = client.post(f"/incidents/{inc_id}/actions", json={"action_id": act_id, "idempotency_key": "idem-f-001"})
    assert r_exec.status_code == 200
    assert r_exec.json()["replayed"] is False
    assert r_exec.json()["status"] == "VERIFYING"

    # Verify recovery
    r_ver = client.post(f"/incidents/{inc_id}/verification", json={"cause_removed": True, "post_action_error_rate": 0.0004})
    assert r_ver.status_code == 200

    # Close incident
    r_close = client.post(f"/incidents/{inc_id}/closure", json={"recovery_summary": "Recovered to 0.04% after revert"})
    assert r_close.status_code == 200
    assert r_close.json()["incident"]["status"] == "RESOLVED"

    # CRITICAL Section 12 check: Replay idempotent action AFTER incident is RESOLVED -> still returns 200 (NOT 409)!
    r_replay = client.post(f"/incidents/{inc_id}/actions", json={"action_id": act_id, "idempotency_key": "idem-f-001"})
    assert r_replay.status_code == 200
    assert r_replay.json()["replayed"] is True

    # Reopen preserves original closure history
    r_reopen = client.patch(f"/incidents/{inc_id}", json={"status": "ATTRIBUTING", "reason": "Spikes returned"})
    assert r_reopen.status_code == 200
    assert r_reopen.json()["incident"]["status"] == "ATTRIBUTING"
    assert r_reopen.json()["incident"]["reopen_count"] == 1
    assert len(r_reopen.json()["incident"]["closure"]["reopened_history"]) == 1

    # Event Sourcing Replay matches live state!
    r_ev_replay = client.get(f"/incidents/{inc_id}/replay")
    assert r_ev_replay.status_code == 200
    rep = r_ev_replay.json()
    assert rep["actions_executed"] == 1
    assert rep["actions_replayed"] == 1
    assert rep["verified"] is True
    assert rep["closed"] is True
    assert rep["status"] == "ATTRIBUTING"


def test_chaos_worker_stop_collector_outage_llm_outage_and_dual_instance_ha(tmp_path):
    """Section 19 & R17 Chaos Test:
    1. Two independent API instances share SQLite WAL; action submitted to API-1 and replayed on API-2 applies ONCE.
    2. Worker stopped mid-incident -> API stays up -> worker restarts and drains outbox without loss/duplication.
    3. LLM adapter outage -> Circuit Breaker opens -> preserves observations & falls back to manual review.
    4. Primary live telemetry outage -> automatic failover to backup adapter in labelled degraded mode.
    """
    shared_db = tmp_path / "shared_ha.db"
    ctx1 = AppContainer(db_path=shared_db, instance_id="api-1", use_fixed_clock=True)
    ctx2 = AppContainer(db_path=shared_db, instance_id="api-2", use_fixed_clock=True)
    c1 = TestClient(create_app(ctx1))
    c2 = TestClient(create_app(ctx2))

    # 1. Create & approve on API-1, execute on API-1, replay on API-2 (simulating API-1 killed mid-incident!)
    r_run = c1.post("/scenarios/A/run", json={"reading": "corrected"})
    inc_id = r_run.json()["incident"]["id"]
    act_id = r_run.json()["incident"]["plan"]["actions"][0]["id"]
    c1.post(f"/incidents/{inc_id}/approvals", json={"decision": "approve"})
    r_ex1 = c1.post(f"/incidents/{inc_id}/actions", json={"action_id": act_id, "idempotency_key": "ha-key-99"})
    assert r_ex1.status_code == 200 and r_ex1.json()["replayed"] is False

    # Instance 2 sees the incident, history, and suppresses duplicate replay!
    r_get2 = c2.get(f"/incidents/{inc_id}")
    assert r_get2.status_code == 200 and r_get2.headers["X-Instance-Id"] == "api-2"
    r_ex2 = c2.post(f"/incidents/{inc_id}/actions", json={"action_id": act_id, "idempotency_key": "ha-key-99"})
    assert r_ex2.status_code == 200 and r_ex2.json()["replayed"] is True

    # 2. Worker was stopped during execution -> outbox still holds 1 pending item -> worker starts & drains it once!
    assert ctx1.audit_store.outbox_stats()["pending"] == 1
    worker = OutboxWorker(ctx2.audit_store, worker_id="worker-chaos")
    processed = worker.run_once()
    assert len(processed) == 1 and processed[0]["status"] == "DONE"
    assert ctx2.audit_store.outbox_stats()["pending"] == 0
    assert worker.run_once() == []  # No duplicate dispatch!

    # 3. LLM adapter outage -> Circuit Breaker opens, observations preserved, routed to manual review!
    ctx1.swap_adapter("reasoning", "llm")
    ctx1.llm_reasoning.set_simulate_outage(True)
    r_llm_fail = c1.post("/scenarios/A/run", json={"reading": "corrected"})
    assert r_llm_fail.status_code == 200
    inc_llm = r_llm_fail.json()["incident"]
    assert inc_llm["degraded_mode"] is True
    assert inc_llm["status"] == "NEEDS_REVIEW"
    assert inc_llm["processing_state"] == "MANUAL_REVIEW"
    assert inc_llm["indicator"]["user_visible_errors"] == 4260  # Original observations preserved!

    # 4. Primary live telemetry outage -> automatic failover to backup path in labelled degraded mode!
    ctx2.swap_adapter("telemetry", "live")  # Live Prometheus not running -> triggers failover!
    r_tel_fail = c2.post("/scenarios/A/run", json={"reading": "corrected"})
    assert r_tel_fail.status_code == 200
    inc_tel = r_tel_fail.json()["incident"]
    assert inc_tel["degraded_mode"] is True
    assert "failed over to backup adapter" in (inc_tel["degraded_reason"] or "")
    assert inc_tel["indicator"]["user_visible_errors"] == 4260
