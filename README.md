# monitoring-observability-stack: SLOs as code

[![CI](https://github.com/MuhFawad1/monitoring-observability-stack/actions/workflows/ci.yml/badge.svg)](https://github.com/MuhFawad1/monitoring-observability-stack/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/slo-toolkit)](https://pypi.org/project/slo-toolkit/)
![Prometheus 3](https://img.shields.io/badge/prometheus-3.x-E6522C)
![Grafana](https://img.shields.io/badge/grafana-13-F46800)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Define service level objectives in a few lines of YAML; `slogen` generates the
Prometheus recording rules, error-budget metrics, multi-window multi-burn-rate alerts
and Grafana dashboards. The alerts are unit-tested with promtool, and a local stack
runs them against a live service.

The example SLOs cover two real services from this portfolio: the
[llm-gateway](https://github.com/MuhFawad1/llm-gateway) and the scoring API of the
[mlops-platform](https://github.com/MuhFawad1/mlops-platform). They use the metrics those
services actually export.

## Why

Alerting on CPU or on "error rate above 1% for 5 minutes" pages people for blips users
never notice, and misses slow leaks that blow a monthly objective. Burn-rate alerting
(Google SRE Workbook) pages only when the error budget is being spent fast enough to
matter, and resets quickly once the problem stops.

```mermaid
flowchart LR
    S[slos/*.yaml] --> G[slogen generate]
    G --> R[generated/prometheus<br/>recording rules + alerts]
    G --> D[generated/grafana<br/>dashboards]
    R --> T{{promtool unit tests}}
    R --> P[Prometheus] --> A[Alertmanager<br/>page / ticket]
    D --> F[Grafana]
```

## A spec

```yaml
service: llm-gateway
owner: ai-platform
slos:
  - name: availability
    description: Chat requests that do not fail on the gateway side.
    objective: 99.5
    window: 30d
    sli:
      ratio:
        errors: sum(rate(llm_gateway_requests_total{status=~"5.."}[{{window}}]))
        total: sum(rate(llm_gateway_requests_total[{{window}}]))
    alerting:
      runbook_url: https://github.com/MuhFawad1/monitoring-observability-stack/blob/main/docs/runbooks/llm-gateway-availability.md
  - name: upstream-latency
    description: Upstream model calls that answer within 8 seconds.
    objective: 95
    sli:
      latency:
        histogram: llm_gateway_upstream_duration_seconds
        threshold: 8
    alerting:
      page: false
```

Each SLO becomes:
- seven SLI windows (5m through 3d) plus the 30-day SLI
- objective, budget, budget-remaining and burn-rate series
- a **page** alert (14.4× over 1h/5m, or 6× over 6h/30m)
- a **ticket** alert (3× over 1d/2h, or 1× over 3d/6h)

The generated page alert, for a 99.5% objective:

```yaml
- alert: LlmGatewayAvailabilityFastBurn
  expr: |-
    (
      slo:sli_error:ratio_rate1h{slo_service="llm-gateway",slo_name="availability"} > 0.072
      and
      slo:sli_error:ratio_rate5m{slo_service="llm-gateway",slo_name="availability"} > 0.072
    )
    or
    (
      slo:sli_error:ratio_rate6h{slo_service="llm-gateway",slo_name="availability"} > 0.03
      and
      slo:sli_error:ratio_rate30m{slo_service="llm-gateway",slo_name="availability"} > 0.03
    )
  labels: {slo_service: llm-gateway, slo_name: availability, severity: page}
```

## Install

The generator is published on PyPI as `slo-toolkit`; the command is `slogen`.

```bash
pip install slo-toolkit        # or: uv tool install slo-toolkit
slogen validate slos && slogen generate slos
```

Releases are published from GitHub Actions with trusted publishing, so no PyPI token is
stored anywhere, and every file carries a signed attestation of the workflow that built it.

## Quickstart

```bash
uv sync
uv run slogen validate slos
uv run slogen generate slos      # writes generated/prometheus/*.rules.yml and generated/grafana/*.json
make test                        # pytest, freshness check, promtool check + alert tests
```

## The alerts are tested, not eyeballed

[`tests/promtool/`](tests/promtool) feeds synthetic traffic through the generated rules:

| Scenario | Expected |
|---|---|
| Healthy traffic for 3 hours | no page, no ticket |
| No 5xx series has ever existed | SLI reads 0, not "no data" |
| Hard outage (17% errors) after two healthy hours | no page 4 minutes in; page by minute 40 |
| Steady 2% errors for 25 hours | ticket, never a page |
| 80% of upstream calls slower than 8s | latency ticket (paging disabled for that SLO) |
| Scoring API at 99.9%: a 9% error spike | page within the hour |

## Run it live

```bash
make up                          # 2% errors: watch a slow burn
ERROR_PERCENT=20 make up         # an outage: fast burn
```

The stack runs the published `ghcr.io/muhfawad1/llm-gateway:0.1.0` image with mock
upstreams under synthetic traffic, plus:
- Prometheus loading the generated rules
- Alertmanager routing pages and tickets separately, and suppressing a ticket while the
  same SLO is paging
- Grafana with the generated dashboards: [localhost:3000](http://localhost:3000)

CI starts this stack on every change and asserts that the SLI series appear, that no
rule has an evaluation error, and that the dashboard loads.

## Design decisions

| ADR | Decision |
|---|---|
| [0001](docs/adr/0001-multiwindow-multi-burn-rate-alerts.md) | Alert on budget burn over two windows, not on raw thresholds |
| [0002](docs/adr/0002-generate-and-test-rules.md) | Generate rules from specs, commit the output, test it with promtool |
| [0003](docs/adr/0003-what-counts-as-an-error.md) | What counts as an error, and the PromQL edge cases that keep SLIs honest |

Runbook referenced by the llm-gateway alerts:
[docs/runbooks/llm-gateway-availability.md](docs/runbooks/llm-gateway-availability.md).

## Layout

```text
slos/                 one spec per service
src/slo_toolkit/      spec model, rule and dashboard generators, CLI (slogen)
generated/            committed output: Prometheus rules, Grafana dashboards
tests/                generator unit tests; promtool/ alert tests
stack/                local Prometheus, Alertmanager, Grafana, llm-gateway, traffic
docs/                 ADRs and runbooks
```

## Roadmap

- Emit `PrometheusRule` resources for the Prometheus Operator next to plain rule files.
- Import OpenSLO v1 specs.
- Per-tenant SLOs (grouped by a label such as `team`) with per-tenant budgets.
- A monthly budget report (Markdown) for service reviews.
- Synthetic-probe SLIs (blackbox exporter) for low-traffic services.

## License

[MIT](LICENSE)
