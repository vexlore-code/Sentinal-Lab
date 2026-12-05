# ADR 0005: Use rules for measurement and add LLM reasoning behind a port

## Current decision — 5 December 2026

Accepted. Rules own measurements, reporter/mechanism/field/discriminator ranking, evidence and safety. `RulesReasoning`, `ClaudeReasoning`, `OllamaReasoning` and `FaultReasoning` implement the port, with configured circuit/concurrency/time/output bounds. The background coordinator observes, asks for a plan, awaits approval, dispatches and verifies/reflects. Guardrails validate references against stored evidence and cannot be changed by model output.

Actual local Swift model API review and validated L1 proposal were measured without effects. A separate SIGKILL experiment uses a synthetic compatible endpoint to prove bounded failure/readiness behavior; it is not a real-model accuracy test. Raw fault outputs exercise schema/evidence/tool/policy refusal and repeated-plan escalation. Defaults remain portable (`auto` chooses rules without a Claude key); an installed model can be selected by the full launcher.

Human corrections only reorder evidenced candidates; review-based calibration is distinct from organisers' hidden ground truth. J/K causal gaps and the single supplied N histogram route remain explicit. No wider causal accuracy or model latency benchmark is asserted.

## Historical baseline decision

The text below records the earlier documentation-only assessment. Its absent-feature statements are superseded by the current decision above.

## Status

Proposed for the `Reasoning` port and LLM integration. The deterministic rules described below are already implemented.

## Context

The platform must distinguish a caller-side mesh refusal from a failing upstream application, rank causal changes, and abstain when evidence is missing. A plausible sentence is insufficient evidence for a configuration rollback. Measurements, record IDs, policy, and lifecycle decisions need reproducible validation.

The statement also requires a substantive AI contribution and, in Part II, model/fault adapters and bounded operation. Current deterministic attribution does not satisfy those requirements by itself.

## Decision

Retain the current deterministic pipeline:

1. Parse log/span response flags and statuses, plus canary and pod evidence.
2. Select the configured failure mechanism and distinguishing metric.
3. Match that mechanism to candidate object kinds and control-plane fields.
4. Rank matching fixture revisions and retain commit, merge, and sync metadata.
5. Link concrete metrics, logs, and spans; list missing evidence and ruled-out alternatives. Return `NEEDS_REVIEW` if a supported cause cannot be established.

The full target design is **response flag × reporter → mechanism → candidate fields → change events → evidence**. The current implementation uses reporter/caller evidence in explanations, but is not a general reporter-aware classifier for all advanced variants. It does not ingest all four live change sources.

Propose a new `Reasoning` protocol between validated domain inputs and model output. A Claude adapter and a local adapter using [Ollama's API](https://docs.ollama.com/api/introduction) would implement it, alongside a deterministic rules adapter and a fault adapter for the supplied malformed-output fixtures. The protocol, those adapter classes, configurable selection, and their contract tests do not exist yet. Ollama is a proposed integration target, not an installed or tested dependency.

An LLM may help interpret intent and produce reviewable candidates. It must not invent measurements, decide authorization, change autonomy, execute raw commands, or resolve an incident. Schema, evidence-ID, policy, tool, and budget checks belong outside the model as described in [ADR 0002](0002-guardrails-outside-model.md).

## Alternatives considered

- **Let an LLM select and execute a rollback directly.** Rejected because fluent output cannot prove causality, permissions, or reversibility.
- **Claim the Anthropic SDK dependency proves AI integration.** Rejected: the current PIR route fails before calling the SDK, and a dependency is not an observed model result.
- **Never add model reasoning.** Rejected as the intended final design because the statement requires an observable AI step. Current deterministic operation is the documented present state, not full compliance.

## Consequences

The current core works without credentials and has reproducible fixture tests. It lacks a working LLM contribution. The optional PIR route contains Claude and fallback code but returns HTTP 500 due to a history list/object mismatch. Fixing that is future implementation work; this documentation task changes no code. Model availability, latency, token use, calibration, and local-model behavior have not been measured.

Evidence: [`backend/core/attribution.py`](../../backend/core/attribution.py), [`config/attribution.yaml`](../../config/attribution.yaml), [`test_r2_attribution.py`](../../tests/test_r2_attribution.py), and the failing PIR response in [raw API evidence](../evidence/2026-12-05/api-results.json).
