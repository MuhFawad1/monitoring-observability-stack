# ADR 0003: What counts as an error, and the PromQL details that make it true

- **Status:** Accepted
- **Date:** 2026-11-29

## Decision

1. **Only failures the service owns spend the budget.** For llm-gateway that is 5xx.
   429s from team rate limits and budgets are the gateway doing its job, so they are
   excluded. Client 4xx are excluded everywhere.
2. **No error series means zero errors.** Before the first 5xx, the error counter does not
   exist, so `sum(rate(errors[5m]))` returns nothing and the whole ratio becomes *no
   data*. The generator emits `(errors) or vector(0)` for the numerator only. Without it,
   dashboards show gaps and the 30-day average silently skips healthy periods. A promtool
   expression test pins this.
3. **SLI queries aggregate to one series per SLO** (`sum(...)` without `by`). Recording
   rules then carry exactly the `slo_service` and `slo_name` labels that the alerts and
   dashboards select on.
4. **Latency SLIs use histogram buckets as Prometheus 3 stores them.** Prometheus 3
   normalises the `le` label of classic histograms to a float string (`8` becomes `8.0`,
   checked against a live Prometheus 3.16 scraping llm-gateway), so the generator writes
   `le="8.0"`. The threshold must be an existing bucket bound.
5. **The period SLI is the mean of the 5-minute ratio**
   (`sum_over_time / count_over_time` over 30d). This is cheap and exact for steady
   traffic. It over-weights quiet hours when traffic is very uneven; use a ratio of
   30-day increases for such services.

## Consequences

Error budgets match what users and the business actually experience, and the
generated PromQL behaves correctly at the edges: no traffic, no errors, fresh restarts.
