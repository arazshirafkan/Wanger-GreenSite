"""Human-readable Markdown rendering of a site report."""

import re
from collections.abc import Iterable, Sequence
from contextvars import ContextVar
from datetime import datetime
from typing import Literal

from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisResult,
    AnalysisRun,
    Currency,
    IndicatorValue,
    UncertaintySource,
    UncertaintyStatement,
)
from wanger_greensite.domain.comparison import FindingCategory
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    MethodErrorBound,
    ResultUncertainty,
    StandardUncertainty,
    UncertaintyNotPropagated,
    UncertaintyNotStated,
    Unit,
    Unknown,
)
from wanger_greensite.reporting import persian
from wanger_greensite.reporting.model import ClimateSeriesSummary, SiteReport

type Language = Literal["en", "fa"]

UNKNOWN_TEXT = "unknown (not supplied)"
# Set only while one report is rendered.
_language: ContextVar[Language] = ContextVar("language", default="en")
_MARKDOWN = re.compile(r"([\\`*_\[\]#|~])")


def escape(text: object) -> str:
    """Neutralize Markdown and HTML in user-supplied text."""
    flat = " ".join(str(text).split())
    safe = _MARKDOWN.sub(r"\\\1", flat.replace("&", "&amp;").replace("<", "&lt;"))
    return persian.apart(safe) if safe and _persian() else safe


def _persian() -> bool:
    return _language.get() == "fa"


def _t(text: str, *values: object) -> str:
    """Return a fixed text of the report in its language."""
    if _persian():
        return persian.label(text, *values)
    return text.format(*values) if values else text


def _heads(*names: str) -> list[str]:
    return [_t(name) for name in names]


def _code(value: object) -> str:
    """Show a code: as it is in English, in words in Persian."""
    text = str(value)
    return (persian.code(text) if _persian() else None) or text


def _said(text: str) -> str:
    """Show a text that GreenSite wrote. Text of a person must use ``escape``."""
    return escape(persian.translate(text) if _persian() else text)


def _ordered(text: str) -> str:
    return persian.ordered(text) if _persian() else text


def _time(value: datetime | None) -> str:
    return _t("unknown") if value is None else _ordered(value.isoformat())


def _user(value: object) -> str:
    return _t(UNKNOWN_TEXT) if value is None else escape(value)


def _number(value: float, *, position: bool = False) -> str:
    if position:
        return f"{value:.6f}"
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.4g}"


def _value(value: IndicatorValue | None, indicator: str = "") -> str:
    if value is None:
        return _t("no result")
    if isinstance(value, Unknown):
        return f"**{_t('unknown')}** ({_code(value.reason)}): {_said(value.explanation)}"
    if isinstance(value, datetime):
        return _ordered(value.isoformat(timespec="minutes"))
    position = indicator.startswith(("extent_", "centroid_"))
    unit = "" if value.unit is Unit.RATIO else f" {value.unit}"
    return _ordered(f"{_number(value.magnitude, position=position)}{unit}")


def _uncertainty(value: ResultUncertainty) -> str:
    if isinstance(value, UncertaintyNotPropagated):
        # Some reasons repeat the words of the heading.
        reason = value.reason.removeprefix("Not propagated: ") if _persian() else value.reason
        return _t("not propagated: {0}", _said(reason))
    if isinstance(value, MethodErrorBound):
        return _t("method error up to {0}", _value(value.half_width))
    if isinstance(value, UncertaintyNotStated):
        return _t("not stated")
    if isinstance(value, StandardUncertainty):
        return _t("standard {0}", _value(value.value))
    if isinstance(value, ExpandedUncertainty):
        return _ordered(f"±{_value(value.half_width)} (k={value.coverage_factor:g})")
    return _t("{0} to {1} ({2})", _value(value.lower), _value(value.upper), _said(value.meaning))


def _synthetic() -> str:
    return f" (**{_t('synthetic')}**)"


def _label(classification: Classification, synthetic: bool) -> str:
    return _code(classification) + (_synthetic() if synthetic else "")


def _ids(ids: Iterable[str]) -> str:
    return ", ".join(f"`{i}`" for i in ids) or _t("none")


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]], empty: str) -> list[str]:
    if not rows:
        return [_t(empty), ""]
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
        "",
    ]


def render_markdown(report: SiteReport, language: Language = "en") -> str:
    token = _language.set(language)
    try:
        return _render(report)
    finally:
        _language.reset(token)


