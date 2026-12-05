"""Explicit source-labelled telemetry queries and replay controls."""

from urllib.request import urlopen
from fastapi import APIRouter, HTTPException, Query, Request
from backend.adapters.advanced_fixtures import FixtureTelemetry
from backend.adapters.live_telemetry import LiveTelemetry, TelemetryUnavailable
from backend.adapters.otlp_replay import CollectorReplay
from typing import Literal
from backend.api.agents import Decision

router = APIRouter(prefix="/telemetry", tags=["Collector and live queries"])


class AdapterSelection(Decision):
    adapter: Literal["configured", "fixture", "live"]


@router.post("/adapter")
def select_adapter(body: AdapterSelection, request: Request):
    service = request.app.state.incidents
    service._human(body.actor, body.role)
    with service.store.transaction() as tx:
        tx.set_setting(
            "telemetry-adapter",
            {
                "adapter": body.adapter,
                "actor": body.actor,
                "role": body.role,
                "note": body.note,
                "at": service.clock.now(),
            },
        )
    return {
        "adapter": request.app.state.advanced.policies()[0]["telemetry"]["adapter"],
        "requested": body.adapter,
    }


@router.get("/status")
def status(request: Request):
    policy, _ = request.app.state.advanced.policies()
    cfg = policy["live"]
    probes = {
        "collector": cfg["collector_health_url"],
        "prometheus": cfg["prometheus_url"] + "/-/ready",
        "loki": cfg["loki_url"] + "/ready",
        "tempo": cfg["tempo_url"] + "/ready",
    }
    results = {}
    for name, url in probes.items():
        try:
            with urlopen(url, timeout=cfg["timeout_seconds"]) as response:
                results[name] = response.status == 200
        except OSError:
            results[name] = False
    return {
        "adapter": policy["telemetry"]["adapter"],
        "dependencies": results,
        "degraded": not all(results.values()),
        "query_calls": len(probes),
    }


@router.post("/replay/{scenario_id}")
def replay(scenario_id: str, request: Request):
    try:
        data = request.app.state.advanced.repository.load(scenario_id)
    except KeyError:
        raise HTTPException(404, "Unknown advanced scenario")
    policy, _ = request.app.state.advanced.policies()
    return CollectorReplay(request.app.state.incidents.store, policy["live"]).replay(
        data
    )


@router.get("/query/{scenario_id}/{signal}")
def query(
    scenario_id: str,
    signal: str,
    request: Request,
    name: str | None = None,
    service: str | None = None,
    trace_id: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
):
    try:
        data = request.app.state.advanced.repository.load(scenario_id)
    except KeyError:
        raise HTTPException(404, "Unknown advanced scenario")
    if signal not in ("metrics", "logs", "traces", "changes"):
        raise HTTPException(404, "Unknown signal")
    policy, _ = request.app.state.advanced.policies()
    fixture = FixtureTelemetry(data)
    live = policy["telemetry"]["adapter"] == "live" and signal != "changes"
    adapter = LiveTelemetry(data, policy) if live else fixture

    def fetch(provider):
        if signal == "metrics":
            return provider.query_metrics(name)
        if signal == "logs":
            return provider.query_logs(service, trace_id, limit)
        if signal == "traces":
            if not trace_id:
                raise ValueError("trace_id is required")
            return provider.get_trace(trace_id)
        return provider.list_changes()

    try:
        if live:
            adapter.collector_ready()
        result = fetch(adapter)
        return {
            "source": "live" if live else "fixture",
            "degraded": False,
            signal: result,
            "query_calls": adapter.calls,
            "query_links": getattr(adapter, "links", []),
        }
    except TelemetryUnavailable as error:
        return {
            "source": "fixture fallback",
            "degraded": True,
            "read_only": True,
            "degraded_reason": str(error),
            signal: fetch(fixture),
            "query_calls": adapter.calls,
            "query_links": adapter.links,
        }
    except ValueError as error:
        raise HTTPException(422, str(error))
