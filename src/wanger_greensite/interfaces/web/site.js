// One site: its boundary, data, scenarios, analyses, findings, and report.

import { all, choices, get, getText, patch, post } from "./api.js";
import { known, language, listed, server, t } from "./language.js";
import { boundaryInput, readSamples } from "./boundary.js";
import { button, degrees, download, facts, fileName, h, invalidBanner, moment, notify, number, problem, quantity,
  shown, syntheticBanner, table, tag, uncertainty, unit, words } from "./dom.js";
import { climateChart, plan, polygonsOf, sampleTime, sunDiagram } from "./draw.js";
import { evidenceField, form, invented, moreFields, point, saveChanges, section, standard } from "./forms.js";
import { renderMarkdown } from "./markdown.js";

const SECTIONS = [["", t("Overview")], ["boundary", t("Boundary")], ["data", t("Data")],
  ["scenarios", t("Scenarios")], ["analysis", t("Analysis")], ["findings", t("Findings")], ["report", t("Report")]];

export async function sitePage([id, name = "", detail], reload) {
  const base = `/sites/${id}`;
  const site = await get(base);
  const [project, evidence] = await Promise.all([
    get(`/projects/${site.project_id}`), all(`/projects/${site.project_id}/evidence`),
  ]);
  const context = { id, base, site, project, evidence: evidence.items, detail, reload,
    sources: (ids) => listed(ids.map((e) => evidence.items.find((x) => x.id === e)?.source_name ?? e)) };
  const show = { "": overview, boundary, data, scenarios, analysis, findings, report }[name];
  if (!show) throw Object.assign(new Error(t("This page does not exist.")), { fields: [] });
  return {
    trail: [[project.name, `#/project/${project.id}`]],
    title: site.name,
    content: h("div", { class: "stack" },
      h("h1", { dir: "auto" }, site.name),
      h("div", { class: "site" },
        h("nav", { class: "sections", "aria-label": t("Site") }, SECTIONS.map(([key, label]) =>
          h("a", { href: `#/site/${id}${key && `/${key}`}`, "aria-current": key === name ? "page" : null },
            label))),
        h("section", { class: "stack" }, await show(context)))),
  };
}

/** Draw the current boundary, or say why that is not possible. */
async function currentPlan(base, boundaries) {
  if (!boundaries.length) return null;
  try {
    const { geometry } = await get(`${base}/boundary.geojson`);
    return plan(polygonsOf(geometry), true, t("Plan of the site boundary, north at the top"));
  } catch (error) {
    return h("div", { class: "tight" },
      h("p", { class: "soft" }, t("The boundary cannot be drawn on a north-up plan.")), problem(error));
  }
}

const newestFirst = (boundaries) => [...boundaries].sort((a, b) => b.revision - a.revision);

// Overview

const WHERE = { site_boundary: "boundary", location: "", time_zone: "", climate_series: "data",
  scenarios: "scenarios", elevation: "data", ground_slope: "data", groundwater_depth: "data" };

const itemName = (name) => (name.startsWith("series:") ? t`Climate series: ${name.slice(7)}`
  : name.startsWith("evidence:") ? t`Source: ${name.slice(9)}` : words(name));

async function overview(c) {
  const [boundaries, assessment] = await Promise.all([
    all(`${c.base}/boundaries`), get(`${c.base}/data-assessment`),
  ]);
  const [newest] = newestFirst(boundaries.items);
  const measures = newest?.verification.measures;
  const { location } = c.site;
  const editor = section(t("Edit site"), await siteForm(c));
  return [
    newest?.synthetic ? syntheticBanner(t("The boundary does not describe a real site. Do not use it.")) : null,
    invalidBanner(boundaries.invalid),
    h("div", { class: "split" },
      h("div", { class: "stack" },
        await currentPlan(c.base, boundaries.items) ?? h("div", { class: "empty" },
          h("h2", {}, t("No boundary yet")),
          h("p", {}, t("Most analyses need the outline of the site. Load a GeoJSON file or type the corners.")),
          h("a", { class: "button main", href: `#/site/${c.id}/boundary` }, t("Add boundary"))),
        measures ? h("div", { class: "figures" },
          h("div", {}, h("b", {}, quantity(measures.area)), t("Area")),
          h("div", {}, h("b", {}, quantity(measures.perimeter)), t("Perimeter"))) : null,
        facts([
          [t("Where"), c.site.location_description],
          [t("Coordinates"), location
            ? `${degrees(location.latitude)}, ${degrees(location.longitude)} (${words(c.site.location_classification).toLowerCase()}${c.site.location_synthetic ? `, ${words("synthetic").toLowerCase()}` : ""})`
            : null],
          [t("Time zone"), c.site.time_zone],
        ])),
      h("div", { class: "tight" },
        h("h2", {}, t("What is known")),
        h("p", { class: "soft" },
          t`${assessment.required_present} of ${assessment.required_total} required inputs are in place.`),
        h("ul", { class: "list" }, assessment.items.map((item) => h("li", { class: "tight" },
          h("div", { class: "head" },
            h("strong", {}, item.name in WHERE && WHERE[item.name]
              ? h("a", { href: `#/site/${c.id}/${WHERE[item.name]}` }, itemName(item.name))
              : itemName(item.name)),
            tag(item.required || item.state !== "missing" ? item.state : "optional",
              item.state === "missing" && !item.required ? t("Missing, optional") : words(item.state))),
          h("span", { class: "soft small" }, server(item.explanation))))))),
    editor,
  ];
}

