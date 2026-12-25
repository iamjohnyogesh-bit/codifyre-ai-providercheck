"""Read a provider roster and find what will bite before the claims do."""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import npi as npi_tools

REQUIRED_COLUMNS = ("npi",)
KNOWN_COLUMNS = ("npi", "name", "tin", "taxonomy", "type", "effective_date", "termination_date", "group")
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%m-%d-%Y")

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


class RosterError(ValueError):
    """Raised when the roster file cannot be read."""


def parse_date(value: str) -> dt.date:
    text = (value or "").strip()
    if not text:
        raise ValueError("empty date")
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {text!r}")


def normalise_tin(raw: str) -> str:
    text = (raw or "").strip().lstrip("'")
    return "".join(char for char in text if char.isdigit())


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    field: str
    message: str

    def __post_init__(self) -> None:
        if self.severity not in SEVERITY_ORDER:
            raise ValueError(f"unknown severity {self.severity!r}")


@dataclass
class Provider:
    row_number: int
    npi_raw: str
    npi: str
    name: str
    tin: str
    taxonomy: str
    declared_type: str
    effective: Optional[dt.date]
    termination: Optional[dt.date]
    group: str
    findings: List[Finding] = field(default_factory=list)

    @property
    def errors(self) -> List[Finding]:
        return [item for item in self.findings if item.severity == "error"]

    @property
    def warnings(self) -> List[Finding]:
        return [item for item in self.findings if item.severity == "warning"]

    @property
    def clean(self) -> bool:
        return not self.errors and not self.warnings

    @property
    def label(self) -> str:
        return self.name or self.npi or f"row {self.row_number}"

    @property
    def kind(self) -> Optional[str]:
        return npi_tools.kind_of(self.npi)


@dataclass
class Report:
    providers: List[Provider] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    as_of: dt.date = field(default_factory=dt.date.today)

    def counts(self) -> Dict[str, int]:
        counts = Counter()
        for provider in self.providers:
            for finding in provider.findings:
                counts[finding.severity] += 1
        return dict(counts)

    def providers_with(self, severity: str) -> List[Provider]:
        return [p for p in self.providers if any(f.severity == severity for f in p.findings)]

    def clean_providers(self) -> List[Provider]:
        return [p for p in self.providers if p.clean]

    def by_code(self) -> List[Tuple[str, int]]:
        counts = Counter()
        for provider in self.providers:
            for finding in provider.findings:
                counts[finding.code] += 1
        return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))

    def ready(self) -> bool:
        return not self.providers_with("error")

    def sorted_providers(self) -> List[Provider]:
        return sorted(
            self.providers,
            key=lambda p: (
                0 if p.errors else (1 if p.warnings else 2),
                -len(p.findings),
                p.name or p.npi,
            ),
        )


