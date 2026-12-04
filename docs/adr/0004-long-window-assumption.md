# ADR 0004: State the long-window assumption for five-minute fixtures

## Status

Accepted.

## Context

The baseline fixtures describe a five-minute window. They do not contain an observed hour, day, or three-day history. Section 17 item 5 explicitly warns that A's single-window burn of 142× is not automatically its one-hour burn. Treating absent history as measured data would overstate evidence.

## Decision

Expose `long_window_mode` in `config/slo.yaml`:

- **`clean_prior`**, the default: extend the denominator at the observed request rate and assume zero failures before the observed snapshot.
- **`observed_only`**: use the observed error rate as the rate for each evaluated window. This is an assumption, not a measurement of older traffic.

`evaluate_service()` returns the assumption text. `evaluate_tiers()` requires both long and short burn to meet a tier's factor. Exclusions are applied before evaluation. The four tier pairs are 1h/5m at 14.4×, 6h/30m at 6×, 1d/2h at 3×, and 3d/6h at 1×, as configured by the statement's ladder.

For scenario A at objective 0.999:

```text
Single-window burn = (4,260 / 30,000) / (1 - 0.999) = 142×
One-hour burn with clean prior = 142 × 5 / 60 = 11.8333×
Tier 1: long 11.8333 < 14.4, short 142 >= 14.4 → not firing
Additional minutes at this rate = ceil(14.4 × 60 / 142 - 5) = 2
```

The page estimate is conditional on the current burn continuing. If either required rate cannot meet the threshold at the current rate, the result says it will not page at that rate. With `observed_only`, A's four tiers fire because the snapshot rate is used for both windows.

## Alternatives considered

- **Use the five-minute rate as a measured one-hour rate.** Rejected because the fixture has no such observations. It is available only as the explicitly named `observed_only` assumption.
- **Invent historical time-series samples.** Rejected because it would make the evidence false.
- **Suppress every longer-window result.** Rejected for the baseline demo: the statement permits an explicit assumption, and comparative output explains its effect.

## Consequences

Judges can distinguish observed failures from extrapolated history. Objective changes recompute burn, budgets, and estimates from the same rows. This baseline evaluator is not the R8 72-hour counter evaluator: reset handling, gaps, latency, merchants, and real timeslice budgeting remain absent.

Evidence: [`test_r1_scenarios.py`](../../tests/test_r1_scenarios.py), [`test_page_estimate.py`](../../tests/test_page_estimate.py), and the measured [A SLO response](../evidence/2026-12-05/api-results.json). Background: Google's [SRE Workbook chapter on SLO alerting](https://sre.google/workbook/alerting-on-slos/) explains combining multiple windows and burn rates; the fixture-history assumption comes from the problem statement.
