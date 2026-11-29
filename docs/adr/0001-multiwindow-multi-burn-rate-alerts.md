# ADR 0001: Alert on error-budget burn rate over two windows

- **Status:** Accepted
- **Date:** 2026-11-29

## Context

Threshold alerts on raw signals ("error rate above 1% for 5 minutes", "CPU above 80%")
page people for blips that users never notice. They also stay silent through slow leaks
that miss the objective over a month. On-call trust erodes quickly in both directions.

## Decision

Alert on how fast the error budget is being spent, using the four conditions from the
Google SRE Workbook, each with a long window and a short window (one twelfth of it):

| Severity | Long / short window | Burn rate | Meaning |
|---|---|---|---|
| page | 1h / 5m | 14.4 | 2% of a 30-day budget gone in an hour |
| page | 6h / 30m | 6 | 5% gone in six hours |
| ticket | 1d / 2h | 3 | 10% gone in a day |
| ticket | 3d / 6h | 1 | on track to spend the whole budget |

The long window makes the alert significant; the short window makes it stop soon after
the problem does, instead of firing for another hour on stale data. Tickets are
inhibited in Alertmanager while the same SLO is paging.

## Consequences

- Alerts track user impact, expressed in the business's own objective, and they scale
  with it: a 99.9% service pages at 1.44% errors, a 99% one at 14.4%.
- Very low-traffic services make ratios noisy. For those, raise the evaluation windows
  or add synthetic probes, because one failed request in five is a 20% error rate.
- Behaviour is pinned by promtool unit tests, including the "no page four minutes into
  an outage" case (ADR 0002).
