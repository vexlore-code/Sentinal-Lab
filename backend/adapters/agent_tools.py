"""Bounded A-H fixture read tools. Arguments cannot widen incident scope."""

from dataclasses import asdict

from backend.adapters.telemetry import tracer


class FixtureAgentTools:
    def __init__(self, repository, limit, advanced=None, points=6):
        self.repository, self.limit, self.advanced, self.points = (
            repository,
            limit,
            advanced,
            points,
        )

    def read(self, tool, scenario):
        with tracer.start_as_current_span("agent.tool." + tool):
            if scenario not in self.repository.list_scenarios() and self.advanced:
                return self.read_advanced(tool, scenario)
            data = self.repository.load(scenario)
            collections = {
                "query_metrics": [asdict(value) for value in data.metrics],
                "query_logs": list(data.log_lines),
                "get_trace": list(data.trace_spans),
                "list_changes": list(data.config_revisions),
            }
            values = collections[tool]
            return {
                "source": "fixture snapshot",
                "scenario": scenario,
                "records": values[: self.limit],
                "total": len(values),
                "truncated": len(values) > self.limit,
            }

    def read_advanced(self, tool, scenario):
        from backend.adapters.advanced_fixtures import FixtureTelemetry
        from backend.adapters.live_telemetry import LiveTelemetry, TelemetryUnavailable

        data = self.advanced.repository.load(scenario)
        policy, _ = self.advanced.policies()
        if tool == "list_changes" and policy["changes"]["adapter"] == "files":
            from backend.adapters.change_feed import LocalChangeFeed

            feed = LocalChangeFeed(self.advanced.root, policy["changes"], scenario)
            rows = feed.list_changes()
            return {
                "source": "live local JSONL feeds",
                "scenario": scenario,
                "records": rows[: self.limit],
                "total": len(rows),
                "truncated": len(rows) > self.limit,
                "degraded": bool(feed.gaps),
                "read_only": bool(feed.gaps),
                "change_source_gaps": feed.gaps,
                "query_calls": 0,
            }
        live = policy["telemetry"]["adapter"] == "live" and tool != "list_changes"
        adapter = LiveTelemetry(data, policy) if live else FixtureTelemetry(data)

        def fetch(provider):
            if tool == "query_metrics":
                return [
                    {
                        **item,
                        "values": item["values"][-self.points :],
                        "window_points": len(item["values"]),
                    }
                    for item in provider.query_metrics()
                ]
            if tool == "query_logs":
                return provider.query_logs(limit=self.limit)
            if tool == "list_changes":
                return provider.list_changes()
            if tool == "get_trace":
                ids = provider.search_traces(1)
                return provider.get_trace(ids[0]) if ids else []
            raise ValueError("Unknown scoped read tool")

        try:
            if live:
                adapter.collector_ready()
            rows = fetch(adapter)
            return {
                "source": "live queries" if live else "fixture snapshot",
                "scenario": scenario,
                "records": rows[: self.limit],
                "total": len(rows),
                "truncated": len(rows) > self.limit,
                "query_calls": adapter.calls,
            }
        except TelemetryUnavailable as error:
            rows = fetch(FixtureTelemetry(data))
            return {
                "source": "fixture fallback",
                "degraded": True,
                "read_only": True,
                "reason": str(error),
                "records": rows[: self.limit],
                "scenario": scenario,
            }
