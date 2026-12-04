"""CHA-BAGAN OPS AI FastAPI Application (Section 11, 12, R1-R17)."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("cha_bagan_ops.api")
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)

from fastapi import FastAPI, Header, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from src.container import AppContainer
from src.domain.lifecycle import LifecycleError
from src.domain.pipeline import DomainValidationError
from src.domain.slo import SLOEvaluator


def create_app(container: Optional[AppContainer] = None) -> FastAPI:
    ctx = container or AppContainer()
    app = FastAPI(
        title="CHA-BAGAN OPS AI — Agentic AI Incident Commander",
        version="2.0.0",
        description="Hexagonal Service-Mesh Incident Commander implementing R1-R17 & Scenarios A-R.",
    )
    app.state.container = ctx

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def meta_observability_middleware(request: Request, call_next):
        start = time.monotonic()
        response = await call_next(request)
        elapsed_ms = (time.monotonic() - start) * 1000.0
        ctx.meta.record_http_request(response.status_code, elapsed_ms)
        response.headers["X-Instance-Id"] = ctx.instance_id
        logger.info(
            json.dumps({
                "instance_id": ctx.instance_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "latency_ms": round(elapsed_ms, 2),
            })
        )
        return response

    @app.exception_handler(DomainValidationError)
    async def handle_domain_error(_request: Request, exc: DomainValidationError):
        return JSONResponse(
            status_code=exc.http_status,
            content={"error": exc.code, "message": exc.message, "detail": exc.detail},
        )

    @app.exception_handler(LifecycleError)
    async def handle_lifecycle_error(_request: Request, exc: LifecycleError):
        return JSONResponse(
            status_code=exc.http_status,
            content={"error": exc.code, "message": exc.message, "detail": exc.detail},
        )

    # ------------------------------------------------------------------ #
    # Health, Readiness & Prometheus Metrics (R13, R17)
    # ------------------------------------------------------------------ #
    @app.get("/healthz")
    def healthz():
        return {"status": "ok", "instance_id": ctx.instance_id}

    @app.get("/readyz")
    def readyz():
        db_ok = ctx.audit_store.is_healthy()
        fx_ok = ctx.fixture_metrics.is_healthy()
        status_code = 200 if (db_ok and fx_ok) else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "ready": db_ok and fx_ok,
                "instance_id": ctx.instance_id,
                "dependencies": {
                    "audit_store": "healthy" if db_ok else "unhealthy",
                    "telemetry_primary": ctx.service.metrics_port.adapter_name,
                    "telemetry_fallback": "healthy" if fx_ok else "unhealthy",
                    "reasoning_adapter": ctx.service.reasoning_port.adapter_name,
                    "remediation_adapter": ctx.service.remediation_port.adapter_name,
                    "llm_circuit_breaker": ctx.service.llm_breaker.status().state,
                },
            },
        )

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus_metrics():
        inc_count = len(ctx.audit_store.list_incidents())
        ob = ctx.audit_store.outbox_stats()
        lines = [
            "# HELP cha_bagan_api_requests_total Total API requests handled by this instance",
            "# TYPE cha_bagan_api_requests_total counter",
            f'cha_bagan_api_requests_total{{instance="{ctx.instance_id}"}} {ctx.meta.api_requests_total}',
            "# HELP cha_bagan_api_errors_total Total 5xx API errors",
            "# TYPE cha_bagan_api_errors_total counter",
            f'cha_bagan_api_errors_total{{instance="{ctx.instance_id}"}} {ctx.meta.api_errors_total}',
            "# HELP cha_bagan_incidents_total Total persisted incidents",
            "# TYPE cha_bagan_incidents_total gauge",
            f'cha_bagan_incidents_total {inc_count}',
            "# HELP cha_bagan_outbox_pending Pending outbox tasks",
            "# TYPE cha_bagan_outbox_pending gauge",
            f'cha_bagan_outbox_pending {ob["pending"]}',
        ]
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------------ #
    # Section 11 Core Endpoints
    # ------------------------------------------------------------------ #
    @app.get("/services")
    def list_services():
        return {
            "services": [s.to_dict() for s in ctx.slo_config.services.values()],
            "edge_path": ["gateway-edge", "payments-api", ["ledger-service", "kyc-service", "fx-rates-service"]],
        }

    @app.get("/slo")
    def get_slo():
        budgets = {sid: ctx.audit_store.get_budget_state(sid) for sid in ctx.slo_config.services}
        return {"config": ctx.slo_config.to_dict(), "budgets": budgets}

    @app.patch("/slo")
    def patch_slo(
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
    ):
        return ctx.service.update_slo_config_and_recompute(payload, actor=x_actor)

    @app.get("/slo/export/{service}")
    def export_slo(service: str, fmt: str = Query(default="openslo")):
        if service not in ctx.slo_config.services:
            raise DomainValidationError("NOT_FOUND", f"Service '{service}' not found.", "Verify service ID via GET /services.", 404)
        ev = SLOEvaluator(ctx.slo_config)
        if fmt == "prometheus":
            return {"service": service, "format": "prometheus_rules", "yaml": ev.export_prometheus_rules(service)}
        return {"service": service, "format": "openslo", "yaml": ev.export_openslo(service)}

    @app.get("/observations")
    def get_observations(
        scenario: str = Query(default="A"),
        reading: Optional[str] = Query(default=None),
        limit: int = Query(default=50, le=500),
    ):
        rmode = reading or ctx.slo_config.reading_mode
        try:
            obs = ctx.fixture_metrics.get_request_observations(scenario, rmode)
            mets = ctx.fixture_metrics.get_metric_series(scenario, rmode)
            cnts = ctx.fixture_metrics.get_counter_series(scenario)
            logs = ctx.fixture_logs.get_logs(scenario, rmode)
            spans = ctx.fixture_traces.get_traces(scenario, rmode)
        except FileNotFoundError:
            raise DomainValidationError("NOT_FOUND", f"Unknown scenario '{scenario}'.", "Check GET /scenarios.", 404)
        return {
            "scenario": scenario,
            "reading": rmode,
            "request_observations_count": len(obs),
            "request_observations_sample": [o.__dict__ for o in obs[:limit]],
            "metric_series": [m.to_dict() for m in mets],
            "counter_series_summary": [
                {"id": c.id, "name": c.name, "labels": c.labels, "type": c.series_type, "points": len(c.values), "tail_10": c.values[-10:]}
                for c in cnts
            ],
            "log_lines": [lg.to_dict() for lg in logs[:limit]],
            "trace_spans": [sp.to_dict() for sp in spans[:limit]],
        }

    @app.get("/revisions")
    def list_revisions(
        scenario: str = Query(default="A"),
        reading: Optional[str] = Query(default=None),
        source: Optional[str] = Query(default=None),
    ):
        rmode = reading or ctx.slo_config.reading_mode
        try:
            changes = ctx.fixture_changes.list_changes(scenario, rmode, source=source)
        except FileNotFoundError:
            raise DomainValidationError("NOT_FOUND", f"Unknown scenario '{scenario}'.", "Check GET /scenarios.", 404)
        return {
            "scenario": scenario,
            "sources_available": ctx.fixture_changes.sources_available(),
            "revisions": [c.to_dict() for c in changes],
        }

    @app.get("/scenarios")
    def list_scenarios():
        return {"scenarios": ctx.fixture_repo.list_scenarios()}

    @app.post("/scenarios/{scenario_id}/run")
    def run_scenario(
        scenario_id: str,
        payload: Optional[dict[str, Any]] = None,
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        body = payload or {}
        try:
            inc = ctx.service.run_scenario(
                scenario_id=scenario_id,
                reading=body.get("reading"),
                actor=body.get("actor") or x_actor,
                role=body.get("role") or x_role,
                custom_fault_description=body.get("fault_description"),
                force_reasoning_adapter="fault" if scenario_id == "R" else body.get("reasoning_adapter"),
            )
        except FileNotFoundError:
            raise DomainValidationError("NOT_FOUND", f"Scenario '{scenario_id}' not found.", "Check GET /scenarios.", 404)
        return {
            "incident": inc.to_dict(),
            "trajectory": [s.to_dict() for s in ctx.audit_store.get_trajectory(inc.id)],
            "history": [h.to_dict() for h in ctx.audit_store.list_events(inc.id)],
        }

    @app.get("/incidents")
    def list_incidents(
        severity: Optional[str] = None,
        status: Optional[str] = None,
        service: Optional[str] = None,
    ):
        incs = ctx.audit_store.list_incidents(severity=severity, status=status, service=service)
        return {"count": len(incs), "incidents": [i.to_dict() for i in incs]}

    @app.get("/incidents/{incident_id}")
    def get_incident(incident_id: str):
        inc = ctx.audit_store.get_incident(incident_id)
        if not inc:
            raise DomainValidationError("NOT_FOUND", f"Incident '{incident_id}' not found.", "Verify via GET /incidents.", 404)
        return {
            "incident": inc.to_dict(),
            "trajectory": [s.to_dict() for s in ctx.audit_store.get_trajectory(incident_id)],
            "history": [h.to_dict() for h in ctx.audit_store.list_events(incident_id)],
        }

    @app.post("/incidents/{incident_id}/attribution")
    def post_attribution(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        inc = ctx.service.confirm_or_decline_attribution(
            incident_id,
            payload,
            actor=payload.get("actor") or x_actor,
            role=payload.get("role") or x_role,
        )
        return {"incident": inc.to_dict()}

    @app.patch("/incidents/{incident_id}")
    def patch_incident(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        inc = ctx.service.patch_incident(
            incident_id,
            payload,
            actor=payload.get("actor") or x_actor,
            role=payload.get("role") or x_role,
        )
        return {"incident": inc.to_dict()}

    @app.post("/incidents/{incident_id}/plans")
    def post_plan(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="platform-engineer"),
    ):
        inc = ctx.service.create_or_edit_plan(
            incident_id,
            payload,
            actor=payload.get("actor") or x_actor,
            role=payload.get("role") or x_role,
        )
        return {"incident": inc.to_dict()}

    @app.post("/incidents/{incident_id}/approvals")
    def post_approval(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="platform-lead"),
        x_role: str = Header(default="platform-engineer"),
    ):
        inc = ctx.service.handle_approval(
            incident_id,
            payload,
            actor=payload.get("actor") or x_actor,
            role=payload.get("role") or x_role,
        )
        return {"incident": inc.to_dict()}

    @app.post("/incidents/{incident_id}/actions")
    def post_action(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        actor = payload.get("actor") or x_actor
        role = "auto-agent" if actor == "auto-agent" else (payload.get("role") or x_role)
        return ctx.service.execute_action(incident_id, payload, actor=actor, role=role)

    @app.post("/incidents/{incident_id}/verification")
    def post_verification(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        inc = ctx.service.record_verification(
            incident_id,
            payload,
            actor=payload.get("actor") or x_actor,
            role=payload.get("role") or x_role,
        )
        return {"incident": inc.to_dict()}

    @app.post("/incidents/{incident_id}/closure")
    def post_closure(
        incident_id: str,
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        inc = ctx.service.close_incident(
            incident_id,
            payload,
            actor=payload.get("actor") or x_actor,
            role=payload.get("role") or x_role,
        )
        return {"incident": inc.to_dict()}

    @app.get("/history/{entity_id}")
    def get_history(entity_id: str):
        events = ctx.audit_store.list_events(entity_id if entity_id != "ALL" else None)
        return {"entity_id": entity_id, "count": len(events), "events": [e.to_dict() for e in events]}

    @app.get("/incidents/{incident_id}/trajectory")
    def get_trajectory(incident_id: str):
        if not ctx.audit_store.get_incident(incident_id):
            raise DomainValidationError("NOT_FOUND", f"Incident '{incident_id}' not found.", "Verify via GET /incidents.", 404)
        steps = ctx.audit_store.get_trajectory(incident_id)
        return {"incident_id": incident_id, "steps": [s.to_dict() for s in steps]}

    @app.get("/incidents/{incident_id}/replay")
    def replay_incident(incident_id: str):
        if not ctx.audit_store.get_incident(incident_id):
            raise DomainValidationError("NOT_FOUND", f"Incident '{incident_id}' not found.", "Verify via GET /incidents.", 404)
        return ctx.audit_store.replay_incident_from_events(incident_id)

    @app.get("/incidents/{incident_id}/pir")
    def get_pir(incident_id: str):
        md = ctx.service.generate_pir(incident_id)
        return {"incident_id": incident_id, "markdown": md}

    # ------------------------------------------------------------------ #
    # Part II Agentic Controls, Calibration & Meta-Observability
    # ------------------------------------------------------------------ #
    @app.get("/agent/config")
    def get_agent_config():
        return ctx.agent_config.to_dict()

    @app.post("/agent/kill-switch")
    def toggle_kill_switch(
        payload: dict[str, Any],
        x_actor: str = Header(default="sre-demo"),
        x_role: str = Header(default="sre-on-call"),
    ):
        return ctx.service.set_kill_switch(bool(payload.get("enabled", True)), actor=payload.get("actor") or x_actor, role=payload.get("role") or x_role)

    @app.post("/agent/autonomy")
    def set_autonomy(
        payload: dict[str, Any],
        x_actor: str = Header(default="platform-lead"),
        x_role: str = Header(default="platform-engineer"),
    ):
        level = payload.get("level")
        if not level:
            raise DomainValidationError("VALIDATION_ERROR", "Missing 'level'.", "Provide L0, L1, L2, or L3.", 422)
        return ctx.service.set_autonomy_level(level, action_name=payload.get("action"), actor=payload.get("actor") or x_actor, role=payload.get("role") or x_role)

    @app.post("/agent/adapter")
    def swap_adapter(payload: dict[str, Any]):
        try:
            return ctx.swap_adapter(str(payload.get("port", "")), str(payload.get("adapter", "")))
        except ValueError as exc:
            raise DomainValidationError("VALIDATION_ERROR", str(exc), "Check port and adapter values.", 422)

    @app.get("/calibration")
    def get_calibration():
        return ctx.service.get_calibration_report()

    @app.get("/corrections")
    def list_corrections():
        return {"corrections": [c.to_dict() for c in ctx.audit_store.list_corrections()]}

    @app.get("/meta/telemetry")
    def get_meta_telemetry():
        data = ctx.meta.summary(
            incidents=ctx.audit_store.list_incidents(),
            outbox_stats=ctx.audit_store.outbox_stats(),
            worker_heartbeats=ctx.audit_store.get_worker_heartbeats(),
        )
        data["otel_pipeline"] = ctx.otel_inspector.full_diagnostics()
        return data

    @app.get("/telemetry/pipeline/diagnostics")
    def get_pipeline_diagnostics():
        """R7: Validates stack/otel-collector.yaml and probes OTel Collector, Prometheus, Loki, Tempo & 3 faults."""
        return ctx.otel_inspector.full_diagnostics()

    @app.get("/gitops/prs")
    def get_gitops_prs():
        """R11: Returns real GitOps repository PR history and recent git commits."""
        return {
            "repo_path": str(ctx.git_pr_remediation.repo_dir),
            "pull_requests": ctx.git_pr_remediation.pull_requests,
            "git_log": ctx.git_pr_remediation.git_log_summary(limit=15),
        }

    # ------------------------------------------------------------------ #
    # Serve Built Static Frontend (app/dist/) when present
    # ------------------------------------------------------------------ #
    dist_dir = ctx.root / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/")
        def serve_index():
            return FileResponse(str(dist_dir / "index.html"))

        @app.get("/favicon.ico")
        def serve_favicon():
            fav = dist_dir / "favicon.ico"
            if fav.exists():
                return FileResponse(str(fav))
            return JSONResponse(status_code=404, content={"error": "NOT_FOUND", "message": "favicon missing", "detail": ""})

    return app


app = create_app()

if __name__ == "__main__":
    import os
    import uvicorn

    uvicorn.run(
        "src.api.app:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8001")),
    )