def _render(report: SiteReport) -> str:
    sections = (
        ("Project summary", _project),
        ("Site summary", _site),
        ("Boundary and coordinates", _boundary),
        ("Input inventory", _inputs),
        ("Evidence sources", _evidence),
        ("Data completeness", _completeness),
        ("Analysis methods", _methods),
        ("Results", _results),
        ("Analysis history", _history),
        ("Scenario comparison", _comparison),
        ("Assumptions", _assumptions),
        ("Uncertainty", _uncertainties),
        ("Quality flags", _flags),
        ("Missing information", _missing),
        ("Limitations", _limitations),
        ("Findings and recommendations", _findings),
        ("Professional review", _review),
        ("Decision history", _decisions),
        ("Generation details", _generation),
    )
    lines = ["# " + _t("Site feasibility report: {0}", escape(report.site.name)), ""]
    if report.contains_synthetic_data:
        text = _t("**SYNTHETIC DATA.** This report contains invented data. Do not use it.")
        lines += [f"> {text}", ""]
    text = _t("Decision support for early screening only. Not a survey, design, or approval.")
    lines += [f"> {text}", ""]
    if report.warnings:
        for warning in report.warnings:
            lines += [f"> **{_t('Warning.')}** {_said(warning)}", ""]
    for number, (title, render) in enumerate(sections, start=1):
        lines += [f"## {number}. {_t(title)}", "", *render(report)]
    return "\n".join(lines).rstrip() + "\n"


def _facts(items: Sequence[tuple[str, str]]) -> list[str]:
    return [*(f"- **{_t(name)}:** {text}" for name, text in items), ""]


def _project(r: SiteReport) -> list[str]:
    p = r.project
    return _facts(
        [
            ("Name", escape(p.name)),
            ("Description", _user(p.description)),
            ("Type", escape(_code(p.project_type)) if p.project_type else _user(None)),
            ("Intended use", _user(p.intended_use)),
            ("Country", _user(p.country)),
            ("Region", _user(p.region)),
            ("Status", _code(p.status)),
        ]
    )


def _site(r: SiteReport) -> list[str]:
    s = r.site
    location = f"{s.location.latitude}, {s.location.longitude}" if s.location else None
    return _facts(
        [
            ("Location description", _user(s.location_description)),
            (
                "Stated location (WGS 84 latitude, longitude)",
                _ordered(location) if location else _user(None),
            ),
            ("Location classification", _label(s.location_classification, s.location_synthetic)),
            ("Location evidence", _ids(s.location_evidence_ids)),
            ("Time zone", _user(s.time_zone)),
            ("Status", _code(s.status)),
        ]
    )


def _boundary(r: SiteReport) -> list[str]:
    b = r.boundary
    if b is None:
        return [_t("No boundary is supplied."), ""]
    v = b.verification
    facts = [
        ("Revision", f"{b.revision} (`{b.id}`)"),
        ("CRS", f"{b.crs} ({escape(v.crs_name)})" if b.crs else _t("unknown")),
        ("Geometry check", _code(v.status)),
        ("Classification", _label(b.classification, b.synthetic)),
        ("Evidence", _ids(b.evidence_ids)),
        ("Position uncertainty of each coordinate", _uncertainty(b.position_uncertainty)),
        ("Polygons, vertices", f"{len(b.geometry.polygons)}, {b.geometry.vertex_count}"),
    ]
    if v.measures:
        facts += [
            ("Area", _t("{0} (geodesic)", _value(v.measures.area))),
            ("Perimeter", _t("{0} (geodesic)", _value(v.measures.perimeter))),
        ]
    return _facts(facts)


def _measured_where(c: ClimateSeriesSummary) -> str:
    point, height = c.measurement_point, c.measurement_height
    position = f" ({point.latitude}, {point.longitude})" if point else ""
    return _t(
        "{0}; height {1}",
        f"{escape(c.measurement_location)}{position}",
        _value(height) if height else _t("unknown"),
    )


