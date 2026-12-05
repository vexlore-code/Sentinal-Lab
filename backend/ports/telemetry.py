"""Telemetry and change boundaries shared by fixture and live adapters."""

from typing import Mapping, Protocol


class MetricsQuery(Protocol):
    def query_metrics(
        self, name: str | None = None, labels: Mapping | None = None
    ) -> list[dict]: ...


class LogQuery(Protocol):
    def query_logs(
        self, service: str | None = None, trace_id: str | None = None, limit: int = 100
    ) -> list[dict]: ...


class TraceQuery(Protocol):
    def get_trace(self, trace_id: str) -> list[dict]: ...
    def search_traces(self, limit: int = 12) -> list[str]: ...


class ChangeEvent(Protocol):
    def list_changes(self, sources: list[str] | None = None) -> list[dict]: ...


class Notification(Protocol):
    def notify(self, event: dict) -> None: ...


class IncidentCommand(Protocol):
    def get(self, incident_id: str) -> dict: ...
    def execute(self, incident_id: str, action_id: str, key: str) -> dict: ...
    def verify(self, incident_id: str) -> dict: ...
