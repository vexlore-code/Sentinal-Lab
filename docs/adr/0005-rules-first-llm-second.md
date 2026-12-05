# ADR 0005: Keep measurement in rules and add advisory reasoning behind a port

## Status

Accepted for the implemented Reasoning interface, rules/Claude/local/fault adapters, runtime configuration swap, validated advisory analysis/PIR and recorded operator review. Live provider quality/calibration and a complete agent remain Proposed or unmeasured.

## Context

Measurements, evidence IDs, permissions and lifecycle must be reproducible. Section 7 also calls for semantic explanation of logs, change intent and caller/callee ownership. A hosted SDK dependency alone is not a successful model demonstration.

## Decision

Keep deterministic SLO arithmetic, attribution/ranking, severity, safety and lifecycle in the domain core. `backend/core/ports/reasoning.py` is a pure protocol; adapters implement `generate(bundle, task)`. RulesReasoning works offline, ClaudeReasoning uses the async Anthropic SDK with optional `ANTHROPIC_BASE_URL` (MiraiAPI); unset/empty routes to the official Anthropic endpoint, LocalReasoning (code present, not live-verified) calls Ollama HTTP off the event loop and FaultReasoning replays the supplied fault file.

Select an adapter from environment defaults and persist live changes through `/agent/settings`. The same incident can be explained by another adapter without a code change or restart. Settings and analysis metadata persist in SQLite. Other required telemetry/remediation ports still lack interchangeable live adapters.

Input contains the actual attribution/candidates, quoted diffs/messages/authors/timestamps, cited metric/log/span records, impact/severity and recorded intent correction. It is size-limited. Strict JSON output includes narrative, change intent/reason, log interpretation, owner assessment, unknowns, an operator question, citations and structured cause claims. The validation boundary rejects unsupported or contradictory structured claims. All untrusted text is labelled data; the model cannot issue actions or loosen safety.

Provider calls have timeout/retry/circuit limits and rules fallback. Analyses persist adapter/model/status, input digest, output, validation, duration and token metadata with history. PIR uses the same boundary with actual attribution, impact and bounded history; its old history-format failure is fixed. For compatibility PIR artifacts are stored separately without appending to the legacy history endpoint.

Operators accept/correct intent and confirm/correct an evidenced attribution with actor, role and rationale. Corrections remain in audit, affect subsequent rules explanation and require a fresh plan/approval. Arbitrary unknown targets and post-execution attribution edits are refused. There is no generalized learning or model retraining.

## Limitations

Offline rules, fault replay and mocked timeout behavior are tested. MiraiAPI live output was validated for F analysis/PIR in the integration run and A/F/Q analysis in the final 45-second-deadline run. The requested model is `claude-sonnet-5`; the gateway reports that model, but upstream identity is not independently verified. Local Ollama remains not live-verified. Prior calls timed out or failed validation; successful samples do not establish reliability or calibration. Rules cannot infer private human intent and ask the operator. A small pattern scan is not comprehensive injection defense. Structured checks cannot prove all free-text statements. Full reporter-aware multi-source attribution, model calibration, typed action tools and an autonomous bounded agent remain incomplete.

Evidence: `tests/test_reasoning.py`, `test_human_review.py`, `test_agent_controls.py`, `test_agentic_scenarios.py`; `docs/evidence/2026-12-05-freeze/results.md`.
