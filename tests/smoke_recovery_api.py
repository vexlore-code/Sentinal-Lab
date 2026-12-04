"""Curl smoke test for the running simulated backend (explicit demo reset required).

Run: .venv/bin/python tests/smoke_recovery_api.py --reset --reset-after
"""

import argparse
import json
import subprocess
from uuid import uuid4


def run(base_url, reset_after=False):
    def request(method, path, body=None, expected=200):
        args = [
            "curl",
            "--silent",
            "--show-error",
            "--request",
            method,
            "--write-out",
            "\n%{http_code}",
            base_url.rstrip("/") + path,
        ]
        if body is not None:
            args += [
                "--header",
                "Content-Type: application/json",
                "--data-binary",
                json.dumps(body),
            ]
        completed = subprocess.run(args, check=True, capture_output=True, text=True)
        payload, status = completed.stdout.rsplit("\n", 1)
        data = json.loads(payload)
        assert int(status) == expected, (path, status, data)
        return data

    def incident(scenario):
        record = request("GET", f"/scenarios/{scenario}/incident")
        action = next(
            a for a in record["plan"]["actions"] if a["ladder_level"] == "roll_back"
        )
        return record, action, f"/incidents/{record['incident_id']}"

    request("POST", "/demo/reset")
    actor = {
        "actor": "demo-oncall",
        "role": "operator",
        "note": "Human reviewed the cause, target and safety evidence.",
    }
    a, action, root = incident("A")
    assert action["decision"] == "HELD_FOR_APPROVAL"
    action_path = root + "/actions/" + action["action_id"]
    denied = request("POST", root + "/close", actor, 409)
    assert denied["error"]["code"] == "CLOSE_REFUSED"
    request("POST", action_path + "/approve", actor)
    key = {"idempotency_key": str(uuid4())}
    assert request("POST", action_path + "/execute", key)["result"] == "applied"
    assert request("POST", action_path + "/execute", key)["result"] == "replayed"
    verification = request("POST", root + "/verify")["verification"]
    assert verification["cause_removed"] and verification["symptom_resolved"]
    resolved = request("POST", root + "/close", actor)
    assert resolved["status"] == "RESOLVED" and resolved["budget_consumed"] is not None

    f, action, root = incident("F")
    assert action["decision"] == "HELD_FOR_APPROVAL"
    findings = {e["guard"]: e for e in action["evidence"]}
    assert findings["human-recency"]["age_minutes"] == 22
    assert findings["emergency-pattern"]["match"]
    request(
        "POST",
        root + "/actions/" + action["action_id"] + "/execute",
        {"idempotency_key": str(uuid4())},
        409,
    )

    g, action, root = incident("G")
    assert action["decision"] == "REFUSED" and action["guard"] == "self-heal-ownership"
    assert g["status"] == "ESCALATED"

    h, action, root = incident("H")
    assert h["status"] == "VERIFYING"
    failed = request("POST", root + "/verify")
    assert (
        failed["status"] == "ESCALATED"
        and failed["verification"]["cause_removed"] is False
    )
    assert not failed["verification"]["symptom_resolved"]
    history = request("GET", root + "/history")
    assert sum(e["event_type"] == "verification_recorded" for e in history) == 1
    assert request("GET", "/health")["status"] == "ok"
    result = {
        "A": resolved["status"],
        "A_budget_consumed": resolved["budget_consumed"],
        "F": f["status"],
        "F_human_age_minutes": findings["human-recency"]["age_minutes"],
        "G": g["status"],
        "H": failed["status"],
        "H_observed_error_rate": failed["verification"]["observed_error_rate"],
        "simulation": "simulated",
    }
    if reset_after:
        request("POST", "/demo/reset")
        result["demo_store"] = "reseeded for a fresh demo"
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Authorize clearing and reseeding the demo database before checks.",
    )
    parser.add_argument(
        "--reset-after",
        action="store_true",
        help="Leave a fresh demo database after the checks.",
    )
    args = parser.parse_args()
    if not args.reset:
        parser.error(
            "--reset is required because this smoke test reseeds the demo store"
        )
    run(args.base_url, args.reset_after)