async function siteForm(c) {
  const { site } = c;
  const fields = [
    { name: "name", label: t("Name"), required: true, value: site.name },
    { name: "location_description", label: t("Where it is"), value: site.location_description },
    { name: "time_zone", label: t("Time zone"), value: site.time_zone, example: "Europe/Berlin" },
    { name: "latitude", label: t("Latitude"), type: "number", value: site.location?.latitude,
      help: t("WGS 84, in degrees. North is positive.") },
    { name: "longitude", label: t("Longitude"), type: "number", value: site.location?.longitude,
      help: t("East is positive.") },
    { name: "location_classification", label: t("How the location is known"), type: "choice", required: true,
      options: await choices("Classification"), value: site.location_classification },
    evidenceField(c.evidence, "location_evidence_ids", site.location_evidence_ids),
    invented("location_synthetic", site.location_synthetic),
  ];
  return form(fields, t("Save"), ({ latitude, longitude, ...values }) => {
    return saveChanges(site, { ...values, location: point(latitude, longitude) }, (body) => patch(c.base, body), c.reload);
  });
}

// Boundary

/** How a value is known, and separately whether it was invented. */
const known_ = (record) => h("span", { class: "row" }, tag(record.classification),
  record.synthetic ? tag("synthetic") : null);

const flags = (list) => list.length
  ? h("ul", { class: "small" }, list.map((f) => h("li", {}, h("strong", {}, `${words(f.code)}: `), server(f.explanation))))
  : null;

function verification(v) {
  const m = v.measures;
  return [
    facts([
      [t("Coordinate system"), v.crs_name ?? t("Unknown")],
      m && [t("Area"), quantity(m.area)],
      m && [t("Perimeter"), quantity(m.perimeter)],
      m && [t("Centre"), `${degrees(m.centroid.latitude)}, ${degrees(m.centroid.longitude)}`],
      m && [t("Direction of the long side"), m.long_axis_bearing === null
        ? t("Not clear for this shape") : t`${quantity({ magnitude: m.long_axis_bearing, unit: "deg" })} from north`],
    ]),
    flags(v.flags),
  ];
}

async function boundary(c) {
  const list = await all(`${c.base}/boundaries`);
  const [current, ...older] = newestFirst(list.items);
  const checked = h("div", { "aria-live": "polite" });
  const input = form([
    { name: "file", label: t("GeoJSON file"), type: "file", accept: ".geojson,.json" },
    { name: "corners", label: t("Or type the corners"), type: "area", rows: 5, code: true,
      example: "9.0000, 51.4500\n9.0012, 51.4500\n9.0012, 51.4505",
      help: t("One corner per line: x, y. For latitude and longitude, write longitude first.") },
    { name: "crs", label: t("Coordinate system"), value: "EPSG:4326",
      help: t("EPSG:4326 is latitude and longitude. A survey plan names its own, such as EPSG:25832. Leave it empty if you do not know it.") },
    { name: "classification", label: t("How it is known"), type: "choice", required: true,
      options: await choices("Classification"), value: "unknown" },
    { name: "uncertainty", label: t("Position uncertainty"), type: "uncertainty", units: ["m", "cm", "mm"],
      help: t("Of each coordinate. Fill it in only if the source states it.") },
    evidenceField(c.evidence), invented(),
  ], t("Save boundary"), async (values, action) => {
    const geojson = await boundaryInput(values);
    const { crs } = values;
    if (action === "check") {
      const result = await post("/boundaries/validate", { geojson, crs });
      const m = result.measures;
      checked.replaceChildren(h("div", { class: "stack" },
        h("h3", {}, t("Check only, not saved yet")),
        m ? null : h("p", {}, t("The shape is valid, but it has no measures without a coordinate system.")),
        ...verification(result).filter(Boolean)));
      checked.scrollIntoView({ block: "nearest" });
      return;
    }
    await post(`${c.base}/boundaries`, { geojson, crs, classification: values.classification, synthetic: values.synthetic,
      evidence_ids: values.evidence_ids, position_uncertainty: values.uncertainty });
    notify(t("Boundary saved."));
    await c.reload();
  }, [h("button", { type: "submit", value: "check" }, t("Check without saving"))]);
  return [
    invalidBanner(list.invalid),
    current ? [
      h("div", { class: "head" }, h("h2", {}, t("Current boundary")),
        h("div", { class: "row" }, tag(current.verification.status), known_(current),
          button(t("Download GeoJSON"), async () => {
            const feature = await get(`${c.base}/boundary.geojson`);
            download(`${fileName(c.site.name)}.geojson`, JSON.stringify(feature, null, 2), "application/geo+json");
          }))),
      h("div", { class: "split" }, await currentPlan(c.base, list.items),
        h("div", { class: "tight" }, verification(current.verification), facts([
          [t("Position uncertainty"), uncertainty(current.position_uncertainty)],
          [t("Sources"), c.sources(current.evidence_ids) || null],
          [t("Saved"), t`${moment(current.created_at)}, revision ${current.revision}`],
        ]))),
    ] : null,
    section(current ? t("Replace the boundary") : t("Add a boundary"),
      h("div", { class: "stack" },
        current ? h("p", {}, t("The present boundary is kept as an older revision. Results that used it become out of date.")) : null, input, checked), !current),
    older.length ? section(t`Older revisions (${older.length})`, table(
      [t("Revision"), t("Saved"), t("Classification"), t("Area")], older.map((b) => [b.revision, moment(b.created_at),
        known_(b), shown(b.verification.measures?.area)]), t("Older revisions"))) : null,
  ];
}

// Data

const CLIMATE_UNITS = ["degC", "degF", "K", "%", "m/s", "km/h", "deg", "W/m2", "mm", "m"].map((u) => [u, unit(u)]);