def read_rows(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise RosterError(f"{path} is empty")
        fields = [name.strip().lower() for name in reader.fieldnames]
        missing = [name for name in REQUIRED_COLUMNS if name not in fields]
        if missing:
            raise RosterError(
                f"{path} is missing column(s): {', '.join(missing)}. "
                f"Needed at least: npi. Useful: {', '.join(KNOWN_COLUMNS)}"
            )
        rows = []
        for raw in reader:
            row = {(key or "").strip().lower(): (value or "") for key, value in raw.items()}
            if not any(value.strip() for value in row.values()):
                continue
            rows.append(row)
        return rows


def _check_dates(provider: Provider, row: Dict[str, str], as_of: dt.date) -> None:
    for column, attribute in (("effective_date", "effective"), ("termination_date", "termination")):
        raw = (row.get(column) or "").strip()
        if not raw:
            continue
        try:
            value = parse_date(raw)
        except ValueError as exc:
            provider.findings.append(Finding("error", "bad_date", column, str(exc)))
            continue
        setattr(provider, attribute, value)

    if provider.effective and provider.effective > as_of:
        provider.findings.append(Finding(
            "warning", "not_yet_active", "effective_date",
            f"effective {provider.effective.isoformat()} is after {as_of.isoformat()}",
        ))
    if provider.termination and provider.termination < as_of:
        provider.findings.append(Finding(
            "error", "terminated", "termination_date",
            f"terminated {provider.termination.isoformat()}, before {as_of.isoformat()}",
        ))
    if provider.effective and provider.termination and provider.termination < provider.effective:
        provider.findings.append(Finding(
            "error", "dates_reversed", "termination_date",
            "termination date is before the effective date",
        ))


def check_row(row: Dict[str, str], row_number: int, as_of: dt.date) -> Provider:
    npi_raw = (row.get("npi") or "").strip()
    result = npi_tools.validate(npi_raw)
    provider = Provider(
        row_number=row_number,
        npi_raw=npi_raw,
        npi=result.value,
        name=(row.get("name") or "").strip(),
        tin=normalise_tin(row.get("tin", "")),
        taxonomy=(row.get("taxonomy") or "").strip(),
        declared_type=(row.get("type") or "").strip().lower(),
        effective=None,
        termination=None,
        group=(row.get("group") or "").strip(),
    )

    if not result.valid:
        message = result.reason
        suggested = npi_tools.fix(npi_raw)
        if suggested:
            message += f" (with a corrected check digit it would be {suggested})"
        provider.findings.append(Finding("error", "bad_npi", "npi", message))

    if not provider.name:
        provider.findings.append(Finding("error", "missing_name", "name", "provider name is missing"))

    if not provider.tin:
        provider.findings.append(Finding("warning", "missing_tin", "tin", "TIN is missing"))
    elif len(provider.tin) != 9:
        provider.findings.append(Finding(
            "error", "bad_tin", "tin", f"TIN has {len(provider.tin)} digits, needs 9",
        ))

    if provider.taxonomy and (len(provider.taxonomy) != 10 or not provider.taxonomy.isalnum()):
        provider.findings.append(Finding(
            "warning", "odd_taxonomy", "taxonomy",
            f"taxonomy {provider.taxonomy!r} is not a 10-character alphanumeric code",
        ))

    if provider.declared_type and provider.declared_type not in (npi_tools.INDIVIDUAL, npi_tools.ORGANISATION):
        provider.findings.append(Finding(
            "warning", "odd_type", "type",
            f"type {provider.declared_type!r} is neither individual nor organisation",
        ))
    elif provider.declared_type and result.valid and result.kind != provider.declared_type:
        provider.findings.append(Finding(
            "error", "type_mismatch", "type",
            f"roster says {provider.declared_type}, the NPI is an {result.kind}",
        ))

    _check_dates(provider, row, as_of)
    return provider


def _check_duplicates(providers: List[Provider]) -> None:
    by_npi: Dict[str, List[Provider]] = {}
    by_tin: Dict[str, List[Provider]] = {}
    for provider in providers:
        if provider.npi:
            by_npi.setdefault(provider.npi, []).append(provider)
        if provider.tin:
            by_tin.setdefault(provider.tin, []).append(provider)

    for value, group in by_npi.items():
        if len(group) < 2:
            continue
        names = {provider.name.casefold() for provider in group if provider.name}
        for provider in group:
            if len(names) > 1:
                provider.findings.append(Finding(
                    "error", "npi_shared_by_different_names", "npi",
                    f"NPI {value} is on {len(group)} rows with different names",
                ))
            else:
                provider.findings.append(Finding(
                    "warning", "duplicate_npi", "npi",
                    f"NPI {value} appears on {len(group)} rows",
                ))

    for value, group in by_tin.items():
        if len(group) < 2:
            continue
        npis = {provider.npi for provider in group if provider.npi}
        names = {provider.name.casefold() for provider in group if provider.name}
        if len(npis) > 1 and len(names) == 1:
            for provider in group:
                provider.findings.append(Finding(
                    "warning", "same_tin_same_name", "tin",
                    f"TIN {value} has {len(npis)} NPIs under one name",
                ))


def build_report(rows: Sequence[Dict[str, str]], as_of: Optional[dt.date] = None) -> Report:
    as_of = as_of or dt.date.today()
    report = Report(as_of=as_of)
    for index, row in enumerate(rows, start=2):
        try:
            report.providers.append(check_row(row, index, as_of))
        except (RosterError, ValueError) as exc:
            report.problems.append(f"row {index}: {exc}")
    _check_duplicates(report.providers)
    return report


def clean_csv(report: Report) -> str:
    """The rows with no errors, ready to load somewhere else."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["npi", "name", "tin", "taxonomy", "type", "effective_date", "termination_date", "group"])
    for provider in report.providers:
        if provider.errors:
            continue
        writer.writerow([
            provider.npi,
            provider.name,
            provider.tin,
            provider.taxonomy,
            provider.declared_type or (provider.kind or ""),
            provider.effective.isoformat() if provider.effective else "",
            provider.termination.isoformat() if provider.termination else "",
            provider.group,
        ])
    return buffer.getvalue()
