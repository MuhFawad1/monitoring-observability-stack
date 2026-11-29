# ADR 0002: Generate rules from specs, commit the output, test it with promtool

- **Status:** Accepted
- **Date:** 2026-11-29

## Context

Hand-written burn-rate rules are long and repetitive: seven recording rules per SLO,
metadata, and two multi-clause alerts. Teams copy them, change one threshold and miss
another. Reviewers can't see the intent (99.9% over 30 days) behind the arithmetic
(`> 0.0144`).

## Decision

- Teams write a short YAML spec per service (`slos/*.yaml`). `slogen generate` produces
  the Prometheus rule files and Grafana dashboards.
- Generated files are committed, so reviewers see the exact PromQL that will run and
  Prometheus needs no generator at runtime. CI fails if they are stale
  (`slogen generate --check`).
- promtool unit tests (`tests/promtool/`) feed synthetic traffic and assert when each
  alert must and must not fire. They test the generated output, independently of the
  generator's own unit tests.

## Consequences

- A threshold change is a one-line spec diff, plus a reviewed diff of the generated rules.
- Generator bugs are caught by behaviour, not by reading code: the "missing error series
  reads as no data" bug was found by running the stack, then pinned with a promtool
  expression test (ADR 0003).