const QUALITY_NOTES = { name: "quality_notes", label: t("Notes on quality"), type: "area", rows: 2 };

// What a weather file is read for, and what many files leave empty.
const USUAL = ["air_temperature", "relative_humidity", "wind_speed", "wind_direction", "solar_irradiance"];
const EXTRA = [["dew_point_temperature", t("Also read the dew point")],
  ["direct_normal_irradiance", t("Also read the direct normal irradiance")],
  ["diffuse_horizontal_irradiance", t("Also read the diffuse horizontal irradiance")],
  ["precipitation", t("Also read the precipitation")]];

const importRecord = (record) => h("li", {},
  h("div", { class: "head" }, h("strong", {}, record.file_name ?? words(record.format)),
    h("a", { href: `/api/v1/climate-imports/${record.id}/file`, download: "" }, t("Download the original"))),
  record.findings.length
    ? h("ul", {}, record.findings.map((f) =>
      h("li", {}, f.series ? h("bdi", {}, f.series, ": ") : null, server(f.explanation))))
    : h("p", { class: "soft" }, t("Nothing remarkable was found.")),
  h("details", {}, h("summary", {}, t("Details of the import")), facts([
    [t("Imported"), moment(record.created_at)],
    [t("Rows read"), number(record.rows_read)],
    [t("Encoding"), record.encoding],
    [t("Checksum"), h("code", {}, `SHA-256 ${record.sha256}`)],
    [t("Software"), record.software],
    record.options.length && [t("Choices"), h("code", {}, record.options.join("; "))],
  ])),
  table([t("Variable"), t("Column in the file"), t("Samples"), t("Missing")],
    record.series.map((s) => [words(s.variable), s.source_column, number(s.samples), number(s.missing)]),
    t("Imported series")));

