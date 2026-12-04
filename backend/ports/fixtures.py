"""Fixture source port."""

from __future__ import annotations

from typing import Protocol

from backend.core.models import FixtureScenario


class FixtureRepository(Protocol):
    def list_scenarios(self) -> list[str]: ...

    def load(self, scenario: str) -> FixtureScenario: ...