def _inputs(r: SiteReport) -> list[str]:
    observations = [
        [
            _code(o.observed_property),
            escape(o.statement) if o.value is None else _value(o.value),
            _label(o.classification, o.synthetic),
            _time(o.observed_at),
            _user(o.method),
            _ids(o.evidence_ids),
        ]
        for o in r.observations
    ]
    series = [
        [
            escape(c.name),
            f"{_code(c.variable)}, {_code(c.statistic)} [{c.unit}]",
            _t("{0} to {1}", _time(c.start), _time(c.end)),
            _t("{0}, {1} present", c.sample_count, f"{100 * c.completeness:.1f} %"),
            _measured_where(c),
            _label(c.classification, c.synthetic),
            _ids(c.evidence_ids),
        ]
        for c in r.climate_series
    ]
    imports = [
        [
            _user(i.file_name),
            _code(i.format),
            f"`{i.sha256}`",
            _time(i.created_at),
            _t("{0} rows, {1}", i.rows_read, i.encoding),
            "<br>".join(
                (f"{escape(f.series)}: " if f.series else "") + _said(f.explanation)
                for f in i.findings
            )
            or _t("none"),
        ]
        for i in r.climate_imports
    ]
    parameters = [
        [
            escape(s.name) + (_synthetic() if s.synthetic else ""),
            _code(p.name),
            _value(p.value),
            _uncertainty(p.uncertainty),
            escape(p.reason),
        ]
        for s in r.scenarios
        for p in s.parameters
    ]
    return [
        "### " + _t("Observations"),
        "",
        *_table(
            _heads("Property", "Value", "Classification", "Time", "Method", "Evidence"),
            observations,
            "None supplied.",
        ),
        "### " + _t("Climate series"),
        "",
        *_table(
            _heads(
                "Name", "Variable", "Period", "Samples", "Location", "Classification", "Evidence"
            ),
            series,
            "None supplied.",
        ),
        "### " + _t("Imported climate files"),
        "",
        *_table(
            _heads("File", "Format", "SHA-256", "Time", "Read", "Findings"),
            imports,
            "None imported.",
        ),
        "### " + _t("Scenario parameters (all assumed)"),
        "",
        *_table(
            _heads("Scenario", "Parameter", "Value", "Uncertainty", "Reason"),
            parameters,
            "None supplied.",
        ),
    ]


def _evidence(r: SiteReport) -> list[str]:
    rows = [
        [
            f"`{e.id}`",
            escape(e.source_name) + (_synthetic() if e.synthetic else ""),
            _code(e.evidence_type),
            _user(e.provider),
            _user(e.reference),
            _user(e.license.terms if e.license else None),
            _user(e.license.attribution if e.license else None),
            _time(e.retrieved_at),
            _code(e.confidence),
            _t("supersedes {0}", f"`{e.supersedes_id}`") if e.supersedes_id else "",
        ]
        for e in r.evidence
    ]
    headers = _heads("Id", "Source", "Type", "Provider", "Reference", "License", "Attribution")
    return _table(
        [*headers, *_heads("Retrieved", "Confidence", "Note")], rows, "No evidence is recorded."
    )


def _completeness(r: SiteReport) -> list[str]:
    a = r.data_assessment
    rows = [
        [
            escape(_code(i.name)),
            _t("required") if i.required else _t("optional"),
            _code(i.state),
            _said(i.explanation),
            escape(", ".join(map(_code, i.needed_for))) or _t("none"),
        ]
        for i in a.items
    ]
    return [
        _t(
            "{0} of {1} required items are present and adequately described. This is a count, "
            "not a quality score.",
            a.required_present,
            a.required_total,
        ),
        "",
        *_table(_heads("Item", "Need", "State", "Explanation", "Needed for"), rows, "None."),
    ]


def _used_methods(r: SiteReport) -> set[str]:
    return {e.method_id for run in r.runs for e in run.executions}


def _plain(text: str) -> str:
    """Show a constant text of the program, which needs no escaping."""
    return persian.translate(text) if _persian() else text


def _checks(method: AnalysisMethod) -> str:
    return f"{_code(method.validation_status)}: {_plain(method.validation_note)}"


def _methods(r: SiteReport) -> list[str]:
    used = _used_methods(r)
    methods = [m for m in r.methods if m.id in used]
    rows = [[m.id, m.version, _said(m.description), _checks(m)] for m in methods]
    table = _table(
        _heads("Method", "Version", "Description", "Checks"), rows, "No analysis has been run."
    )
    if not methods:
        return table
    sources = [
        [m.id, *(_code(s.treatment) for s in sorted(m.uncertainty_budget, key=_source))]
        for m in methods
    ]
    names = [_code(s) for s in UncertaintySource]
    return [
        *table,
        _t("What each method does about the sources of uncertainty:"),
        "",
        *_table([*_heads("Method"), *names], sources, ""),
    ]


