# R3–R6 recovery API

Run from the repository root:

```sh
.venv/bin/python -m uvicorn backend.api.main:app --reload --port 8000
.venv/bin/python -m pytest -q
.venv/bin/python tests/smoke_recovery_api.py --reset --reset-after
```

The smoke script invokes **curl** against a running server and resets only the
simulated demo store. All cluster writes and verification observations are
labelled `simulated`. The SQLite path is `storage.sqlite_path` in
`config/agent.yaml`; incident, action, execution-key and history records survive
process restart. `create_app(database_path=...)` supports isolated integration tests.

## Routes

| Method | Path | Response |
| --- | --- | --- |
| GET | `/scenarios/{id}/impact` | Affected measured routes, internal/user-visible rates, retry amplification, severity, named component |
| GET | `/scenarios/{id}/incident` | Create-once incident snapshot with plan, verification, budget and allowed actions |
| GET | `/incidents/{incident_id}` | Existing incident snapshot |
| POST | `/incidents/{incident_id}/actions/{action_id}/approve` | Incident |
| POST | `/incidents/{incident_id}/actions/{action_id}/reject` | Incident |
| POST | `/incidents/{incident_id}/actions/{action_id}/execute` | `{result: "applied" | "replayed", incident}` |
| POST | `/incidents/{incident_id}/verify` | Incident |
| POST | `/incidents/{incident_id}/close` | Incident |
| GET | `/incidents/{incident_id}/history` | Ordered array of history events |
| POST | `/demo/reset` | Atomically clear and reseed the demo incidents |

`/verification`, `/closure` and `/history/{incident_id}` are additive aliases.
Existing R1/R2 endpoints and response fields remain available.

Approval, rejection and closure bodies:

```json
{"actor":"demo-oncall","role":"operator","note":"Reviewed the evidence"}
```

Execute body:

```json
{"idempotency_key":"a-unique-client-request-key"}
```

Actor/role labels are caller-supplied demo identities; approved roles are
configured, and these endpoints do not implement a production authentication
provider. An automatic/agent role cannot approve an action or close an incident.

## Field conventions

- `severity` is an object with `level`, `reason`, `burn_rate`, `page_threshold`.
- Plan action `target`, `blast_radius`, `reversibility_note` and `description` are
  readable strings. `blast_radius_detail` additionally supplies structured scope.
- `ladder_level` is the configured action name; `ladder_rank` is its ordering.
- `reversible` and `executed` are booleans. `approved_by` is an actor string or
  null; `approval` also records role, note and UTC time.
- `decision` is `ALLOWED`, `HELD_FOR_APPROVAL` or `REFUSED`. `guard` names the
  determining guard. `evidence` retains the ordered guard findings, including
  F's principal, 22-minute age, emergency pattern and commit message.
- Only one selected command is executed per call. Approving a held action moves
  the incident to `EXECUTING`; successful execution moves it to `VERIFYING`.
- Verification independently reports `cause_removed`, `symptom_resolved`,
  `observed_error_rate`, `target_error_rate`, `note`. A successful write is not
  enough to close. Recovery remains `VERIFYING` until a human closes it.
- `budget_consumed` is null before closure and the fraction of the SLO-window
  error budget charged on user-visible failures after closure.
  `budget_consumed_failures` also supplies the original user-visible count.
- `allowed_actions` contains only applicable names from
  `approve`, `reject`, `execute`, `verify`, `close`.

A new key cannot execute an already executed action again. Reusing a key for a
different action is a 409 conflict. Replaying the original key works after
restart and adds an `action_replayed` audit event without another effect.
A stale target fails its before-value precondition, preventing an overwrite.

## Demo sequence

1. **A:** Get incident, select the `roll_back` action, approve, execute, verify,
   close. It reaches `RESOLVED` and retains its consumed budget and full history.
2. **F:** The rollback is held by human-recency and emergency-pattern guards.
   Executing without human approval returns 409 and records the refusal.
3. **G:** The rollback is refused because the named self-healing controller
   owns its repository path. The incident is `ESCALATED`; a Git revert PR is
   recommended rather than an out-of-band write.
4. **H:** The fixture already contains a prior failed rollback. GET imports that
   history **without executing it again or claiming an attributed cause** and
   returns `VERIFYING` with `prior_remediation`. POST verify observes the restored
   zero value, records the failed verification and reaches `ESCALATED` at the
   configured attempt limit. No infinite loop or automatic repeat occurs.

Most errors retain `{error: "CODE", message, detail}` and unknown identifiers
return 404. The close endpoint follows the requested special 409 body:
`{error: {code: "CLOSE_REFUSED", message}, message, detail}`. Refused state or
command attempts against a known incident are persisted in history. Normal
commands never delete history; the explicitly requested demo reset is the sole
exception.