async function data(c) {
  const [observations, climate, imports, assumptions, properties, classes, units, confidence, impact, variables,
    statistics] = await Promise.all([
    all(`${c.base}/observations`), all(`${c.base}/climate-series`), all(`${c.base}/climate-imports`), all(`${c.base}/assumptions`),
    ...["ObservedProperty", "Classification", "Unit", "Confidence", "Impact", "ClimateVariable",
      "SampleStatistic"].map(choices)]);
  const classification = { name: "classification", label: t("How it is known"), type: "choice", required: true,
    options: classes };
  const post_ = (path, message) => async (body) => {
    await post(`${c.base}/${path}`, body);
    notify(message);
    await c.reload();
  };
  const observe = form([
    { name: "observed_property", label: t("What"), type: "choice", required: true, options: properties },
    { name: "value", label: t("Value"), type: "quantity", units: ["m", "deg", "degC", "m/s", "%", "K", "ft"] },
    classification,
    { name: "uncertainty", label: t("Uncertainty"), type: "uncertainty", interval: true,
      units: ["m", "deg", "K", "m/s", "%", "degC", "ft"],
      help: t("Only if the source states it. For temperatures in K, except for limits.") },
    { name: "method", label: t("Method"), help: t("Needed for measured and observed values.") },
    { name: "observed_at", label: t("When (UTC)"), type: "utc", help: t("Needed for measured and observed values.") },
    { name: "statement", label: t("Description"), type: "area", rows: 2,
      help: t("For something that has no number.") },
    evidenceField(c.evidence), invented(),
    moreFields([QUALITY_NOTES]),
  ], t("Add observation"), post_("observations", t("Observation added.")));
  const assume = form([
    { name: "description", label: t("What is assumed"), required: true, wide: true },
    { name: "reason", label: t("Why"), required: true, wide: true },
    { name: "origin", label: t("Who assumes it"), required: true, help: t("A role, not a personal name.") },
    { name: "value", label: t("Value"), type: "quantity", units },
    { name: "confidence", label: t("Confidence"), type: "choice", required: true, options: confidence,
      value: "not_stated" },
    { name: "impact", label: t("Impact if it is wrong"), type: "choice", required: true, options: impact,
      value: "not_assessed" },
    evidenceField(c.evidence), invented(),
  ], t("Add assumption"), post_("assumptions", t("Assumption added.")));
  // What a station record says beyond its samples.
  const station = moreFields([
    { name: "latitude", label: t("Latitude of the station"), type: "number",
      help: t("WGS 84, in degrees. North is positive.") },
    { name: "longitude", label: t("Longitude of the station"), type: "number", help: t("East is positive.") },
    { name: "measurement_height", label: t("Height above ground"), type: "quantity", units: ["m", "ft"] },
    { name: "uncertainty", label: t("Uncertainty of each sample"), type: "uncertainty",
      units: ["K", "%", "m/s", "W/m2", "mm"],
      help: t("Only if the source states it. For temperatures in K.") },
    { name: "aggregation_method", label: t("How the samples were formed"),
      help: t("For example: mean of ten-minute values.") },
    QUALITY_NOTES,
  ]);
  const placed = ({ latitude, longitude, ...values }) =>
    ({ ...values, measurement_point: point(latitude, longitude) });
  const measure = form([
    { name: "name", label: t("Name"), required: true },
    { name: "variable", label: t("Variable"), type: "choice", required: true, options: variables },
    { name: "statistic", label: t("Each sample is"), type: "choice", required: true, options: statistics },
    { name: "unit", label: t("Unit"), type: "choice", required: true,
      options: CLIMATE_UNITS },
    { name: "start", label: t("Start of the first sample"), type: "datetime-local", required: true },
    { name: "offset", label: t("UTC offset of the start"), value: "+00:00", required: true,
      help: t("Such as +01:00. Climate data normally keeps one offset all year.") },
    { name: "interval_minutes", label: t("Minutes between samples"), type: "number", required: true, value: 60 },
    { name: "measurement_location", label: t("Where it was measured"), required: true,
      help: t("Data from a station elsewhere is marked as such.") },
    classification,
    { name: "values", label: t("Samples"), type: "area", rows: 6, required: true, code: true,
      help: t("One per line, or separated by commas or semicolons. Leave a line empty for a missing sample.") },
    evidenceField(c.evidence), invented(), station,
  ], t("Add climate series"), ({ offset, start, values, ...rest }) => {
    if (!/^[+-]\d\d:\d\d$/.test(offset)) {
      throw Object.assign(new Error(t("Write the UTC offset like +01:00.")), { fields: [] });
    }
    const time = start.length === 16 ? `${start}:00` : start;
    return post_("climate-series", t("Climate series added."))(
      { ...placed(rest), start: time + offset, values: readSamples(values) });
  });
  // The exact bytes are sent, so that the stored original has the checksum of the file.
  const contentOf = async (file) => {
    if (!file) throw Object.assign(new Error(t("Choose a file.")), { fields: [] });
    const url = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });
    return { content_base64: url.slice(url.indexOf(",") + 1), file_name: file.name };
  };
  const repeated = { name: "allow_repeated", label: t("Import samples again that this site already has"),
    type: "check", wide: true };
  const weather = form([
    { name: "file", label: t("Weather file (EPW)"), type: "file", accept: ".epw" },
    { ...classification, help: t("A typical year (TMY) is modelled or estimated, not measured.") },
    { name: "nominal_year", label: t("Nominal year"), type: "number",
      help: t("Only for a typical year. It labels the hours; choose one that is not a leap year.") },
    evidenceField(c.evidence), invented(),
    moreFields([...EXTRA.map(([name, label]) => ({ name, label, type: "check" })), repeated, QUALITY_NOTES]),
  ], t("Import weather file"), async ({ file, ...values }) => {
    const variables = [...USUAL, ...EXTRA.map(([name]) => name).filter((name) => values[name])];
    const rest = Object.fromEntries(Object.entries(values).filter(([name]) => !EXTRA.some(([x]) => x === name)));
    return post_("climate-files/epw", t("Weather file imported. See the notes on the file below."))(
      { ...rest, variables, ...await contentOf(file) });
  });
  const tableFile = form([
    { name: "file", label: t("Table (CSV)"), type: "file", accept: ".csv,.txt,.tsv" },
    { name: "time_column", label: t("Column with the times"), required: true,
      help: t("The name in the header line. Times look like 2026-01-31T14:00.") },
    { name: "value_column", label: t("Column with the samples"), required: true },
    { name: "utc_offset", label: t("UTC offset of the times"), example: "+01:00",
      help: t("Only if the times in the file state none.") },
    { name: "name", label: t("Name"), required: true },
    { name: "variable", label: t("Variable"), type: "choice", required: true, options: variables },
    { name: "statistic", label: t("Each sample is"), type: "choice", required: true, options: statistics },
    { name: "unit", label: t("Unit"), type: "choice", required: true, options: CLIMATE_UNITS },
    { name: "measurement_location", label: t("Where it was measured"), required: true },
    classification, evidenceField(c.evidence), invented(), station, repeated,
  ], t("Import table"), async ({ file, ...values }) =>
    post_("climate-files/csv", t("Table imported. See the notes on the file below."))(
      { ...placed(values), ...await contentOf(file) }));
  return [
    invalidBanner([...observations.invalid, ...climate.invalid, ...imports.invalid, ...assumptions.invalid]),
    h("div", { class: "tight" }, h("h2", {}, t("Observations")),
      h("p", { class: "soft" }, t("Single facts about the site. Records are kept as they are. To correct one, add a new one."))),
    observations.items.length ? table([t("What"), t("Value"), t("Uncertainty"), t("Known as"), t("Sources")],
      observations.items.map((o) => [words(o.observed_property),
        [o.value === null ? null : shown(o.value), o.statement && h("div", {}, o.statement),
          o.observed_at && h("div", { class: "soft small" }, moment(o.observed_at)),
          o.quality_notes && h("div", { class: "soft small" }, o.quality_notes)],
        uncertainty(o.uncertainty), known_(o), c.sources(o.evidence_ids) || t("None")]),
      t("Observations")) : null,
    section(t("Add an observation"), observe),
    h("h2", {}, t("Assumptions")),
    assumptions.items.length
      ? h("ul", { class: "list" }, assumptions.items.map((a) => assumption(c, a)))
      : h("p", { class: "soft" }, t("None recorded. Write down what is taken for granted, so that it can be checked.")),
    section(t("Add an assumption"), assume),
    h("h2", {}, t("Climate")),
    climate.items.map((series) => climateSeries(c, series)),
    climate.items.length ? null : h("p", { class: "soft" }, t("No climate series yet.")),
    section(t("Import a weather file (EPW)"), weather),
    section(t("Import a table (CSV)"), tableFile),
    imports.items.length ? [h("h3", {}, t("Imported files")),
      h("ul", { class: "list" }, imports.items.map(importRecord))] : null,
    section(t("Type a climate series"), measure),
  ];
}