def _source(statement: UncertaintyStatement) -> int:
    return list(UncertaintySource).index(statement.source)


def _run_label(r: SiteReport, run: AnalysisRun) -> str:
    names = {s.id: s.name for s in r.scenarios}
    if run.scenario_id is None:
        return _t("Site")
    return _t("Scenario: {0}", escape(names.get(run.scenario_id, run.scenario_id)))


def _basis(result: AnalysisResult) -> str:
    return "; ".join(_said(i.description) for i in result.inputs)


def _results(r: SiteReport) -> list[str]:
    if not r.runs:
        return [_t("No analysis has been run."), ""]
    series = {c.id: c.name for c in r.climate_series}
    states = {h.execution_id: h for h in r.analysis_history}
    lines = [
        _t(
            "Values are rounded for reading. The JSON report has the unrounded values. Outdated "
            "and superseded results are listed in the next section only."
        ),
        "",
    ]
    for run in r.runs:
        current = [e for e in run.executions if states[e.id].currency is Currency.CURRENT]
        rows = [
            [
                _code(result.indicator)
                + (f" ({escape(series[result.subject])})" if result.subject in series else ""),
                _value(result.value, result.indicator),
                _uncertainty(result.uncertainty),
                _label(result.classification, result.synthetic),
                f"{result.method_id} {result.method_version}",
                _basis(result),
                _ids(result.evidence_ids),
            ]
            for execution in current
            for result in execution.results
        ]
        headers = _heads("Indicator", "Value", "Uncertainty", "Classification", "Method", "Inputs")
        lines += [
            f"### {_run_label(r, run)}",
            "",
            _t(
                "Run {0} at {1}, status {2}.",
                f"`{run.id}`",
                _time(run.executed_at),
                f"**{_code(run.status)}**",
            ),
            "",
            *_table([*headers, *_heads("Evidence")], rows, "No current results."),
        ]
        for execution in run.executions:
            lines += [
                f"- {_code(execution.method_id)}: **{_code(execution.status)}**. "
                f"{_said(b.explanation)}"
                for b in execution.blockers
            ]
        lines.append("")
    return lines


def _history(r: SiteReport) -> list[str]:
    names = {s.id: s.name for s in r.scenarios}
    rows = [
        [
            _time(h.executed_at),
            escape(names.get(h.scenario_id, h.scenario_id)) if h.scenario_id else _t("Site"),
            escape(f"{h.method_id} {h.method_version or ''}"),
            "; ".join(map(_said, h.parameters)) or _t("none"),
            _code(h.status),
            _code(h.currency),
            _said(" ".join(h.reasons)),
        ]
        for h in r.analysis_history
    ]
    headers = _heads("Time", "Subject", "Method", "Parameters", "Status", "Validity", "Reason")
    return _table(headers, rows, "No analysis has been run.")


def _comparison(r: SiteReport) -> list[str]:
    c = r.comparison
    if c is None:
        return [_t("Fewer than two scenarios have been analysed."), ""]
    rows = []
    for row in c.rows:
        cells = []
        for cell in row.cells:
            text = _value(cell.value, row.indicator)
            if cell.synthetic:
                text += f" **{_t('synthetic')}**"
            if cell.difference_from_baseline is not None:
                d = cell.difference_from_baseline
                text += " (" + _ordered(f"{'+' if d.magnitude >= 0 else ''}{_value(d)}") + ")"
            cells.append(text)
        question = f" ({'; '.join(map(_said, row.parameters))})" if row.parameters else ""
        rows.append(
            [
                _code(row.indicator) + question,
                *cells,
                _code(row.comparability),
                _said(row.explanation),
            ]
        )
    return [
        _t(
            "Differences are relative to the first scenario, {0}. The scenarios are not ranked.",
            escape(c.scenarios[0].scenario_name),
        ),
        "",
        *_table(
            [
                *_heads("Indicator"),
                *(escape(s.scenario_name) for s in c.scenarios),
                *_heads("State", "Reason"),
            ],
            rows,
            "No results to compare.",
        ),
        *(f"- {_said(note)}" for note in c.notes),
        "",
    ]


