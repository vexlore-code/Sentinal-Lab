"""Bounded live JSONL change feeds, one independently reported source per port."""

from datetime import datetime
import json
from pathlib import Path
from backend.adapters.advanced_fixtures import identity


class LocalChangeFeed:
    def __init__(self, root, config, scenario):
        self.root, self.config, self.scenario = Path(root), config, scenario
        self.gaps = []

    def list_changes(self, sources=None):
        self.gaps = []
        records = {}
        for source, name in self.config["files"].items():
            if sources is not None and source not in sources:
                continue
            path = self.root / name
            try:
                if path.stat().st_size > self.config["max_bytes_per_source"]:
                    raise ValueError("Change feed exceeds configured byte budget")
                rows = path.read_text().splitlines()
                if len(rows) > self.config["max_records_per_source"]:
                    raise ValueError("Change feed exceeds configured record budget")
                for line in rows:
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if (
                        not isinstance(event, dict)
                        or event.get("source", source) != source
                    ):
                        raise ValueError("Invalid change source")
                    datetime.fromisoformat(event["at"])
                    if event.get("scenario", self.scenario) != self.scenario:
                        continue
                    value = {**event, "source": source}
                    value["id"] = identity(value)
                    records[value["id"]] = value
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.gaps.append(
                    {
                        "source": source,
                        "reason": type(error).__name__,
                        "detail": "Change feed unavailable, malformed or over budget",
                    }
                )
        return sorted(records.values(), key=lambda event: event["at"])
