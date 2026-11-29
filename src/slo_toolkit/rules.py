"""Prometheus rules: SLI recording rules, error-budget metadata and burn-rate alerts.

Alerting follows the Google SRE Workbook ("Alerting on SLOs", multiwindow, multi-burn-rate):

    severity  long  short  burn rate  budget consumed when it fires
    page      1h    5m     14.4       2% in one hour
    page      6h    30m    6          5% in six hours
    ticket    1d    2h     3          10% in one day
    ticket    3d    6h     1          on track to spend the whole budget

Both windows must be over the threshold: the long one proves the problem is significant,
the short one makes the alert stop soon after the problem does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from slo_toolkit.spec import SLO, ServiceSLOs

SLI_WINDOWS = ("5m", "30m", "1h", "2h", "6h", "1d", "3d")


@dataclass(frozen=True)
class BurnCondition:
    long: str
    short: str
    burn_rate: float


PAGE = (BurnCondition("1h", "5m", 14.4), BurnCondition("6h", "30m", 6.0))
TICKET = (BurnCondition("1d", "2h", 3.0), BurnCondition("3d", "6h", 1.0))


def _num(value: float) -> str:
    """Stable float formatting for expressions (no 0.07200000000000001)."""
    return f"{value:.10g}"


def _camel(*parts: str) -> str:
    return "".join(
        word.capitalize() for part in parts for word in part.replace("_", "-").split("-")
    )


def slo_labels(service: ServiceSLOs, slo: SLO) -> dict[str, str]:
    return {"slo_service": service.service, "slo_name": slo.name}


def selector(service: ServiceSLOs, slo: SLO) -> str:
    return f'slo_service="{service.service}",slo_name="{slo.name}"'


def error_ratio_expr(slo: SLO, window: str) -> str:
    if slo.sli.ratio is not None:
        errors = slo.sli.ratio.errors.replace("{{window}}", window)
        total = slo.sli.ratio.total.replace("{{window}}", window)
        # No error series yet (no 5xx ever seen) must read as 0 errors, not as missing data;
        # otherwise dashboards show gaps and the period average skips healthy time.
        return f"(\n  {errors}\n  or vector(0)\n)\n/\n(\n  {total}\n)"
    latency = slo.sli.latency
    if latency is None:  # unreachable: the SLI validator requires ratio or latency
        raise ValueError(f"SLO {slo.name} has no SLI")
    extra = f"{latency.selector}," if latency.selector else ""
    good = f'sum(rate({latency.histogram}_bucket{{{extra}le="{latency.le}"}}[{window}]))'
    total = f"sum(rate({latency.histogram}_count{{{latency.selector}}}[{window}]))"
    return f"1 - (\n  {good}\n  /\n  {total}\n)"


def _sli_group(service: ServiceSLOs, slo: SLO) -> dict[str, Any]:
    labels = slo_labels(service, slo)
    return {
        "name": f"slo:{service.service}:{slo.name}:sli",
        "rules": [
            {
                "record": f"slo:sli_error:ratio_rate{window}",
                "expr": error_ratio_expr(slo, window),
                "labels": labels,
            }
            for window in SLI_WINDOWS
        ],
    }


def _meta_group(service: ServiceSLOs, slo: SLO) -> dict[str, Any]:
    labels = slo_labels(service, slo)
    sel = selector(service, slo)
    budget = _num(slo.error_budget)
    period = slo.window
    return {
        "name": f"slo:{service.service}:{slo.name}:meta",
        "rules": [
            {
                "record": "slo:objective:ratio",
                "expr": f"vector({_num(slo.objective / 100)})",
                "labels": labels,
            },
            {"record": "slo:error_budget:ratio", "expr": f"vector({budget})", "labels": labels},
            {
                # Average of the 5m ratio over the SLO period: cheap, and exact for steady traffic.
                "record": f"slo:sli_error:ratio_rate{period}",
                "expr": (
                    f"sum_over_time(slo:sli_error:ratio_rate5m{{{sel}}}[{period}])\n"
                    f"/\ncount_over_time(slo:sli_error:ratio_rate5m{{{sel}}}[{period}])"
                ),
                "labels": labels,
            },
            {
                "record": "slo:error_budget_remaining:ratio",
                "expr": f"1 - (slo:sli_error:ratio_rate{period}{{{sel}}} / {budget})",
                "labels": labels,
            },
            *(
                {
                    "record": f"slo:burn_rate:ratio_rate{window}",
                    "expr": f"slo:sli_error:ratio_rate{window}{{{sel}}} / {budget}",
                    "labels": labels,
                }
                for window in ("5m", "1h", "6h", "1d")
            ),
        ],
    }


def _alert(
    service: ServiceSLOs, slo: SLO, severity: str, conditions: tuple[BurnCondition, ...]
) -> dict[str, Any]:
    sel = selector(service, slo)
    budget = slo.error_budget
    clauses = [
        f"(\n  slo:sli_error:ratio_rate{c.long}{{{sel}}} > {_num(c.burn_rate * budget)}\n"
        f"  and\n  slo:sli_error:ratio_rate{c.short}{{{sel}}} > {_num(c.burn_rate * budget)}\n)"
        for c in conditions
    ]
    speed = "fast" if severity == "page" else "slow"
    annotations = {
        "summary": f"{service.service} {slo.name}: error budget burning {speed}",
        "description": f"{slo.description} Objective {_num(slo.objective)}% over {slo.window}.",
    }
    if slo.alerting.runbook_url:
        annotations["runbook_url"] = slo.alerting.runbook_url
    return {
        "alert": _camel(service.service, slo.name, f"{speed}-burn"),
        "expr": "\nor\n".join(clauses),
        "labels": {**slo_labels(service, slo), "severity": severity},
        "annotations": annotations,
    }


def rule_groups(service: ServiceSLOs) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for slo in service.slos:
        groups += [_sli_group(service, slo), _meta_group(service, slo)]
        alerts = []
        if slo.alerting.page:
            alerts.append(_alert(service, slo, "page", PAGE))
        if slo.alerting.ticket:
            alerts.append(_alert(service, slo, "ticket", TICKET))
        if alerts:
            groups.append({"name": f"slo:{service.service}:{slo.name}:alerts", "rules": alerts})
    return groups
