# MiraiAPI integration — 5 December 2026, Asia/Dhaka

Measured against then-uncommitted integration changes on `0e40f3e` (Mamun), before the later user-authorized review and commit/push. This supplements the earlier freeze evidence; it does not replace that historical record.

| Check | Observed result |
| --- | --- |
| Requested model | `claude-sonnet-5`, adapter `claude`, base URL `https://api.miraiapi.com` |
| Real connectivity | HTTP 200 from `POST /v1/messages`; gateway response reported `claude-sonnet-5`; requested OK reply received. This verifies the gateway response, not independent upstream model identity. |
| Authentication / format | Installed Anthropic SDK's standard Bearer authentication, Messages JSON, SDK version/content-type headers. No custom authentication override needed. |
| Official endpoint compatibility | Mock-transport SDK tests verify unset/empty/whitespace base URL uses `https://api.anthropic.com/v1/messages`; no authenticated request was made to the official endpoint with the gateway credential. |
| Initial A / F app analysis | Both hit the unchanged 20-second deadline; labelled rules fallback, manual review, incident state unchanged. Initial A PIR returned fallback while the circuit was open. |
| After prompt clarification | A still timed out; F reply failed schema validation; A PIR reply was not valid JSON. All used labelled rules fallback. |
| Final F app analysis | `status=ai`, `used_adapter=claude`, `validation.valid=true`, uncached, 18,078.45 ms, 4,032 reported tokens. Three valid evidence links; `deliberate_mitigation`, `hold_for_review`. |
| Final F app PIR | `status=ai`, `used_adapter=claude`, `validation.valid=true`, uncached, 12,926.45 ms, 3,142 reported tokens. This is a review of the current awaiting-approval incident, not evidence of completed recovery. |
| Safety | F stayed `AWAITING_APPROVAL`; incident state unchanged by analysis. No recovery action, approval, closure or demo reset was performed. |
| Browser | Dashboard A showed `AI unavailable — rules fallback`; F showed `AI advisory`. Requested model, evidence links and matching advisory status appeared on Dashboard/Remediation. Existing UI was reused. |
| Regression | `.venv/bin/python -m pytest -q`: 158 passed, 10 skipped, one dependency deprecation warning, 42.08 s. Includes five new SDK routing/auth/body/cache tests. |
| Build | `npm --prefix frontend run build`: passed, 52 modules. |

The separate diagnostic received an A analysis after 28.374 seconds but rejected its evidence citation. Later isolated fresh-bundle F analysis and A PIR passed validation within 20 seconds. Those diagnostics were not stored as app results. Full sanitized attempt summaries are in [results.json](results.json).

The provider prompt now explicitly restricts citations to `evidence[].id` and asks for concise prose. Strict output/evidence validation, human approval, existing input/output bounds, 20-second runtime deadline, retries, circuit breaker and fallback remain active. Provider availability and output validity are variable; these results do not establish reliable latency or calibrated reasoning quality. Analysis/PIR and remediation advisory context share the configured adapter; actual attribution authority, recovery planning, safety and execution remain deterministic.

Only the ignored local `.env` holds the credential. Nonsecret base URL/model/adapter settings were updated there, and persisted settings were switched through `/agent/settings`. No credentials, raw request headers or raw provider replies are in this evidence. The backend was restarted; the existing Vite server remained running because no frontend source changed.

Start from repository root using two terminals:

```bash
.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

```bash
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://localhost:5173/?scenario=F`. Saved settings currently select Claude / `claude-sonnet-5`; environment defaults do not overwrite previously saved SQLite settings. A cached validated result is labelled AI advisory; a new provider request may still fall back. Rules can be selected in Agent activity for an offline demo.

## Later pre-push review

The user subsequently authorized fixes, commit and push to Mamun. Successful AI PIR responses now return `degraded_reason=null`; selected Rules retains its explicit fallback reason, covered by two new offline regression cases. Evidence rows use an ordinary evidence prop rather than React's special ref prop; the budget-stop effect declares its stable reload callback and state dependencies. Unused imports/props were removed without changing the design.

- Final regression: **160 passed, 10 skipped, one dependency warning**, 42.46 s.
- Build: passed, 52 modules.
- Lint: exit 0, five remaining existing React state/effect/Fast Refresh warnings.
- Browser A/F: expected fallback/live badges, original evidence from both Dashboard and Evidence explorer, and Remediation loaded; no JavaScript errors. Cached reasoning was reused; no new hosted inference was requested for this review.
- The backend was restarted with the metadata fix. No demo reset, approval, recovery execution or closure was performed.

The initial integration measurements above remain historical; this review did not rerun or relabel them.
