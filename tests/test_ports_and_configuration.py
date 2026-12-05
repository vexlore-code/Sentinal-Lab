import io, json
from pathlib import Path
from urllib.parse import urlparse
import pytest, yaml
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.adapters.advanced_fixtures import FixtureTelemetry
from backend.adapters.live_telemetry import LiveTelemetry
from backend.adapters.change_feed import LocalChangeFeed
from backend.demo_setup import setup

HUMAN = {
    "actor": "configuration-reviewer",
    "role": "operator",
    "note": "Switch the configured adapter without changing source",
}


@pytest.mark.parametrize("mode", ["fixture", "live"])
def test_telemetry_ports_have_equivalent_scoped_query_contracts(mode):
    data = {
        "scenario": "renamed-scope",
        "window": {
            "start": "2026-01-01T00:00:00+00:00",
            "end": "2026-01-01T00:02:00+00:00",
            "step_seconds": 60,
            "points": 2,
        },
        "counters": [
            {
                "id": "metric",
                "name": "requests_total",
                "labels": {"service": "edge"},
                "values": [10, 12],
            }
        ],
        "logs": [
            {
                "id": "log",
                "service": "edge",
                "trace_id": "a" * 32,
                "body": "observed error",
            }
        ],
        "spans": [{"id": "b" * 16, "spanId": "b" * 16, "trace_id": "a" * 32}],
        "changes": [{"id": "change", "source": "git"}],
    }
    cfg = yaml.safe_load(Path("config/advanced.yaml").read_text())

    def request(req, timeout):
        path = urlparse(req.full_url).path
        if path.endswith("query_range") and path.startswith("/api/v1/"):
            value = {
                "status": "success",
                "data": {
                    "result": [
                        {
                            "metric": {
                                "__name__": "requests_total",
                                "service": "edge",
                                "scenario_id": data["scenario"],
                            },
                            "values": [[1767225600, "10"], [1767225660, "12"]],
                        }
                    ]
                },
            }
        elif "/loki/" in path:
            value = {
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"service_name": "edge", "trace_id": "a" * 32},
                            "values": [["1", "observed error"]],
                        }
                    ]
                },
            }
        elif path == "/api/search":
            value = {"traces": [{"traceID": "a" * 32}]}
        elif "/api/traces/" in path:
            value = {
                "batches": [
                    {
                        "resource": {
                            "attributes": [
                                {
                                    "key": "service.name",
                                    "value": {"stringValue": "edge"},
                                }
                            ]
                        },
                        "scopeSpans": [
                            {
                                "spans": [
                                    {
                                        "traceId": "a" * 32,
                                        "spanId": "b" * 16,
                                        "kind": 3,
                                        "attributes": [],
                                    }
                                ]
                            }
                        ],
                    }
                ]
            }
        else:
            raise AssertionError(req.full_url)
        return io.BytesIO(json.dumps(value).encode())

    provider = (
        FixtureTelemetry(data)
        if mode == "fixture"
        else LiveTelemetry(data, cfg, opener=request)
    )
    metrics = provider.query_metrics("requests_total", {"service": "edge"})
    assert len(metrics) == 1 and metrics[0]["values"] == [10, 12]
    assert (
        provider.query_logs(service="edge", trace_id="a" * 32)[0]["body"]
        == "observed error"
    )
    assert provider.search_traces(1) == ["a" * 32]
    assert provider.get_trace("a" * 32)[0]["id"] == "b" * 16
    assert provider.calls == 4


def test_shared_runtime_adapter_selection_survives_api_restart(tmp_path):
    path = tmp_path / "shared.db"
    first = TestClient(create_app(database_path=path))
    response = first.post("/telemetry/adapter", json={**HUMAN, "adapter": "live"})
    assert response.status_code == 200 and response.json()["adapter"] == "live"
    second = create_app(database_path=path)
    assert second.state.advanced.policies()[0]["telemetry"]["adapter"] == "live"
    assert (
        first.post(
            "/telemetry/adapter", json={**HUMAN, "adapter": "configured"}
        ).json()["adapter"]
        == "fixture"
    )
    assert (
        first.post(
            "/telemetry/adapter", json={**HUMAN, "role": "agent", "adapter": "live"}
        ).status_code
        == 403
    )


