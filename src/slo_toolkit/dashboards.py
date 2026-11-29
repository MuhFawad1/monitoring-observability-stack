"""Grafana dashboard per service: one row per SLO with SLI, budget and burn-rate panels."""

from __future__ import annotations

from typing import Any

from slo_toolkit.rules import PAGE, _num, selector
from slo_toolkit.spec import SLO, ServiceSLOs

_DATASOURCE = {"type": "prometheus", "uid": "${datasource}"}


def _target(expr: str, legend: str = "") -> dict[str, Any]:
    return {"refId": legend or "A", "expr": expr, "legendFormat": legend, "datasource": _DATASOURCE}


def _stat(
    title: str, expr: str, x: int, y: int, thresholds: list[dict[str, Any]], description: str
) -> dict[str, Any]:
    return {
        "type": "stat",
        "title": title,
        "description": description,
        "datasource": _DATASOURCE,
        "gridPos": {"h": 6, "w": 6, "x": x, "y": y},
        "targets": [_target(expr)],
        "fieldConfig": {
            "defaults": {
                "unit": "percentunit",
                "decimals": 3,
                "thresholds": {"mode": "absolute", "steps": thresholds},
            }
        },
        "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "background"},
    }


def _panels(service: ServiceSLOs, slo: SLO, y: int) -> list[dict[str, Any]]:
    sel = selector(service, slo)
    objective = slo.objective / 100
    fast = PAGE[0].burn_rate
    return [
        {
            "type": "row",
            "title": f"{slo.name}: {_num(slo.objective)}% over {slo.window}",
            "collapsed": False,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
            "panels": [],
        },
        _stat(
            f"SLI ({slo.window})",
            f"1 - slo:sli_error:ratio_rate{slo.window}{{{sel}}}",
            0,
            y + 1,
            [{"color": "red", "value": None}, {"color": "green", "value": objective}],
            slo.description,
        ),
        _stat(
            "Error budget remaining",
            f"slo:error_budget_remaining:ratio{{{sel}}}",
            6,
            y + 1,
            [
                {"color": "red", "value": None},
                {"color": "orange", "value": 0},
                {"color": "green", "value": 0.25},
            ],
            "Share of this period's error budget still unspent. Below zero, the SLO is missed.",
        ),
        {
            "type": "timeseries",
            "title": "Burn rate",
            "description": f"1 = spending the budget exactly over {slo.window}. "
            f"Paging threshold is {_num(fast)} (2% of the budget in one hour).",
            "datasource": _DATASOURCE,
            "gridPos": {"h": 6, "w": 12, "x": 12, "y": y + 1},
            "targets": [
                _target(f"slo:burn_rate:ratio_rate5m{{{sel}}}", "5m"),
                _target(f"slo:burn_rate:ratio_rate1h{{{sel}}}", "1h"),
                _target(f"slo:burn_rate:ratio_rate6h{{{sel}}}", "6h"),
            ],
            "fieldConfig": {
                "defaults": {
                    "unit": "none",
                    "custom": {"thresholdsStyle": {"mode": "line"}},
                    "thresholds": {
                        "mode": "absolute",
                        "steps": [
                            {"color": "green", "value": None},
                            {"color": "orange", "value": 1},
                            {"color": "red", "value": fast},
                        ],
                    },
                }
            },
        },
    ]


def dashboard(service: ServiceSLOs) -> dict[str, Any]:
    panels: list[dict[str, Any]] = []
    y = 0
    for slo in service.slos:
        panels += _panels(service, slo, y)
        y += 7
    for index, panel in enumerate(panels, start=1):
        panel["id"] = index
    return {
        "uid": f"slo-{service.service}"[:40],
        "title": f"SLOs: {service.service}",
        "description": service.description
        or f"Service level objectives for {service.service}, owned by {service.owner}.",
        "tags": ["slo", service.service],
        "schemaVersion": 39,
        "time": {"from": "now-6h", "to": "now"},
        "refresh": "30s",
        "templating": {
            "list": [
                {
                    "name": "datasource",
                    "type": "datasource",
                    "query": "prometheus",
                    "label": "Prometheus",
                }
            ]
        },
        "panels": panels,
    }
