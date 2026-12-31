"""Human-readable Markdown rendering of a site report."""

import re
from collections.abc import Iterable, Sequence
from datetime import datetime

from wanger_greensite.domain.analysis import (
    AnalysisResult,
    AnalysisRun,
    Currency,
    IndicatorValue,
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
from wanger_greensite.reporting.model import ClimateSeriesSummary, SiteReport

UNKNOWN_TEXT = "unknown (not supplied)"
_MARKDOWN = re.compile(r"([\\`*_\[\]#|~])")


def escape(text: object) -> str:
    """Neutralize Markdown and HTML in user-supplied text."""
    flat = " ".join(str(text).split())
    return _MARKDOWN.sub(r"\\\1", flat.replace("&", "&amp;").replace("<", "&lt;"))


def _user(value: object) -> str:
    return UNKNOWN_TEXT if value is None else escape(value)


def _number(value: float, *, position: bool = False) -> str:
    if position:
        return f"{value:.6f}"
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.4g}"


def _value(value: IndicatorValue | None, indicator: str = "") -> str:
    if value is None:
        return "no result"
    if isinstance(value, Unknown):
        return f"**unknown** ({value.reason}): {escape(value.explanation)}"
    if isinstance(value, datetime):
        return value.isoformat(timespec="minutes")
    position = indicator.startswith(("extent_", "centroid_"))
    unit = "" if value.unit is Unit.RATIO else f" {value.unit}"
    return f"{_number(value.magnitude, position=position)}{unit}"


def _uncertainty(value: ResultUncertainty) -> str:
    if isinstance(value, UncertaintyNotPropagated):
        return f"not propagated: {escape(value.reason)}"
    if isinstance(value, MethodErrorBound):
        return f"method error up to {_value(value.half_width)}"
    if isinstance(value, UncertaintyNotStated):
        return "not stated"
    if isinstance(value, StandardUncertainty):
        return f"standard {_value(value.value)}"
    if isinstance(value, ExpandedUncertainty):
        return f"±{_value(value.half_width)} (k={value.coverage_factor:g})"
    return f"{_value(value.lower)} to {_value(value.upper)} ({escape(value.meaning)})"


def _ids(ids: Iterable[str]) -> str:
    return ", ".join(f"`{i}`" for i in ids) or "none"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]], empty: str) -> list[str]:
    if not rows:
        return [empty, ""]
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
        "",
    ]


def render_markdown(report: SiteReport) -> str:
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
    lines = [f"# Site feasibility report: {escape(report.site.name)}", ""]
    if report.contains_synthetic_data:
        lines += ["> **SYNTHETIC DATA.** This report contains invented data. Do not use it.", ""]
    lines += [
        "> Decision support for early screening only. Not a survey, design, or approval.",
        "",
    ]
    if report.warnings:
        for warning in report.warnings:
            lines += [f"> **Warning.** {escape(warning)}", ""]
    for number, (title, render) in enumerate(sections, start=1):
        lines += [f"## {number}. {title}", "", *render(report)]
    return "\n".join(lines).rstrip() + "\n"


def _facts(items: Sequence[tuple[str, str]]) -> list[str]:
    return [*(f"- **{name}:** {text}" for name, text in items), ""]


def _project(r: SiteReport) -> list[str]:
    p = r.project
    return _facts(
        [
            ("Name", escape(p.name)),
            ("Description", _user(p.description)),
            ("Type", _user(p.project_type)),
            ("Intended use", _user(p.intended_use)),
            ("Country", _user(p.country)),
            ("Region", _user(p.region)),
            ("Status", str(p.status)),
        ]
    )


def _site(r: SiteReport) -> list[str]:
    s = r.site
    location = f"{s.location.latitude}, {s.location.longitude}" if s.location else None
    return _facts(
        [
            ("Location description", _user(s.location_description)),
            ("Stated location (WGS 84 latitude, longitude)", location or UNKNOWN_TEXT),
            ("Location classification", str(s.location_classification)),
            ("Location evidence", _ids(s.location_evidence_ids)),
            ("Time zone", _user(s.time_zone)),
            ("Status", str(s.status)),
        ]
    )


