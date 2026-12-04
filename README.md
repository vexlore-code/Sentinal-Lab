# CHA-BAGAN OPS AI — Complete Solution (R1–R17 · Scenarios A–R + 10 Variants)

**Agentic AI Incident Commander for a Service Mesh** — AI Builders Hackathon 2026 Grand Finale complete implementation covering both **Part I (R1–R6, Scenarios A–H & Corrected §17)** and **Part II (R7–R17, Scenarios I–R & all 10 Variants)**.

> `Collect → Observe → Correlate → Attribute → Decide → Remediate → Verify → Learn`

## Quick Start (Zero Paid APIs, Free Local Execution)

### 1. Python Backend & Test Suite
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Seed SQLite WAL database & UI snapshot across all 28 scenarios
python scripts/seed_demo.py

# Run complete verification suite (23 pytest tests + original fixture & acceptance checks)
PYTHONPATH=. pytest -v tests/
python tools/check_fixtures.py
python tests/check_cases.py
```

### 2. Frontend Build & Single-Instance Run
```bash
npm install
npm run build        # builds static operator UI into dist/

# Serve API + Operator Dashboard on http://localhost:8001
.venv/bin/uvicorn src.api.app:app --host 0.0.0.0 --port 8001
```

### 3. R17 High-Availability Deployment (2 API Instances + Outbox Worker + Nginx LB)
```bash
# Terminal 1: Start API-1 (:8001), API-2 (:8002), and standalone Outbox Worker sharing SQLite WAL
./scripts/run_ha.sh

# Terminal 2: Put Nginx Load Balancer on :8080 (with passive health checks & upstream retry)
docker run --rm -p 8080:8080 \
  -v "$PWD/stack/lb/nginx.conf:/etc/nginx/nginx.conf:ro" \
  --add-host=host.docker.internal:host-gateway \
  nginx:1.27.2-alpine
```

### 4. Optional Live Local Telemetry Stack (R7 / R9 / R13)
```bash
docker compose -f stack/docker-compose.yml up -d
python tools/replay_otlp.py I --shift-to-now
# Swap telemetry adapter live via API (automatic Circuit Breaker failover to fixtures if stack is stopped):
curl -X POST http://localhost:8001/agent/adapter -H "Content-Type: application/json" \
  -d '{"port":"telemetry","adapter":"live"}'
```

## Configuration & Data Reset
- **SLO, Exclusions & Safety Policy:** [`config/slo.yaml`](config/slo.yaml) — changing `objective` (e.g., `0.999` → `0.99`), `window_days`, `budgeting_method` (`occurrences` | `timeslices`), or `exclusions` via `PATCH /slo` or the UI recomputes indicators, budgets, burn rates, and tiers from stored data without re-ingestion.
- **Agent Autonomy, Tools, Guardrails & Adapters:** [`config/agent.yaml`](config/agent.yaml) — configure `reasoning.adapter` (`rules` | `llm` | `fault`), `remediation` (`git_pr` | `simulated`), `autonomy` (`L0`–`L3`), `kill_switch`, tool allowlists, and step/token/loop budgets.
- **Model Credentials:** Copy `.env.example` to `.env` for hosted providers (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_ENDPOINT`, `LLM_API_KEY`) or run local Ollama on `http://localhost:11434`. Never commit `.env`.
- **Reset & Reseed Database:** Run `python scripts/seed_demo.py` (recreates `data/cha_bagan_ops.db` cleanly).

## Demo Roles (Role Switcher in Top Bar & `x-role` Header)
| Role | Permissions |
|---|---|
| `sre-on-call` | Attribute, change severity, plan, approve, execute, verify, close, reopen, takeover, kill switch, autonomy |
| `platform-engineer` | Mesh & GitOps owner — full remediation, approval, autonomy & kill switch controls |
| `service-owner` | Confirm/decline attribution, edit plans, approve, verify, close |
| `engineering-manager` | Severity override, approve, close, kill switch |
| `viewer` | Read-only (demonstrates `403 FORBIDDEN` enforcement on mutating endpoints) |