function assumption(c, a) {
  const send = (status, note) => post(`/assumptions/${a.id}/review`,
    { status, note, expected_version: a.version }).then(() => {
    notify(t("Review saved."));
    return c.reload();
  });
  return h("li", { class: "tight" },
    h("div", { class: "head" }, h("h3", {}, a.description),
      h("div", { class: "row" }, tag(a.review_status), a.synthetic ? tag("synthetic") : null)),
    h("p", {}, a.reason),
    a.value ? h("p", {}, t`Value: ${quantity(a.value)}`) : null,
    h("p", { class: "soft small" }, [
      t`Assumed by ${a.origin}.`, t`Confidence: ${words(a.confidence)}.`, t`Impact: ${words(a.impact)}.`,
      a.review_note && t`Review: ${a.review_note}`].filter(Boolean).join(" ")),
    h("details", {}, h("summary", {}, t("Review")), form([
      { name: "status", label: t("Result"), type: "choice", required: true, value: a.review_status,
        options: ["unreviewed", "accepted", "rejected"] },
      { name: "note", label: t("Note"), value: a.review_note },
    ], t("Save review"), ({ status, note }) => send(status, note))));
}

function climateSeries(c, series) {
  const limit = 500;
  return h("div", { class: "tight" },
    h("div", { class: "head" }, h("h3", {}, series.name), known_(series)),
    climateChart(series),
    facts([
      [t("Samples"), t`${words(series.variable)}, ${words(series.statistic).toLowerCase()}, every ${number(series.interval_minutes)} minutes`],
      [t("Period"), t`${moment(series.start)} to ${moment(series.end)}`],
      [t("Complete"), quantity({ magnitude: series.completeness * 100, unit: "%" })],
      [t("Measured at"), series.measurement_location],
      series.measurement_point && [t("Coordinates"),
        `${degrees(series.measurement_point.latitude)}, ${degrees(series.measurement_point.longitude)}`],
      [t("Height above ground"), series.measurement_height && quantity(series.measurement_height)],
      series.aggregation_method && [t("How the samples were formed"), series.aggregation_method],
      series.quality_notes && [t("Notes on quality"), series.quality_notes],
      [t("Uncertainty"), uncertainty(series.uncertainty)],
      [t("Sources"), c.sources(series.evidence_ids) || null],
    ]),
    h("details", {}, h("summary", {}, t("Samples as a table")),
      series.values.length > limit
        ? h("p", { class: "soft" }, t`The first ${limit} of ${series.values.length} samples. The project export has all.`)
        : null,
      table([t("Start"), unit(series.unit)], series.values.slice(0, limit).map((v, i) =>
        [moment(sampleTime(series, i)), v === null ? t("Missing") : number(v)]), series.name)));
}

// Scenarios

const PARAMETERS = [
  ["building_length", t("Building length"), ["m", "ft"]], ["building_width", t("Building width"), ["m", "ft"]],
  ["floor_count", t("Number of floors"), ["count"]],
  ["floor_to_floor_height", t("Floor-to-floor height"), ["m", "cm", "ft"]],
  ["main_facade_azimuth", t("Direction of the main facade"), ["deg"], t("Clockwise from north: 90 is east, 180 is south.")],
  ["window_height", t("Window height"), ["m", "cm", "ft"]], ["overhang_depth", t("Overhang depth"), ["m", "cm", "ft"]],
  ["setback", t("Setback from the boundary"), ["m", "ft"],
    t("The same on every side. State it yourself: no regulation is known here.")],
];

async function scenarios(c) {
  const list = await all(`${c.base}/scenarios`);
  const create = form([
    { name: "name", label: t("Name"), required: true },
    { name: "building_use", label: t("Use of the building") },
    { name: "description", label: t("Description"), wide: true },
    ...PARAMETERS.map(([name, label, units, help]) => ({ name, label, type: "quantity", units, help })),
    { name: "tolerance", label: t("Standard uncertainty of the lengths"), type: "quantity", units: ["m", "cm", "mm"],
      help: t("Applies to every length above. Fill it in only if it is known.") },
    { name: "reason", label: t("Why these values"), required: true, wide: true,
      help: t("Stored with every value, for example: first sketch of the architect.") },
    invented(),
  ], t("Add scenario"), async ({ name, building_use, description, tolerance, reason, synthetic, ...values }) => {
    const lengths = new Set(["m", "cm", "ft"]);
    const parameters = Object.entries(values).filter(([, value]) => value).map(([key, value]) => ({
      name: key, value, reason, uncertainty: standard(lengths.has(value.unit) ? tolerance : null) }));
    const made = await post(`${c.base}/scenarios`, { name, building_use, description, synthetic, parameters });
    notify(t`Scenario "${made.name}" added.`);
    await c.reload();
  });
  return [
    invalidBanner(list.invalid),
    h("div", { class: "tight" }, h("h2", {}, t("Scenarios")),
      h("p", { class: "soft" }, t("Simple building blocks to compare. A scenario stays as it is, so its results stay valid. For another idea, add another scenario."))),
    list.items.map((item) => h("div", { class: "tight" },
      h("div", { class: "head" }, h("h3", {}, item.name),
        h("div", { class: "row" }, item.synthetic ? tag("synthetic") : null,
          button(t("Analyse"), async () => {
            const run = await post(`${c.base}/analyses`, { scenario_id: item.id });
            location.hash = `#/site/${c.id}/analysis/${run.id}`;
          }))),
      item.description ? h("p", {}, item.description) : null,
      table([t("Parameter"), t("Value"), t("Uncertainty"), t("Reason")], item.parameters.map((p) =>
        [words(p.name), quantity(p.value), uncertainty(p.uncertainty), p.reason]), item.name))),
    section(t("Add a scenario"), create, !list.items.length),
    list.items.length > 1
      ? h("section", { class: "stack" }, h("h2", {}, t("Compare")), await comparison(c, list.items)) : null,
  ];
}