def _boundary(r: SiteReport) -> list[str]:
    b = r.boundary
    if b is None:
        return ["No boundary is supplied.", ""]
    v = b.verification
    facts = [
        ("Revision", f"{b.revision} (`{b.id}`)"),
        ("CRS", f"{b.crs} ({escape(v.crs_name)})" if b.crs else "unknown"),
        ("Geometry check", str(v.status)),
        ("Classification", str(b.classification)),
        ("Evidence", _ids(b.evidence_ids)),
        ("Position uncertainty of each coordinate", _uncertainty(b.position_uncertainty)),
        ("Polygons, vertices", f"{len(b.geometry.polygons)}, {b.geometry.vertex_count}"),
    ]
    if v.measures:
        facts += [
            ("Area", f"{_value(v.measures.area)} (geodesic)"),
            ("Perimeter", f"{_value(v.measures.perimeter)} (geodesic)"),
        ]
    return _facts(facts)


def _measured_where(c: ClimateSeriesSummary) -> str:
    point, height = c.measurement_point, c.measurement_height
    position = f" ({point.latitude}, {point.longitude})" if point else ""
    return (
        f"{escape(c.measurement_location)}{position}; "
        f"height {_value(height) if height else 'unknown'}"
    )


def _inputs(r: SiteReport) -> list[str]:
    observations = [
        [
            str(o.observed_property),
            escape(o.statement) if o.value is None else _value(o.value),
            str(o.classification),
            o.observed_at.isoformat() if o.observed_at else "unknown",
            _user(o.method),
            _ids(o.evidence_ids),
        ]
        for o in r.observations
    ]
    series = [
        [
            escape(c.name),
            f"{c.variable}, {c.statistic} [{c.unit}]",
            f"{c.start.isoformat()} to {c.end.isoformat()}",
            f"{c.sample_count}, {100 * c.completeness:.1f} % present",
            _measured_where(c),
            str(c.classification),
            _ids(c.evidence_ids),
        ]
        for c in r.climate_series
    ]
    parameters = [
        [
            escape(s.name) + (" (**synthetic**)" if s.synthetic else ""),
            str(p.name),
            _value(p.value),
            _uncertainty(p.uncertainty),
            escape(p.reason),
        ]
        for s in r.scenarios
        for p in s.parameters
    ]
    return [
        "### Observations",
        "",
        *_table(
            ["Property", "Value", "Classification", "Time", "Method", "Evidence"],
            observations,
            "None supplied.",
        ),
        "### Climate series",
        "",
        *_table(
            ["Name", "Variable", "Period", "Samples", "Location", "Classification", "Evidence"],
            series,
            "None supplied.",
        ),
        "### Scenario parameters (all assumed)",
        "",
        *_table(
            ["Scenario", "Parameter", "Value", "Uncertainty", "Reason"],
            parameters,
            "None supplied.",
        ),
    ]


def _evidence(r: SiteReport) -> list[str]:
    rows = [
        [
            f"`{e.id}`",
            escape(e.source_name) + (" (**synthetic**)" if e.synthetic else ""),
            str(e.evidence_type),
            _user(e.provider),
            _user(e.reference),
            _user(e.license.terms if e.license else None),
            _user(e.license.attribution if e.license else None),
            e.retrieved_at.isoformat() if e.retrieved_at else "unknown",
            str(e.confidence),
            f"supersedes `{e.supersedes_id}`" if e.supersedes_id else "",
        ]
        for e in r.evidence
    ]
    headers = ["Id", "Source", "Type", "Provider", "Reference", "License", "Attribution"]
    return _table([*headers, "Retrieved", "Confidence", "Note"], rows, "No evidence is recorded.")


