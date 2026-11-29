# Runbook: llm-gateway availability burn

**Alerts:** `LlmGatewayAvailabilityFastBurn` (page), `LlmGatewayAvailabilitySlowBurn` (ticket)
**SLO:** 99.5% of chat requests succeed over 30 days (error budget: 0.5%, about 3.6 hours
of total outage a month).

## What the alert means

| Alert | Fired because | Budget at risk |
|---|---|---|
| Fast burn (page) | the 1h and 5m error ratios are both above 7.2%, or the 6h and 30m ratios are both above 3% | 2% of the month's budget per hour |
| Slow burn (ticket) | the 1d and 2h ratios are both above 1.5%, or the 3d and 6h ratios are both above 0.5% | the whole budget before the month ends |

Only 5xx count. 429s from team budgets and rate limits are policy decisions and are
excluded (docs/adr/0003).

## Triage (first 10 minutes)

1. **Which upstream?** In Prometheus:
   ```promql
   sum by (target, outcome) (rate(llm_gateway_upstream_requests_total[5m]))
   ```
   A single target with 429 or 5xx outcomes is a provider problem. Every target failing
   points at the gateway or its network path.
2. **Is fallback working?**
   ```promql
   sum by (from, to) (rate(llm_gateway_fallbacks_total[5m]))
   sum by (target) (rate(llm_gateway_circuit_open_skips_total[5m]))
   ```
   Fallbacks with few client errors mean the gateway is absorbing the outage. Open
   circuits on every target of an alias mean clients now get 503s.
3. **Which teams are affected?**
   ```promql
   sum by (team, alias) (rate(llm_gateway_requests_total{status=~"5.."}[5m]))
   ```

## Mitigate

- **One provider down:** confirm the alias has a healthy fallback target. If not, add one
  (for example the same model on Bedrock or Vertex AI) and roll out the config.
- **Provider throttling (429s upstream):** move heavy teams to an alias whose first target
  has spare quota, or lower their `requests_per_minute` while the quota is raised.
- **Gateway errors on every target:** check recent deploys and roll back. Check egress
  (NAT, proxy, DNS) from the gateway pods to the provider endpoints.

## Afterwards

Record the budget consumed (Grafana, "SLOs: llm-gateway", *Error budget remaining*). If
more than 25% of the month's budget went in one incident, run a postmortem and agree any
reliability work before further feature changes to the gateway.