async function comparison(c, items) {
  const result = h("div", { class: "stack", "aria-live": "polite" });
  const criteria = [];
  const methods = await get("/analysis-methods");
  const indicators = new Map(methods.filter((m) => m.required_inputs.some((i) =>
    i === "scenario" || PARAMETERS.some(([name]) => name === i)))
    .flatMap((m) => m.outputs).map((o) => [o.indicator, o.unit]));
  const names = new Map(items.map((x) => [x.id, x.name]));
  const chosen = h("ul", { class: "list" });
  const refresh = () => chosen.replaceChildren(...criteria.map((criterion, index) => h("li", { class: "head" },
    h("span", {}, t`${words(criterion.indicator)}, weight ${criterion.weight}: from ${quantity(criterion.worst)} (worst) to ${quantity(criterion.best)} (best). ${criterion.rationale}`),
    button(t("Remove"), () => {
      criteria.splice(index, 1);
      refresh();
    }))));
  const add = form([
    { name: "indicator", label: t("Result"), type: "choice", required: true,
      options: [...indicators].filter(([, u]) => u).map(([i, u]) => [i, `${words(i)} (${unit(u) || t("Ratio")})`]) },
    { name: "weight", label: t("Weight"), type: "number", required: true, value: 1 },
    { name: "worst", label: t("Value that scores 0"), type: "number", required: true },
    { name: "best", label: t("Value that scores 1"), type: "number", required: true },
    { name: "rationale", label: t("Why it matters"), required: true, wide: true },
  ], t("Add criterion"), (values, _, node) => {
    const code = indicators.get(values.indicator);
    criteria.push({ ...values, worst: { magnitude: values.worst, unit: code },
      best: { magnitude: values.best, unit: code } });
    refresh();
    node.reset();
  });
  const run = form([
    { name: "scenario_ids", label: t("Scenarios"), type: "checks", options: [...names], value: [...names.keys()] },
    { name: "baseline", label: t("Compare against"), type: "choice", required: true, options: [...names],
      value: items[0].id },
  ], t("Compare"), async ({ scenario_ids, baseline }) => {
    const others = scenario_ids.filter((x) => x !== baseline);
    const answer = await post(`${c.base}/scenario-comparisons`,
      { scenario_ids: [baseline, ...others], criteria });
    result.replaceChildren(...compared(answer, names).filter(Boolean));
  });
  return [
    h("p", {}, t("The comparison uses the newest results of each scenario. Analyse the scenarios first.")),
    h("details", { class: "panel" }, h("summary", {}, t("Score with your own criteria (optional)")),
      h("div", { class: "stack" }, h("p", {}, t("The weights and limits are your judgement. The score only repeats them in numbers.")), chosen, add)),
    run, result,
  ];
}

function compared(answer, names) {
  const sensitive = answer.weight_sensitivity.filter((w) => w.order_changes)
    .map((w) => `${words(w.indicator)} (× ${number(w.factor)})`);
  const heads = answer.scenarios.map((x) => names.get(x.scenario_id) ?? x.scenario_name);
  return [
    answer.contains_synthetic_data ? syntheticBanner(t("This comparison uses invented values. Do not use it.")) : null,
    answer.notes.length ? h("ul", {}, answer.notes.map((n) => h("li", {}, server(n)))) : null,
    answer.scores.length ? table([t("Scenario"), t("Score, 0 to 1"), t("Parts")], answer.scores.map((x) =>
      [names.get(x.scenario_id), x.total === null
        ? t`No score. Missing: ${listed(x.missing_criteria.map(words))}` : [number(x.total), x.low === null ? null
          : h("div", { class: "soft small" }, t`${number(x.low)} to ${number(x.high)} with the stated uncertainties`)],
      listed(x.parts.map((p) => `${words(p.indicator)} ${p.score === null ? t("Missing") : number(p.score)}`))]),
    t("Scores")) : null,
    sensitive.length
      ? h("p", {}, h("strong", {}, t("The order depends on the weights.")), " ",
          t`It changes if one of these weights is multiplied: ${listed(sensitive)}.`)
      : answer.weight_sensitivity.length ? h("p", {}, t("The order stays the same with the changed weights that were tried.")) : null,
    table([t("Result"), ...heads, t("Comparable")], answer.rows.map((row) => [
      [words(row.indicator), row.subject ? h("div", { class: "soft small" }, words(row.subject)) : null],
      ...row.cells.map((cell) => [
        cell.value === null ? h("span", { class: "soft" }, server(cell.note) ?? t("No result")) : shown(cell.value),
        cell.difference_from_baseline ? h("div", { class: "soft small" },
          t`Difference ${quantity(cell.difference_from_baseline, true)}`) : null,
        cell.uncertainty?.kind === "standard"
          ? h("div", { class: "soft small" }, t`Uncertainty ${quantity(cell.uncertainty.value)} (standard)`) : null]),
      [tag(row.comparability), row.comparability === "comparable" ? null
        : h("div", { class: "soft small" }, server(row.explanation))],
    ]), t("Comparison of scenarios")),
  ];
}

// Analysis

