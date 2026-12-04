# R3–R6 frontend demo

The React/Vite interface now includes measured impact, an ordered recovery
ladder, human decisions, simulated execution, verification and audit history.
Remediation and Audit history are enabled in the sidebar. Existing dashboard
cards, charts, tables, evidence, service-map and SLO pages remain available.
Additional content uses page scrolling instead of overlapping panels.

## Run

The backend must already serve the contract in `backend/api/RECOVERY_API.md` on
`http://localhost:8000`. The existing Vite proxy sends `/api` there.

```sh
cd frontend
npm run dev
npm run build
```

Open `http://localhost:5173/?scenario=A`.

## Two-minute walkthrough

1. **A, about one minute:** Open **Remediation**, then find **Roll back** at
   ladder rank 5. Click **Approve**, enter a name, role `operator`, and a short
   reason. Click **Execute** and inspect the displayed idempotency key. Click
   **Submit again with same key**: the UI confirms “Replayed: no second effect.
   Recorded in history.” Click **Review verification**, then **Verify recovery**.
   Cause removed and Symptom resolved are separate Yes rows. Click **Close
   incident**, add a closure reason, and confirm. Status becomes Resolved and
   consumed error budget is displayed. Open **Audit history** for every step,
   newest first; expand **Before → after** for recorded changes.
2. **F, about twenty seconds:** Select F in the header. On Remediation, inspect
   the human-recency and emergency evidence: author, 22-minute age, emergency
   commit message/pattern. Rollback Execute is disabled until a human approves.
3. **G, about twenty seconds:** Select G. The red Escalated banner names the
   self-healing controller and recommends a Git revert PR. Refused actions
   cannot be approved or executed.
4. **H, about twenty seconds:** Select H. The backend has imported an earlier
   failed rollback; its restored value appears in the verification card. Click
   **Verify recovery** once. The failed verification produces an Escalated red
   banner, with no automatic retry loop.
5. Click **Reset demo** near the bottom of the sidebar and explicitly confirm.
   Select A: its new incident is back to Awaiting approval. Cancel leaves demo
   records unchanged.

Also inspect **D** on Dashboard for internal/user-visible rates, failed-attempt
rate, attempts per failed request, load amplification and both source counters.
**E** names the failing pod and shows SEV-2; its Quarantine target is one replica.
**B** targets the canary route.

## Interaction and failure behavior

- New Approve, Reject, Execute, Verify and Close operations honor
  `allowed_actions` as well as each action's decision/executed state.
- Replay reuses a previously completed request key. It stays available for that
  request because the backend permits replay during verification and after
  closure. It cannot create a new execution key.
- Keys are stored per incident/action in session storage before the first POST.
  A lost response can be retried with the same key. Reset clears only this app's
  stored request keys.
- Name, role and note are submitted to the real API. A refusal keeps the dialog
  open with its message. Nested `CLOSE_REFUSED` errors produce an amber notice.
- Every resource loads independently. A failed panel shows **Not available** and
  a local retry. Cancellation and refresh generations prevent stale scenario
  or reset data from enabling actions.
- Lifecycle steps come from history before/after states and current incident
  status, including review, approval and escalation branches.
- Audit times display HH:MM:SS in Asia/Dhaka (UTC+6). Stored UTC timestamps remain
  available in each time's tooltip.
- The interface labels all execution effects as a simulated cluster.

## Validation

The real `localhost:8000` API was exercised through the UI at **1366×768** and
**1440×900**: A approve/execute/replay/verify/close, newest-first history, F hold,
G refusal, H escalation, B/E targets, D amplification, rejection, confirmation
and reset. Existing pages render with no overlap or document horizontal overflow.

Additional checks cover isolated impact/SLO/attribution/incident/history outages,
a real unauthorized-role refusal, an injected nested 409 close response and
recovery, reset cancellation, 390/768px layouts, and dark mode. Production build
passes. Local QA scripts/screenshots are in `/tmp/sentinal-dashboard-qa/`.

Only frontend files change for this task. The supplied backend and API contract
are reused.