def test_live_change_sources_update_independently_and_gaps_are_not_hidden(tmp_path):
    cfg = {
        "files": {
            source: source + ".jsonl"
            for source in ["git", "gitops", "k8s_audit", "feature_flag"]
        },
        "max_records_per_source": 10,
        "max_bytes_per_source": 4096,
    }
    for source, path in cfg["files"].items():
        (tmp_path / path).write_text(
            json.dumps(
                {
                    "source": source,
                    "scenario": "scope",
                    "at": "2026-01-01T00:00:00+00:00",
                    "field": "pool",
                    "current": "20",
                    "previous": "200",
                }
            )
            + "\n"
        )
    feed = LocalChangeFeed(tmp_path, cfg, "scope")
    assert len(feed.list_changes()) == 4 and not feed.gaps
    flag = tmp_path / cfg["files"]["feature_flag"]
    with flag.open("a") as f:
        f.write(
            json.dumps(
                {
                    "source": "feature_flag",
                    "scenario": "scope",
                    "at": "2026-01-01T00:01:00+00:00",
                    "field": "retry",
                    "current": "on",
                    "previous": "off",
                }
            )
            + "\n"
        )
    assert len(feed.list_changes()) == 5
    flag.unlink()
    assert len(feed.list_changes()) == 3 and feed.gaps[0]["source"] == "feature_flag"


def test_demo_setup_uses_isolated_generated_repository_and_reuses_it(tmp_path):
    # Link read-only inputs; generated resources stay entirely inside this temporary root.
    (tmp_path / "config").symlink_to(Path("config").resolve(), target_is_directory=True)
    (tmp_path / "problem").symlink_to(
        Path("problem").resolve(), target_is_directory=True
    )
    path = setup(tmp_path, "G")
    cfg = yaml.safe_load(path.read_text())
    source = Path(cfg["gitops"]["repository_path"])
    assert (source / ".git").exists() and cfg["gitops"]["mode"] == "local"
    before = (source / "destinationrules/ledger-service.yaml").read_text()
    assert setup(tmp_path, "G", model="installed-test-model") == path
    assert (source / "destinationrules/ledger-service.yaml").read_text() == before
    selected = yaml.safe_load(path.read_text())["reasoning"]
    assert selected["ollama_model"] == "installed-test-model"
    assert selected["timeout_seconds"] == selected["local_profile"]["timeout_seconds"]


def test_agent_change_tool_uses_selected_feeds_and_holds_on_missing_source(tmp_path):
    from types import SimpleNamespace
    from backend.adapters.agent_tools import FixtureAgentTools

    cfg = {
        "changes": {
            "adapter": "files",
            "files": {"git": "git.jsonl", "feature_flag": "flags.jsonl"},
            "max_records_per_source": 10,
            "max_bytes_per_source": 4096,
        }
    }
    event = {"scenario": "scope", "at": "2026-01-01T00:00:00+00:00", "field": "pool"}
    (tmp_path / "git.jsonl").write_text(json.dumps(event) + "\n")
    (tmp_path / "flags.jsonl").write_text("")
    advanced = SimpleNamespace(
        root=tmp_path,
        repository=SimpleNamespace(
            load=lambda scenario: {"changes": [{"id": "stale"}]}
        ),
        policies=lambda: (cfg, None),
    )
    tool = FixtureAgentTools(None, 10, advanced)
    result = tool.read_advanced("list_changes", "scope")
    assert result["source"] == "live local JSONL feeds" and not result["degraded"]
    assert len(result["records"]) == 1 and result["records"][0]["field"] == "pool"
    (tmp_path / "flags.jsonl").unlink()
    result = tool.read_advanced("list_changes", "scope")
    assert result["degraded"] and result["read_only"]
    assert result["change_source_gaps"][0]["source"] == "feature_flag"