async function analysis(c) {
  const [runs, history, methods, unsupported, options] = await Promise.all([
    get(`${c.base}/analyses?limit=20`), get(`${c.base}/analysis-history`), get("/analysis-methods"),
    get("/unsupported-analyses"),     all(`${c.base}/scenarios`)]);
  const names = new Map(options.items.map((x) => [x.id, x.name]));
  const titles = new Map(methods.map((m) => [m.id, known(m.name)]));
  const checked = new Map(methods.map((m) => [m.id, m.validation_status]));
  const validity = new Map(history.map((x) => [x.execution_id, x]));
  const started = [...new Map(history.map((x) => [x.run_id, x])).values()].reverse();
  const id = c.detail ?? started[0]?.run_id;
  const run = id ? runs.items.find((r) => r.id === id) ?? await get(`/analyses/${id}`) : null;
  const start = form([
    { name: "scenario_id", label: t("Scenario"), type: "choice", empty: t("None, only the site"), options: [...names] },
    { name: "local_instant", label: t("Sun position at"), type: "datetime-local",
      help: c.site.time_zone ? t`Clock time in ${c.site.time_zone}.` : t("Set the time zone of the site first.") },
    { name: "day", label: t("Sunrise and sunset on"), type: "date" },
    { name: "heating_base", label: t("Heating base temperature"), type: "quantity", units: ["degC", "K", "degF"],
      help: t("For heating degree days.") },
    { name: "cooling_base", label: t("Cooling base temperature"), type: "quantity", units: ["degC", "K", "degF"] },
    { name: "method_ids", label: t("Methods"), type: "checks", options: methods.map((m) => [m.id, m.on_request ? t`${known(m.name)} (only if chosen)` : known(m.name)]),
      help: t("Choose none to run the usual ones. A method without its inputs says what is missing.") },
  ], t("Run analysis"), async (values) => {
    const made = await post(`${c.base}/analyses`,
      { ...values, method_ids: values.method_ids.length ? values.method_ids : null });
    notify(t("Analysis finished."));
    location.hash = `#/site/${c.id}/analysis/${made.id}`;
  });
  return [
    invalidBanner(runs.invalid_records),
    section(t("Run an analysis"), start, !run),
    run ? oneRun(c, run, titles, checked, names, validity) : h("p", { class: "soft" }, t("No analysis has been run yet.")),
    started.length > 1 ? section(t`All runs (${started.length})`, h("ul", { class: "list" }, started.map((x) =>
      h("li", { class: "head" },
        h("a", { href: `#/site/${c.id}/analysis/${x.run_id}`, "aria-current": x.run_id === id ? "true" : null },
          moment(x.executed_at)), h("span", {}, names.get(x.scenario_id) ?? t("Site only")))))) : null,
    await sunSection(c),
    section(t("About the methods"), h("div", { class: "stack" }, methods.map((m) => h("div", { class: "tight" },
      h("h3", {}, `${known(m.name)} ${m.version}`), h("p", {}, server(m.description)),
      facts([[t("Needs"), listed(m.required_inputs.map(words))], [t("Applies to"), server(m.applicability)],
        [t("Checked"), [checkedAs(m), h("div", {}, server(m.validation_note))]]]),
      h("details", {}, h("summary", {}, t("Sources of uncertainty")),
        table([t("Source"), t("Treatment"), t("Explanation")], m.uncertainty_budget.map((x) =>
          [words(x.source), words(x.treatment), server(x.explanation)]), known(m.name))))))),
    section(t("Not supported, and why"), h("ul", { class: "list" }, unsupported.map((x) =>
      h("li", {}, h("strong", {}, words(x.id)), " ", tag("blocked"), h("div", {}, server(x.reason)))))),
  ];
}

/** What supports a method. None of these is a professional certification. */
const checkedAs = (method) => tag(method.validation_status);

async function sunSection(c) {
  let paths;
  try {
    paths = await get(`${c.base}/sun-paths?year=${new Date().getFullYear()}`);
  } catch (error) {
    if (error.code !== "missing_location") throw error;
    return null; // The overview already asks for the location.
  }
  const clock = (p) => p.time.slice(11, 16);
  const hours = [...new Set(paths.days.flatMap((d) => d.points.map(clock)))]
    .filter((t) => t.endsWith(":00")).sort();
  return h("section", { class: "stack" },
    h("div", { class: "tight" }, h("h2", {}, t("Sun paths")),
      h("p", { class: "soft" }, t`Direction and height of the sun, with a dot at each full hour in ${paths.time_zone}. The outer circle is the horizon. Terrain, buildings, and clouds are not included. The path of 21 September is close to that of 21 March.`),
      paths.synthetic ? h("div", {}, tag("synthetic")) : null),
    sunDiagram(paths),
    h("details", {}, h("summary", {}, t("Hours as a table")),
      table([t("Time"), ...paths.days.map((d) => d.day)], hours.map((time) => [time,
        ...paths.days.map((d) => {
          const p = d.points.find((x) => clock(x) === time);
          return p ? t`${degrees(p.altitude, 1)} high, ${degrees(p.azimuth, 1)} from north` : t("Below the horizon");
        })]), t("Sun position at each hour"))));
}

function oneRun(c, run, titles, checked, names, validity) {
  const settings = run.parameters;
  // Methods with results first; those that lack an input explain what to add.
  const order = [...run.executions].sort((a, b) => (b.results.length > 0) - (a.results.length > 0));
  const stale = run.executions.filter((e) => validity.get(e.id)?.currency === "stale");
  return h("div", { class: "stack" },
    h("div", { class: "head" },
      h("div", { class: "tight" }, h("h2", {}, t`Results of ${moment(run.executed_at)}`),
        h("p", { class: "soft" }, listed([names.get(run.scenario_id) ?? t("Site only"),
          settings.instant && t`sun at ${moment(settings.instant)}`, settings.day && t`day ${settings.day}`,
          settings.heating_base && t`heating base ${quantity(settings.heating_base)}`,
          settings.cooling_base && t`cooling base ${quantity(settings.cooling_base)}`].filter(Boolean)))),
      tag(run.status)),
    run.contains_synthetic_data ? syntheticBanner(t("These results use invented values. Do not use them.")) : null,
    stale.length ? h("div", { class: "problem" }, h("strong", {}, t("Some of these results are out of date.")),
      h("p", {}, t("An input or a method has changed since. Run the analysis again."))) : null,
    order.map((e) => execution(c, e, titles, checked, validity.get(e.id))));
}