## Architecture & Mandatory Design Patterns (Section 19)
- **Hexagonal Architecture (`src/domain/` = 100% pure Python stdlib):** Enforced by AST import test [`tests/test_architecture.py`](tests/test_architecture.py).
- **10 Mandatory Patterns:** Pipes & Filters (`src/domain/pipeline.py`), Strategy + Specification (`src/domain/slo.py`), Chain of Responsibility (`src/domain/safety.py`), State (`src/domain/lifecycle.py`), Command + Saga (`src/domain/saga.py`), Transactional Outbox + Event Sourcing + CQRS (`src/adapters/storage.py`), Anti-Corruption Layer (`src/domain/correlate.py`), Circuit Breaker + Bulkhead + Retry Budget (`src/domain/resilience.py`), Observer / Domain Events (`src/domain/events.py`).
- **Architecture Decision Records (5 ADRs):** [`docs/adr/`](docs/adr/) (including GitOps controller contention avoidance and out-of-model guardrails).
- **C4 Context & Container Diagrams:** [`docs/C4-ARCHITECTURE.md`](docs/C4-ARCHITECTURE.md).
- **Rules of Evidence (Section 14D):** [`docs/RULES-OF-EVIDENCE.md`](docs/RULES-OF-EVIDENCE.md).

## AI Approach & 5-Layer Out-of-Model Guardrails (R15 / R16)
1. **Substantive Operational AI:** `ReasoningPort` synthesizes unstructured proxy logs, configuration diffs, commit intent, and causal narratives with calibrated uncertainty — never an invented probability percentage.
2. **Code-Enforced Guardrails Outside the Model (`src/domain/guardrails.py`):**
   - **Layer 1 Input:** Neutralizes & flags prompt injections in untrusted logs/commits/spans (Scenario Q).
   - **Layer 2 Tool:** Enforces allowlist, blocks raw cluster/shell commands (`kubectl_delete_namespace`), requires `dry_run` + `idempotency_key`.
   - **Layer 3 Output:** Strict JSON validation, rejects invented evidence IDs (`LOG-A9`, `SPN-Z7`), rejects invented confidence percentages.
   - **Layer 4 Policy:** Prevents model from escalating autonomy (`L3`) or bypassing safety/approval gates.
   - **Layer 5 Budget:** Halts and escalates on step/tool/token/wall-clock/hourly-action limits and repeated identical plan loops (Scenario R `LLM-F5.1..F5.5`).
3. **Graceful Degradation:** An LLM outage trips the Circuit Breaker, preserves original telemetry observations, falls back to deterministic rules, and routes the incident to `NEEDS_REVIEW` (`MANUAL_REVIEW`).

## Complete Requirement Coverage (R1–R17)
- **R1 & R8 Observe:** Configurable exclusions + counterfactuals, 4-tier multi-window burn ladder, dual request+metric verification, 72h counter resets, scrape gaps (`NoDataScrapeGap`), latency p99 pre-503 queueing (`latency-queueing`), merchant `M-1007`, low-traffic `/v1/payments/payout`, Occurrences vs Timeslices, OpenSLO & Prometheus YAML export.
- **R2, R3, R9, R10 Correlate & Attribute:** PromQL/LogQL/TraceQL evidence links, semconv & label normalization, orphan CLIENT spans, `response_flags × reporter` classification, 4-source change stream (`git`, `gitops`, `k8s_audit`, `feature_flag`), mechanism-over-recency ranking (I, J, K, L, N, O, P, Q + `stats-missing`, `http2`, `ambient-waypoint`, `outlier-partial`, `outlier-full`, `authorship-ambiguity`).
- **R4, R5, R6, R11, R12 Decide, Remediate & Verify:** Ordered recovery ladder, 9-guard Safety Chain, GitOps PR Saga with field-level conflict resolution (`gitops-revert-conflict`), deny sync window recognition (`gitops-sync-window`), Flux 10m drift prediction (`gitops-flux-slow`), idempotency checked *before* state preconditions, separate `cause_removed` vs `symptom_resolved` verification (Scenario M), verified-only human closure.
- **R13, R14, R15, R16, R17 Meta, Learn, Agent, Guardrails & Serve:** Own OTel spans & SLO, dead-man's switch, 3 Section 14B alerts, calibration scorecard, Markdown PIR generator, operator correction learning, L0–L3 autonomy + Kill Switch + trajectory replay, 2 API instances + Nginx LB + standalone worker.

## Known Limitations
- Cluster and GitOps PR actions are simulated locally per Section 3 ("Out of scope": no live Kubernetes cluster or remote Git push required).
- Live Prometheus/Loki/Tempo/Ollama integrations require the optional local Docker stack (`stack/docker-compose.yml`) or Ollama daemon; when offline, circuit breakers automatically fail over to fixtures/rules in labelled degraded mode.
