from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from slo_toolkit.cli import app, render
from slo_toolkit.dashboards import dashboard
from slo_toolkit.rules import SLI_WINDOWS, error_ratio_expr, rule_groups
from slo_toolkit.spec import ServiceSLOs, SpecError, load, load_all

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "slos"
runner = CliRunner()


def service(**slo_overrides: object) -> ServiceSLOs:
    slo = {
        "name": "availability",
        "description": "Requests that succeed.",
        "objective": 99.9,
        "sli": {
            "ratio": {"errors": "sum(rate(e[{{window}}]))", "total": "sum(rate(t[{{window}}]))"}
        },
    } | slo_overrides
    return ServiceSLOs.model_validate({"service": "checkout", "owner": "payments", "slos": [slo]})


def rules_by_name(svc: ServiceSLOs) -> dict[str, dict[str, object]]:
    return {
        rule.get("alert", rule.get("record")): rule  # type: ignore[misc]
        for group in rule_groups(svc)
        for rule in group["rules"]
    }


def test_example_specs_load() -> None:
    specs = load_all([SPECS])
    assert [s.service for s in specs] == ["credit-default-scoring", "llm-gateway"]
    gateway = specs[1]
    assert gateway.slos[0].error_budget == pytest.approx(0.005)
    assert gateway.slos[1].sli.latency is not None
    assert gateway.slos[1].sli.latency.le == "8.0"  # Prometheus 3 normalised bucket label


@pytest.mark.parametrize(
    ("override", "message"),
    [
        (
            {"sli": {"ratio": {"errors": "sum(rate(e[5m]))", "total": "sum(rate(t[{{window}}]))"}}},
            "{{window}}",
        ),
        ({"sli": {}}, "exactly one of ratio or latency"),
        ({"objective": 100}, "less than 100"),
        ({"window": "1month"}, "window must look like"),
        ({"name": "Has Spaces"}, "should match pattern"),
    ],
)
def test_spec_validation(override: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        service(**override)


def test_duplicate_names_and_services(tmp_path: Path) -> None:
    data = {
        "service": "a",
        "owner": "o",
        "slos": [service().slos[0].model_dump(), service().slos[0].model_dump()],
    }
    with pytest.raises(ValueError, match="duplicate SLO names"):
        ServiceSLOs.model_validate(data)
    one = {"service": "dup", "owner": "o", "slos": [service().slos[0].model_dump()]}
    (tmp_path / "a.yaml").write_text(yaml.safe_dump(one))
    (tmp_path / "b.yaml").write_text(yaml.safe_dump(one))
    with pytest.raises(SpecError, match="defined twice"):
        load_all([tmp_path])
    (tmp_path / "bad.yml").write_text("service: x\n")
    with pytest.raises(SpecError, match="owner"):
        load(tmp_path / "bad.yml")


def test_recording_rules_cover_every_window() -> None:
    rules = rules_by_name(service())
    for window in (*SLI_WINDOWS, "30d"):
        assert f"slo:sli_error:ratio_rate{window}" in rules
    assert rules["slo:error_budget:ratio"]["expr"] == "vector(0.001)"
    assert rules["slo:objective:ratio"]["expr"] == "vector(0.999)"
    assert "sum_over_time(slo:sli_error:ratio_rate5m" in str(
        rules["slo:sli_error:ratio_rate30d"]["expr"]
    )


def test_burn_rate_thresholds_follow_the_sre_workbook() -> None:
    rules = rules_by_name(service())
    page = str(rules["CheckoutAvailabilityFastBurn"]["expr"])
    ticket = str(rules["CheckoutAvailabilitySlowBurn"]["expr"])
    # budget 0.001: page at 14.4x (1h/5m) and 6x (6h/30m); ticket at 3x (1d/2h) and 1x (3d/6h)
    assert "ratio_rate1h{" in page
    assert "> 0.0144" in page
    assert "ratio_rate6h{" in page
    assert "> 0.006" in page
    assert "ratio_rate1d{" in ticket
    assert "> 0.003" in ticket
    assert "ratio_rate3d{" in ticket
    assert "> 0.001" in ticket
    assert rules["CheckoutAvailabilityFastBurn"]["labels"] == {
        "slo_service": "checkout",
        "slo_name": "availability",
        "severity": "page",
    }


def test_alerting_can_be_disabled_and_runbooks_attached() -> None:
    quiet = rules_by_name(service(alerting={"page": False, "runbook_url": "https://runbooks/x"}))
    assert "CheckoutAvailabilityFastBurn" not in quiet
    annotations = quiet["CheckoutAvailabilitySlowBurn"]["annotations"]
    assert annotations["runbook_url"] == "https://runbooks/x"  # type: ignore[index]
    silent = service(alerting={"page": False, "ticket": False})
    assert all(not g["name"].endswith(":alerts") for g in rule_groups(silent))


def test_missing_error_series_counts_as_zero() -> None:
    expr = error_ratio_expr(service().slos[0], "5m")
    assert "or vector(0)" in expr
    assert expr.index("or vector(0)") < expr.index("/")  # only the numerator defaults to 0


def test_latency_sli_uses_histogram_buckets() -> None:
    slo = service(
        sli={
            "latency": {
                "histogram": "http_request_duration_seconds",
                "threshold": 0.25,
                "selector": 'job="api"',
            }
        }
    ).slos[0]
    expr = error_ratio_expr(slo, "5m")
    assert 'http_request_duration_seconds_bucket{job="api",le="0.25"}[5m]' in expr
    assert 'http_request_duration_seconds_count{job="api"}[5m]' in expr
    assert expr.startswith("1 - (")


def test_dashboard_has_a_row_and_three_panels_per_slo() -> None:
    specs = load_all([SPECS])
    board = dashboard(specs[1])
    assert board["uid"] == "slo-llm-gateway"
    kinds = [p["type"] for p in board["panels"]]
    assert kinds == ["row", "stat", "stat", "timeseries"] * 2
    assert len({p["id"] for p in board["panels"]}) == len(board["panels"])
    burn = board["panels"][3]
    assert (
        burn["targets"][0]["expr"]
        == 'slo:burn_rate:ratio_rate5m{slo_service="llm-gateway",slo_name="availability"}'
    )
    assert board["templating"]["list"][0]["type"] == "datasource"


def test_committed_generated_files_are_up_to_date() -> None:
    """generated/ must be exactly what the specs produce (CI regenerates and diffs too)."""
    for spec in load_all([SPECS]):
        for relative, content in render(spec).items():
            assert (ROOT / "generated" / relative).read_text() == content, relative


def test_cli_generate_check_and_validate(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert runner.invoke(app, ["validate", str(SPECS)]).exit_code == 0
    first = runner.invoke(app, ["generate", str(SPECS), "--out", str(out)])
    assert first.exit_code == 0, first.output
    assert (out / "prometheus" / "llm-gateway.rules.yml").exists()
    json.loads((out / "grafana" / "llm-gateway.json").read_text())
    assert runner.invoke(app, ["generate", str(SPECS), "--out", str(out), "--check"]).exit_code == 0
    (out / "grafana" / "llm-gateway.json").write_text("{}")
    stale = runner.invoke(app, ["generate", str(SPECS), "--out", str(out), "--check"])
    assert stale.exit_code == 1
    assert "out of date" in stale.output
    broken = tmp_path / "broken.yaml"
    broken.write_text("service: x\nowner: y\nslos: []\n")
    assert runner.invoke(app, ["validate", str(broken)]).exit_code == 2