def _assumptions(r: SiteReport) -> list[str]:
    rows = [
        [
            escape(a.description) + (_synthetic() if a.synthetic else ""),
            _value(a.value) if a.value else _t("none"),
            escape(a.reason),
            escape(a.origin),
            _code(a.impact),
            _code(a.confidence),
            _code(a.review_status),
        ]
        for a in r.assumptions
    ]
    headers = _heads("Assumption", "Value", "Reason", "Origin", "Impact", "Confidence", "Review")
    return _table(headers, rows, "None recorded, except the scenario parameters in section 4.")


def _uncertainties(r: SiteReport) -> list[str]:
    rows = [
        [_code(o.observed_property), _value(o.value), _uncertainty(o.uncertainty)]
        for o in r.observations
        if o.value is not None
    ]
    return [
        _t(
            "Section 8 states the uncertainty of each result. *Not propagated* does not mean "
            "exact. A method error compares the method with a reference and leaves out the input "
            "uncertainty."
        ),
        "",
        *_table(_heads("Observation", "Value", "Uncertainty"), rows, "No quantified observations."),
    ]


def _flags(r: SiteReport) -> list[str]:
    affected: dict[tuple[str, str], list[str]] = {}
    for run in r.runs:
        for result in run.results:
            for flag in result.flags:
                key = (str(flag.code), flag.explanation)
                affected.setdefault(key, []).append(result.indicator)
    if r.boundary:
        for flag in r.boundary.verification.flags:
            affected.setdefault((str(flag.code), flag.explanation), []).append("site_boundary")
    rows = [
        [_code(code), _said(text), ", ".join(map(_code, dict.fromkeys(names)))]
        for (code, text), names in affected.items()
    ]
    return _table(_heads("Flag", "Explanation", "Affects"), rows, "None.")


def _by_category(r: SiteReport, *categories: FindingCategory) -> list[str]:
    rows = [
        [
            _code(f.category),
            _said(f.statement) + (_synthetic() if f.depends_on_synthetic_data else ""),
            f"{_code(f.kind)}, {_code(f.strength)}",
            _said(f.rationale),
            _ids(f.basis),
            _said(" ".join(f.unknowns)) or _t("none stated"),
            _said(" ".join(f.invalidated_by)) or _t("none stated"),
            _said(" ".join(f.would_improve)) or _t("none stated"),
        ]
        for f in r.decision_support.findings
        if f.category in categories
    ]
    headers = _heads("Category", "Statement", "Kind and support", "Why", "Basis", "Unknown")
    return _table([*headers, *_heads("Invalidated by", "Would help")], rows, "None.")


def _missing(r: SiteReport) -> list[str]:
    return [
        *_by_category(r, FindingCategory.MISSING_INFORMATION),
        _t("GreenSite does not support these analyses:"),
        "",
        *(f"- {_code(u.id)}: {_plain(u.reason)}" for u in r.unsupported_analyses),
        "",
    ]


def _limitations(r: SiteReport) -> list[str]:
    used = _used_methods(r)
    return [
        *(f"- {_plain(text)}" for text in r.limitations),
        *(
            f"- {_code(m.name)}: {_plain(text)}"
            for m in r.methods
            if m.id in used
            for text in m.limitations
        ),
        "",
    ]


def _findings(r: SiteReport) -> list[str]:
    return _by_category(
        r,
        FindingCategory.OPPORTUNITY,
        FindingCategory.INDICATION,
        FindingCategory.TRADE_OFF,
        FindingCategory.CONSTRAINT,
        FindingCategory.CONFLICTING_EVIDENCE,
        FindingCategory.CRITICAL_ASSUMPTION,
        FindingCategory.NEXT_ANALYSIS,
    )


def _review(r: SiteReport) -> list[str]:
    return _by_category(r, FindingCategory.PROFESSIONAL_REVIEW)


def _decisions(r: SiteReport) -> list[str]:
    rows = [
        [
            _time(d.created_at),
            escape(d.decision),
            escape(d.rationale),
            escape(d.decided_by_role),
            _ids([*d.analysis_run_ids, *d.evidence_ids]),
        ]
        for d in r.decisions
    ]
    return _table(
        _heads("Time", "Decision", "Rationale", "Role", "Based on"), rows, "None recorded."
    )


def _generation(r: SiteReport) -> list[str]:
    return _facts(
        [
            ("Generated", _time(r.generated_at)),
            ("Report schema", r.schema_version),
        ]
    )[:-1] + [*(f"- **{s.name}:** {s.version}" for s in r.software), ""]