def _completeness(r: SiteReport) -> list[str]:
    a = r.data_assessment
    rows = [
        [
            escape(i.name),
            "required" if i.required else "optional",
            str(i.state),
            escape(i.explanation),
            escape(", ".join(i.needed_for)) or "none",
        ]
        for i in a.items
    ]
    return [
        f"{a.required_present} of {a.required_total} required items are present and adequately "
        "described. This is a count, not a quality score.",
        "",
        *_table(["Item", "Need", "State", "Explanation", "Needed for"], rows, "None."),
    ]


def _used_methods(r: SiteReport) -> set[str]:
    return {e.method_id for run in r.runs for e in run.executions}


def _methods(r: SiteReport) -> list[str]:
    used = _used_methods(r)
    rows = [
        [m.id, m.version, escape(m.description), f"{m.validation_status}: {m.validation_note}"]
        for m in r.methods
        if m.id in used
    ]
    return _table(["Method", "Version", "Description", "Checks"], rows, "No analysis has been run.")


def _run_label(r: SiteReport, run: AnalysisRun) -> str:
    names = {s.id: s.name for s in r.scenarios}
    if run.scenario_id is None:
        return "Site"
    return f"Scenario: {escape(names.get(run.scenario_id, run.scenario_id))}"


def _basis(result: AnalysisResult) -> str:
    return "; ".join(f"{escape(i.description)}" for i in result.inputs)


def _results(r: SiteReport) -> list[str]:
    if not r.runs:
        return ["No analysis has been run.", ""]
    series = {c.id: c.name for c in r.climate_series}
    states = {h.execution_id: h for h in r.analysis_history}
    lines = [
        "Values are rounded for reading. The JSON report has the unrounded values. Outdated and "
        "superseded results are listed in the next section only.",
        "",
    ]
    for run in r.runs:
        current = [e for e in run.executions if states[e.id].currency is Currency.CURRENT]
        rows = [
            [
                result.indicator
                + (f" ({escape(series[result.subject])})" if result.subject in series else ""),
                _value(result.value, result.indicator),
                _uncertainty(result.uncertainty),
                str(result.classification),
                f"{result.method_id} {result.method_version}",
                _basis(result),
                _ids(result.evidence_ids),
            ]
            for execution in current
            for result in execution.results
        ]
        headers = ["Indicator", "Value", "Uncertainty", "Classification", "Method", "Inputs"]
        lines += [
            f"### {_run_label(r, run)}",
            "",
            f"Run `{run.id}` at {run.executed_at.isoformat()}, status **{run.status}**.",
            "",
            *_table([*headers, "Evidence"], rows, "No current results."),
        ]
        for execution in run.executions:
            lines += [
                f"- {execution.method_id}: **{execution.status}**. {escape(b.explanation)}"
                for b in execution.blockers
            ]
        lines.append("")
    return lines


def _history(r: SiteReport) -> list[str]:
    names = {s.id: s.name for s in r.scenarios}
    rows = [
        [
            h.executed_at.isoformat(),
            escape(names.get(h.scenario_id, h.scenario_id)) if h.scenario_id else "Site",
            escape(f"{h.method_id} {h.method_version or ''}"),
            escape("; ".join(h.parameters)) or "none",
            str(h.status),
            str(h.currency),
            escape(" ".join(h.reasons)),
        ]
        for h in r.analysis_history
    ]
    headers = ["Time", "Subject", "Method", "Parameters", "Status", "Validity", "Reason"]
    return _table(headers, rows, "No analysis has been run.")


