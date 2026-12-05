#!/usr/bin/env python3
"""Seed demo SQLite DB and export real engine outputs for all 28 scenarios into web/src/data/demoSnapshot.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.container import AppContainer
from src.domain.slo import SLOEvaluator
from src.worker.runner import OutboxWorker


def _build_chart_data(s_ctx: AppContainer, sid: str, reading: str) -> dict:
    """Extract real downsampled time-series points from fixture observations/counters for UI SVG charts."""
    obs = s_ctx.fixture_metrics.get_request_observations(sid, reading)
    if obs:
        # 5-minute Part I fixture -> 10 buckets of 30s each
        buckets = [{"label": f"+{i*30}s", "total": 0, "errors": 0, "excluded": 0} for i in range(10)]
        from datetime import datetime
        w_start = datetime.fromisoformat(s_ctx.fixture_metrics.get_window(sid, reading)["start"])
        for o in obs:
            sec = int((datetime.fromisoformat(o.timestamp) - w_start).total_seconds())
            b = min(9, max(0, sec // 30))
            buckets[b]["total"] += 1
            is_ex = o.is_canary or o.mesh_rejected or o.attempt_number > 1
            if is_ex:
                buckets[b]["excluded"] += 1
            elif o.outcome == "error":
                buckets[b]["errors"] += 1
        return {"kind": "5m", "points": buckets}

    counters = s_ctx.fixture_metrics.get_counter_series(sid)
    if not counters:
        return {"kind": "none", "points": []}

    # Last 60 minutes at 2-minute resolution (30 points) showing latency queueing, 503 UO/UH/app5, and diurnal volume
    ok_cs = next((c for c in counters if c.name == "istio_requests_total" and c.labels.get("response_code") == "200" and "pod" not in c.labels and "route" not in c.labels), None)
    uo_cs = next((c for c in counters if c.name == "istio_requests_total" and c.labels.get("response_flags") == "UO" and c.labels.get("source_workload") == "payments-api"), None)
    uh_cs = next((c for c in counters if c.name == "istio_requests_total" and c.labels.get("response_flags") == "UH"), None)
    app_cs = next((c for c in counters if c.name == "istio_requests_total" and c.labels.get("reporter") == "destination" and c.labels.get("destination_service") == "ledger-service" and c.labels.get("response_code") == "503"), None)
    b300 = next((c for c in counters if c.name == "istio_request_duration_milliseconds_bucket" and c.labels.get("le") == "300"), None)
    binf = next((c for c in counters if c.name == "istio_request_duration_milliseconds_bucket" and c.labels.get("le") == "+Inf"), None)

    def delta_at(cs, idx):
        if not cs or idx <= 0 or idx >= len(cs.values):
            return 0.0
        a, b = cs.values[idx - 1], cs.values[idx]
        if a is None or b is None:
            return 0.0
        return max(0.0, float(b - a)) if b >= a else max(0.0, float(b))

    n = len(ok_cs.values) if ok_cs else 0
    pts = []
    for offset in range(60, 0, -2):
        idx = n - offset
        ok_v = delta_at(ok_cs, idx) + delta_at(ok_cs, idx + 1)
        err_v = (
            delta_at(uo_cs, idx) + delta_at(uo_cs, idx + 1)
            + delta_at(uh_cs, idx) + delta_at(uh_cs, idx + 1)
            + delta_at(app_cs, idx) + delta_at(app_cs, idx + 1)
        )
        fast = delta_at(b300, idx) + delta_at(b300, idx + 1)
        tot_l = delta_at(binf, idx) + delta_at(binf, idx + 1)
        slow_pct = round(max(0.0, (1.0 - fast / tot_l) * 100.0), 1) if tot_l > 0 else 0.0
        err_pct = round((err_v / (ok_v + err_v)) * 100.0, 2) if (ok_v + err_v) > 0 else 0.0
        pts.append({
            "label": f"-{offset}m",
            "rpm": int(round((ok_v + err_v) / 2.0)),
            "err_pct": err_pct,
            "slow_pct": slow_pct,
        })
    return {"kind": "60m_tail", "points": pts}


def main() -> None:
    db_path = ROOT / "data" / "cha_bagan_ops.db"
    if db_path.exists():
        db_path.unlink()

    ctx = AppContainer(db_path=db_path, use_fixed_clock=True)
    scenarios_meta = ctx.fixture_repo.list_scenarios()
    all_runs: dict[str, dict] = {}

    for meta in scenarios_meta:
        sid = meta["id"]
        # Use fresh isolated temp container per scenario for clean independent snapshot
        tmp_db = ROOT / "data" / f"_snap_{sid}.db"
        if tmp_db.exists():
            tmp_db.unlink()
        s_ctx = AppContainer(db_path=tmp_db, use_fixed_clock=True)
        # For gitops-sync-window and gitops-flux-slow, demonstrate simulated out-of-band evaluation too
        if sid in ("gitops-sync-window", "gitops-flux-slow"):
            s_ctx.swap_adapter("remediation", "simulated")
        inc = s_ctx.service.run_scenario(
            sid,
            reading="corrected" if meta.get("supports_corrected") else "corrected",
            force_reasoning_adapter="fault" if sid == "R" else None,
        )
        inc_dict = inc.to_dict()
        # Keep UI bundle lean by omitting verbose full raw span copies, while preserving clean normalized logs!
        clean_logs = []
        if inc_dict.get("correlation"):
            for nl in (inc_dict["correlation"].get("normalized_logs") or [])[:25]:
                clean_logs.append({
                    "id": nl["id"],
                    "timestamp": nl["timestamp"],
                    "service": nl["service"],
                    "level": nl["level"],
                    "trace_id": nl.get("trace_id"),
                    "request_id": nl.get("request_id"),
                    "reporter": nl.get("reporter"),
                    "response_flags": nl.get("response_flags"),
                    "label_mismatch_normalized": nl.get("label_mismatch_normalized", False),
                    "parsed": nl.get("parsed"),
                    "raw_message": nl.get("raw_message", "")[:320],
                })
            inc_dict["correlation"] = {
                k: v for k, v in inc_dict["correlation"].items()
                if k not in ("normalized_spans", "normalized_logs")
            }
            inc_dict["correlation"]["logs_view"] = clean_logs
        run_data = {
            "meta": meta,
            "incident": inc_dict,
            "trajectory": [s.to_dict() for s in s_ctx.audit_store.get_trajectory(inc.id)],
            "history": [h.to_dict() for h in s_ctx.audit_store.list_events(inc.id)],
            "pir": s_ctx.service.generate_pir(inc.id),
            "chart": _build_chart_data(s_ctx, sid, "corrected"),
        }
        # Also include Part I reading comparison for A-H!
        if meta.get("supports_corrected"):
            inc_p1 = s_ctx.service.run_scenario(sid, reading="part1")
            run_data["part1_indicator"] = inc_p1.indicator.to_dict() if inc_p1.indicator else None
        all_runs[sid] = run_data
        tmp_db.unlink(missing_ok=True)
        for ext in ("-wal", "-shm"):
            Path(str(tmp_db) + ext).unlink(missing_ok=True)

    # Seed main persistent DB with key showcase scenarios (A, B, F, G, I, M, Q, R)
    for sid in ("A", "B", "F", "G", "I", "M", "Q", "R"):
        ctx.service.run_scenario(sid, reading="corrected", force_reasoning_adapter="fault" if sid == "R" else None)

    worker = OutboxWorker(ctx.audit_store, worker_id="worker-1")
    worker.run_once()

    meta_tel = ctx.meta.summary(
        ctx.audit_store.list_incidents(),
        ctx.audit_store.outbox_stats(),
        ctx.audit_store.get_worker_heartbeats(),
    )
    meta_tel["otel_pipeline"] = ctx.otel_inspector.full_diagnostics()

    ev = SLOEvaluator(ctx.slo_config)
    snapshot = {
        "generated_by": "CHA-BAGAN OPS AI Python Hexagonal Engine",
        "services": [s.to_dict() for s in ctx.slo_config.services.values()],
        "slo_config": ctx.slo_config.to_dict(),
        "agent_config": ctx.agent_config.to_dict(),
        "openslo_yaml": ev.export_openslo("payments-api"),
        "prometheus_rules_yaml": ev.export_prometheus_rules("payments-api"),
        "scenarios": scenarios_meta,
        "runs": all_runs,
        "calibration": ctx.service.get_calibration_report(),
        "meta_telemetry": meta_tel,
        "gitops_prs": {
            "repo_path": str(ctx.git_pr_remediation.repo_dir),
            "pull_requests": ctx.git_pr_remediation.pull_requests,
            "git_log": ctx.git_pr_remediation.git_log_summary(limit=10),
        },
    }

    out_path = ROOT / "web" / "src" / "data" / "demoSnapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, separators=(",", ":")), encoding="utf-8")
    print(f"Seeded {db_path} and wrote {out_path} ({len(all_runs)} scenarios, {out_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
