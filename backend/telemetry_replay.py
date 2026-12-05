"""Replay one advanced scenario through the configured real Collector.

Run: .venv/bin/python -m backend.telemetry_replay I
"""

import argparse
import json
from pathlib import Path
import yaml
from backend.adapters.advanced_fixtures import AdvancedRepository
from backend.adapters.otlp_replay import CollectorReplay
from backend.adapters.recovery_loader import load_recovery_config
from backend.adapters.sqlite_store import SQLiteStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario")
    parser.add_argument("--database-path")
    parser.add_argument(
        "--retry-metrics",
        action="store_true",
        help="Resend accepted timestamp-identical metric batches after an exporter repair; logs/traces remain deduplicated",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policy = yaml.safe_load((root / "config/advanced.yaml").read_text())
    storage = load_recovery_config(root / "config/agent.yaml").storage
    database = Path(args.database_path or storage["sqlite_path"])
    if not database.is_absolute():
        database = root / database
    data = AdvancedRepository(root / "problem/fixtures/advanced").load(args.scenario)
    result = CollectorReplay(SQLiteStore(database), policy["live"]).replay(
        data, retry_metrics=args.retry_metrics
    )
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["degraded"] else 0)


if __name__ == "__main__":
    main()
