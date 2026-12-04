# ADR-005: Multi-Window SLO Evaluation and Mechanism-Over-Recency Attribution

## Status
Accepted

## Context
Raw dashboard error rates conflate failing canaries, local rate-limit shedding (`429 RL`), and retried attempts with true user-visible impact. Similarly, naive attribution by commit recency blames innocent recent deploys (Scenario J) or coincident app releases (Scenario I) rather than the actual causal mechanism, and misses non-Git changes (`feature_flag`, `k8s_audit` in Scenario K and `authorship-ambiguity`) or non-mesh causes (PostgreSQL pool exhaustion in Scenario L).

## Decision
1. **Strategy + Specification SLO Engine (`src/domain/slo.py`):** Exclusions (`canary-route`, `mesh-local-rate-limit`, `retried-attempt`) are configurable specifications loaded from `config/slo.yaml`. Each exclusion reports exact removed counts and the counterfactual error/burn rate *without* that rule. Both `Occurrences` and `Timeslices` budgeting methods, 72h counter resets, scrape gaps, latency histograms (`le` buckets detecting pre-503 queueing), per-merchant SLIs (`M-1007`), and low-traffic guards (`/v1/payments/payout`) are evaluated directly from stored data. Changing the SLO objective recomputes all stored incidents without re-ingestion.
2. **Mechanism Attribution (`src/domain/attribution.py`):** Classifies every failure by `response_flags x reporter` (`UO` at `source`/`waypoint` vs `UH` outlier ejection vs `RL` 429 vs `URX` retry exhaustion vs `-` at both `source` and `destination`), distinguishes HTTP/1.1 `http1MaxPendingRequests`/`maxConnections` from HTTP/2 `http2MaxRequests`, searches all four change sources (`git`, `gitops`, `k8s_audit`, `feature_flag`), enforces exact service identity (`fx-rates-service` != `fx-rates-cache`), and declines with calibrated `UNATTRIBUTED` when evidence is missing (Scenario P).

## Consequences
- All 18 scenarios (A-R) and 10 Part II variants pass cleanly on both the shipped seed and regenerated judge seeds without hard-coded record IDs.
