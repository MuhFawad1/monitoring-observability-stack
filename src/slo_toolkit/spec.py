"""SLO specification: one YAML file per service (see slos/)."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

_WINDOW = re.compile(r"^\d+[mhd]$")
_METRIC = r"^[a-zA-Z_:][a-zA-Z0-9_:]*$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RatioSLI(_Strict):
    """Error ratio = errors / total. Write ``{{window}}`` where the range goes:
    ``sum(rate(http_requests_total{code=~"5.."}[{{window}}]))``."""

    errors: str
    total: str

    @field_validator("errors", "total")
    @classmethod
    def _needs_window(cls, value: str) -> str:
        if "{{window}}" not in value:
            raise ValueError(
                "query must use {{window}} as its range, e.g. rate(metric[{{window}}])"
            )
        return value.strip()


class LatencySLI(_Strict):
    """Good events are requests faster than ``threshold`` seconds, read from a classic
    Prometheus histogram. ``threshold`` must be one of the histogram's bucket bounds."""

    histogram: str = Field(pattern=_METRIC)  # metric name without _bucket / _count
    threshold: float = Field(gt=0)
    selector: str = ""  # extra matchers, e.g. job="llm-gateway"

    @property
    def le(self) -> str:
        """Bucket label as Prometheus 3 stores it (normalised float: 8 -> "8.0")."""
        return repr(float(self.threshold))


class SLI(_Strict):
    ratio: RatioSLI | None = None
    latency: LatencySLI | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> SLI:
        if (self.ratio is None) == (self.latency is None):
            raise ValueError("set exactly one of ratio or latency")
        return self


class Alerting(_Strict):
    page: bool = True
    ticket: bool = True
    runbook_url: str | None = None


class SLO(_Strict):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    description: str
    objective: float = Field(gt=0, lt=100, description="Target percentage, e.g. 99.9")
    window: str = "30d"
    sli: SLI
    alerting: Alerting = Field(default_factory=Alerting)

    @field_validator("window")
    @classmethod
    def _window(cls, value: str) -> str:
        if not _WINDOW.match(value):
            raise ValueError("window must look like 28d, 30d or 7d")
        return value

    @property
    def error_budget(self) -> float:
        """Allowed error ratio, e.g. 0.001 for a 99.9% objective."""
        return round(1 - self.objective / 100, 12)


class ServiceSLOs(_Strict):
    service: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    owner: str
    description: str = ""
    slos: list[SLO] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_names(self) -> ServiceSLOs:
        names = [s.name for s in self.slos]
        if duplicates := sorted({n for n in names if names.count(n) > 1}):
            raise ValueError(f"duplicate SLO names: {duplicates}")
        return self


class SpecError(ValueError):
    """A spec file is missing or invalid."""


def load(path: Path) -> ServiceSLOs:
    try:
        return ServiceSLOs.model_validate(yaml.safe_load(path.read_text()))
    except (OSError, yaml.YAMLError) as exc:
        raise SpecError(f"{path}: {exc}") from exc
    except ValidationError as exc:
        problems = "\n".join(
            f"  {'.'.join(map(str, e['loc'])) or '<root>'}: {e['msg']}" for e in exc.errors()
        )
        raise SpecError(f"{path}:\n{problems}") from exc


def load_all(paths: list[Path]) -> list[ServiceSLOs]:
    files: list[Path] = []
    for path in paths:
        files += sorted(path.glob("*.y*ml")) if path.is_dir() else [path]
    specs = [load(f) for f in files]
    services = [s.service for s in specs]
    if duplicates := sorted({s for s in services if services.count(s) > 1}):
        raise SpecError(f"services defined twice: {duplicates}")
    return specs