function execution(c, e, titles, checked, state) {
  const reasons = [...new Set(e.results.filter((r) => r.uncertainty?.kind === "not_propagated")
    .map((r) => r.uncertainty.reason.replace(/^Not propagated: /, "")))];
  return h("div", { class: "tight" },
    h("div", { class: "head" }, h("h3", {}, titles.get(e.method_id) ?? words(e.method_id)),
      h("div", { class: "row" }, e.results.length && checked.has(e.method_id) ? tag(checked.get(e.method_id)) : null, tag(e.status), state && e.results.length ? tag(state.currency) : null)),
    state?.reasons.length && e.results.length ? h("p", { class: "soft small" }, server(state.reasons.join(" "))) : null,
    e.blockers.length ? h("ul", {}, e.blockers.map((b) => h("li", {}, server(b.explanation)))) : null,
    e.results.length ? table([t("Result"), t("Value"), t("Uncertainty"), t("Based on")], e.results.map((r) => [
      [words(r.indicator), r.subject ? h("div", { class: "soft small" }, words(r.subject)) : null],
      /^(extent|centroid)_/.test(r.indicator) && r.value.unit === "deg"
        ? degrees(r.value.magnitude) : shown(r.value),
      uncertainty(r.uncertainty),
      [known_(r), flags(r.flags.filter((f) => f.code !== "synthetic_input"))]]),
    titles.get(e.method_id) ?? e.method_id) : null,
    reasons.length ? h("p", { class: "soft small" }, t`Not propagated: ${server(reasons.join(" "))}`) : null,
    e.engine ? h("p", { class: "soft small" }, t`Computed by the external engine ${`${e.engine.name} ${e.engine.version}`}.`) : null,
    e.results.length ? h("details", {}, h("summary", {}, t("Inputs and limits")), facts([
      [t("Inputs"), listed(e.inputs.map((i) => server(i.description)))],
      [t("Sources"), c.sources([...new Set(e.inputs.flatMap((i) => i.evidence_ids))]) || t("None")],
      [t("Method"), `${e.method_id} ${e.method_version}`],
      [t("Limits"), h("ul", {}, e.limitations.map((l) => h("li", {}, server(l))))]])) : null);
}

// Findings

const GROUPS = [["constraint", t("Constraints")], ["conflicting_evidence", t("Contradictions")],
  ["critical_assumption", t("Critical assumptions")], ["opportunity", t("Opportunities")],
  ["trade_off", t("Trade-offs")], ["indication", t("Indications")], ["missing_information", t("Missing information")],
  ["next_analysis", t("Next analyses")], ["professional_review", t("Needs a professional")]];

async function findings(c) {
  const support = await get(`${c.base}/decision-support`);
  return [
    h("div", { class: "tight" }, h("h2", {}, t("Findings")),
      h("p", { class: "soft" }, t("Fixed rules derive these from the stored records and current results. They support a decision; they do not make one."))),
    support.contains_synthetic_data ? syntheticBanner(t("Do not use the findings that carry this mark.")) : null,
    support.findings.length ? null : h("p", {}, t("There are no findings yet. Add data and run an analysis.")),
    GROUPS.map(([key, title]) => {
      const list = support.findings.filter((f) => f.category === key);
      return list.length ? h("div", { class: "tight" }, h("h3", {}, title),
        h("ul", { class: "list" }, list.map((f) => finding(c, f)))) : null;
    }),
  ];
}

/** A finding about an input starts with the code of that input. */
function statement(text) {
  const [, code, rest] = /^([a-z]+(?:_[a-z]+)*): (.*)$/s.exec(text) ?? [];
  // Some codes, such as series:NAME, are part of the text itself.
  return code && language === "en" ? `${words(code)}: ${rest}` : server(text);
}

function finding(c, f) {
  const lines = (title, list) => (list.length ? [title, h("ul", {}, list.map((x) => h("li", {}, server(x))))] : null);
  return h("li", { class: "tight" },
    h("div", { class: "head" }, h("strong", {}, statement(f.statement)),
      h("div", { class: "row" }, f.depends_on_synthetic_data ? tag("synthetic") : null, tag("strength", words(f.strength)))),
    h("details", {}, h("summary", {}, t("Why")), facts([
      [t("Kind"), words(f.kind)], [t("Reason"), server(f.rationale)], lines(t("Would no longer hold if"), f.invalidated_by),
      lines(t("Would improve it"), f.would_improve), lines(t("Not known"), f.unknowns),
      f.evidence_ids.length ? [t("Sources"), c.sources(f.evidence_ids)] : null, lines(t("Based on"), f.basis)])));
}

// Report

async function report(c) {
  const text = await getText(`${c.base}/report?format=markdown&language=${language}`);
  const name = fileName(c.site.name);
  return [
    h("div", { class: "row no-print" },
      button(t("Print or save as PDF"), () => window.print(), "main"),
      button(t("Download Markdown"), () => download(`${name}.md`, text, "text/markdown")),
      button(t("Download JSON"), async () => download(`${name}-report.json`,
        JSON.stringify(await get(`${c.base}/report`), null, 2), "application/json"))),
    renderMarkdown(text, language),
  ];
}