def _comparison(r: SiteReport) -> list[str]:
    c = r.comparison
    if c is None:
        return ["Fewer than two scenarios have been analysed.", ""]
    rows = []
    for row in c.rows:
        cells = []
        for cell in row.cells:
            text = _value(cell.value, row.indicator)
            if cell.classification is Classification.SYNTHETIC:
                text += " **synthetic**"
            if cell.difference_from_baseline is not None:
                d = cell.difference_from_baseline
                text += f" ({'+' if d.magnitude >= 0 else ''}{_value(d)})"
            cells.append(text)
        question = f" ({escape('; '.join(row.parameters))})" if row.parameters else ""
        rows.append(
            [row.indicator + question, *cells, str(row.comparability), escape(row.explanation)]
        )
    return [
        f"Differences are relative to the first scenario, {escape(c.scenarios[0].scenario_name)}. "
        "The scenarios are not ranked.",
        "",
        *_table(
            ["Indicator", *(escape(s.scenario_name) for s in c.scenarios), "State", "Reason"],
            rows,
            "No results to compare.",
        ),
        *(f"- {escape(note)}" for note in c.notes),
        "",
    ]


def _assumptions(r: SiteReport) -> list[str]:
    rows = [
        [
            escape(a.description) + (" (**synthetic**)" if a.synthetic else ""),
            _value(a.value) if a.value else "none",
            escape(a.reason),
            escape(a.origin),
            str(a.impact),
            str(a.confidence),
            str(a.review_status),
        ]
        for a in r.assumptions
    ]
    headers = ["Assumption", "Value", "Reason", "Origin", "Impact", "Confidence", "Review"]
    return _table(headers, rows, "None recorded, except the scenario parameters in section 4.")


def _uncertainties(r: SiteReport) -> list[str]:
    rows = [
        [str(o.observed_property), _value(o.value), _uncertainty(o.uncertainty)]
        for o in r.observations
        if o.value is not None
    ]
    return [
        "Section 8 states the uncertainty of each result. *Not propagated* does not mean exact. A "
        "method error compares the method with a reference and leaves out the input uncertainty.",
        "",
        *_table(["Observation", "Value", "Uncertainty"], rows, "No quantified observations."),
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
        [code, escape(text), ", ".join(dict.fromkeys(names))]
        for (code, text), names in affected.items()
    ]
    return _table(["Flag", "Explanation", "Affects"], rows, "None.")


def _by_category(r: SiteReport, *categories: FindingCategory) -> list[str]:
    rows = [
        [
            str(f.category),
            escape(f.statement) + (" (**synthetic**)" if f.depends_on_synthetic_data else ""),
            f"{f.kind}, {f.strength}",
            escape(f.rationale),
            _ids(f.basis),
            escape(" ".join(f.unknowns)) or "none stated",
            escape(" ".join(f.invalidated_by)) or "none stated",
            escape(" ".join(f.would_improve)) or "none stated",
        ]
        for f in r.decision_support.findings
        if f.category in categories
    ]
    headers = ["Category", "Statement", "Kind and support", "Why", "Basis", "Unknown"]
    return _table([*headers, "Invalidated by", "Would help"], rows, "None.")


def _missing(r: SiteReport) -> list[str]:
    return [
        *_by_category(r, FindingCategory.MISSING_INFORMATION),
        "GreenSite does not support these analyses:",
        "",
        *(f"- {u.id}: {u.reason}" for u in r.unsupported_analyses),
        "",
    ]


def _limitations(r: SiteReport) -> list[str]:
    used = _used_methods(r)
    return [
        *(f"- {text}" for text in r.limitations),
        *(f"- {m.name}: {text}" for m in r.methods if m.id in used for text in m.limitations),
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
            d.created_at.isoformat(),
            escape(d.decision),
            escape(d.rationale),
            escape(d.decided_by_role),
            _ids([*d.analysis_run_ids, *d.evidence_ids]),
        ]
        for d in r.decisions
    ]
    return _table(["Time", "Decision", "Rationale", "Role", "Based on"], rows, "None recorded.")


def _generation(r: SiteReport) -> list[str]:
    return _facts(
        [
            ("Generated", r.generated_at.isoformat()),
            ("Report schema", r.schema_version),
            *((s.name, s.version) for s in r.software),
        ]
    )
