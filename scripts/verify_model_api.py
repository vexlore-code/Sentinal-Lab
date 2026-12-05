"""Measure an installed local model through the API using a disposable database.

No model is downloaded and no remediation is executed.
"""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml
from fastapi.testclient import TestClient
from backend.api.main import create_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Already installed Ollama model")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/evidence/2026-12-05-completion/local-model-api.json"),
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="sentinal-model-api-") as temp:
        base = Path(temp)
        policy = yaml.safe_load((root / "config/agent.yaml").read_text())
        policy["reasoning"].update(
            adapter="ollama",
            ollama_model=args.model,
            **policy["reasoning"]["local_profile"],
        )
        settings = base / "agent.yaml"
        settings.write_text(yaml.safe_dump(policy))
        app = create_app(database_path=base / "model.db", recovery_path=settings)
        with TestClient(app) as client:
            incident = client.get("/scenarios/A/incident").json()
            prefix = "/incidents/" + incident["incident_id"]
            review = client.post(prefix + "/post-incident-review")
            assert review.status_code == 200, review.text
            assert not review.json()["degraded"], review.text
            step = client.post(prefix + "/agent/step")
            assert step.status_code == 200, step.text
            state = step.json()
            event = state["trajectory"][-1]
            assert event["model"] == args.model and not event.get("guardrail"), event
            assert (
                state["autonomy"] == "L1" and state["status"] == "AWAITING_APPROVAL"
            ), state
            with app.state.incidents.store.transaction() as tx:
                effects = tx.connection.execute(
                    "SELECT count(*) FROM executions"
                ).fetchone()[0]
            assert effects == 0
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(
                    {
                        "passed": True,
                        "source": "Real local Ollama-compatible API; no mocked model output",
                        "temporary_policy": {
                            "adapter": "ollama",
                            "ollama_model": args.model,
                            **policy["reasoning"]["local_profile"],
                        },
                        "review": review.json(),
                        "agent": state,
                        "effects": effects,
                    },
                    indent=2,
                )
            )
    print(
        "PASS: actual model review and schema/evidence-validated L1 proposal; zero effects"
    )


if __name__ == "__main__":
    main()
