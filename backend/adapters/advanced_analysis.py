"""Composition for advanced fixture analysis; no scenario-specific answers."""

import yaml
from backend.adapters.advanced_fixtures import AdvancedRepository
from backend.adapters.config_loader import load_slo_config
from backend.adapters.attribution_loader import load_attribution_config
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.telemetry import tracer
from backend.core.counters import advanced_slo
from backend.core.advanced_analysis import advanced_attribution, advanced_verification


class AdvancedAnalysis:
    def __init__(self, root, policy_path=None, store=None):
        self.root = root
        self.store = store
        self.policy_path = policy_path or root / "config/advanced.yaml"
        self.repository = AdvancedRepository(root / "problem/fixtures/advanced")

    def policies(self):
        advanced = yaml.safe_load(self.policy_path.read_text())
        override = (
            self.store.config_setting("telemetry-adapter") if self.store else None
        )
        if override and override["adapter"] != "configured":
            advanced["telemetry"]["adapter"] = override["adapter"]
        slo = load_slo_config(self.root / "config/slo.yaml")
        return advanced, slo.services[advanced["availability"]["service"]]

    def evaluate(self, scenario_id, method=None, end=None):
        data = self.repository.load(scenario_id)
        if end is not None and not 2 <= end <= data["window"]["points"]:
            raise ValueError("end must be a sample count within the supplied window")
        policy, service = self.policies()
        telemetry = {
            "source": "fixture",
            "degraded": False,
            "query_calls": 0,
            "query_links": [],
        }
        if policy["telemetry"]["adapter"] == "live":
            from backend.adapters.live_telemetry import load_live

            data, telemetry = load_live(data, policy)
        elif policy["telemetry"]["adapter"] != "fixture":
            raise ValueError("Unknown telemetry adapter")
        if policy["changes"]["adapter"] == "files":
            from backend.adapters.change_feed import LocalChangeFeed

            feed = LocalChangeFeed(self.root, policy["changes"], data["scenario"])
            data = {
                **data,
                "changes": feed.list_changes(),
                "change_source_gaps": feed.gaps,
            }
            telemetry["change_source"] = "live local JSONL feeds"
            telemetry["change_source_gaps"] = feed.gaps
        elif policy["changes"]["adapter"] != "fixture":
            raise ValueError("Unknown change-event adapter")
        with tracer.start_as_current_span("advanced.observe"):
            slo = advanced_slo(data, service, policy, method=method, end=end)
        with tracer.start_as_current_span("advanced.attribute"):
            attribution = advanced_attribution(
                data,
                policy,
                load_attribution_config(self.root / "config/attribution.yaml"),
                load_recovery_config(self.root / "config/agent.yaml").agent,
            )
        with tracer.start_as_current_span("advanced.verify"):
            verification = advanced_verification(data, slo, policy)
        verification["source"] = telemetry["source"]
        return {
            "scenario": data["scenario"],
            "title": data["title"],
            **telemetry,
            "slo": slo,
            "attribution": attribution,
            "verification": verification,
        }
