// One site: its boundary, data, scenarios, analyses, findings, and report.

import { all, choices, get, getText, patch, post } from "./api.js";
import { boundaryInput, readSamples } from "./boundary.js";
import { button, degrees, download, facts, fileName, h, invalidBanner, moment, notify, number, problem, quantity,
  shown, syntheticBanner, table, tag, uncertainty, unit, words } from "./dom.js";
import { climateChart, plan, polygonsOf, sampleTime, sunDiagram } from "./draw.js";
import { evidenceField, form, saveChanges, section, standard } from "./forms.js";
import { renderMarkdown } from "./markdown.js";

const SECTIONS = [["", "Overview"], ["boundary", "Boundary"], ["data", "Data"],
  ["scenarios", "Scenarios"], ["analysis", "Analysis"], ["findings", "Findings"], ["report", "Report"]];

export async function sitePage([id, name = "", detail], reload) {
  const base = `/sites/${id}`;
  const site = await get(base);
  const [project, evidence] = await Promise.all([
    get(`/projects/${site.project_id}`), all(`/projects/${site.project_id}/evidence`),
  ]);
  const context = { id, base, site, project, evidence: evidence.items, detail, reload,
    sources: (ids) => ids.map((e) => evidence.items.find((x) => x.id === e)?.source_name ?? e).join(", ") };
  const show = { "": overview, boundary, data, scenarios, analysis, findings, report }[name];
  if (!show) throw Object.assign(new Error("This page does not exist."), { fields: [] });
  return {
    trail: [[project.name, `#/project/${project.id}`]],
    title: site.name,
    content: h("div", { class: "stack" },
      h("h1", { dir: "auto" }, site.name),
      h("div", { class: "site" },
        h("nav", { class: "sections", "aria-label": "Site" }, SECTIONS.map(([key, label]) =>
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
    return plan(polygonsOf(geometry), true, "Plan of the site boundary, north at the top");
  } catch (error) {
    return h("div", { class: "tight" },
      h("p", { class: "soft" }, "The boundary cannot be drawn on a north-up plan."), problem(error));
  }
}

const newestFirst = (boundaries) => [...boundaries].sort((a, b) => b.revision - a.revision);

// Overview

const WHERE = { site_boundary: "boundary", location: "", time_zone: "", climate_series: "data",
  scenarios: "scenarios", elevation: "data", ground_slope: "data", groundwater_depth: "data" };

const itemName = (name) => (name.startsWith("series:") ? `Climate series: ${name.slice(7)}`
  : name.startsWith("evidence:") ? `Source: ${name.slice(9)}` : words(name));

async function overview(c) {
  const [boundaries, assessment] = await Promise.all([
    all(`${c.base}/boundaries`), get(`${c.base}/data-assessment`),
  ]);
  const [newest] = newestFirst(boundaries.items);
  const measures = newest?.verification.measures;
  const { location } = c.site;
  const editor = section("Edit site", await siteForm(c));
  return [
    newest?.classification === "synthetic" ? syntheticBanner("The boundary does not describe a real site. Do not use it.") : null,
    invalidBanner(boundaries.invalid),
    h("div", { class: "split" },
      h("div", { class: "stack" },
        await currentPlan(c.base, boundaries.items) ?? h("div", { class: "empty" },
          h("h2", {}, "No boundary yet"),
          h("p", {}, "Most analyses need the outline of the site. Load a GeoJSON file or type the corners."),
          h("a", { class: "button main", href: `#/site/${c.id}/boundary` }, "Add boundary")),
        measures ? h("div", { class: "figures" },
          h("div", {}, h("b", {}, quantity(measures.area)), "area"),
          h("div", {}, h("b", {}, quantity(measures.perimeter)), "perimeter")) : null,
        facts([
          ["Where", c.site.location_description],
          ["Coordinates", location
            ? `${degrees(location.latitude)}, ${degrees(location.longitude)} (${words(c.site.location_classification).toLowerCase()})`
            : null],
          ["Time zone", c.site.time_zone],
        ])),
      h("div", { class: "tight" },
        h("h2", {}, "What is known"),
        h("p", { class: "soft" },
          `${assessment.required_present} of ${assessment.required_total} required inputs are in place.`),
        h("ul", { class: "list" }, assessment.items.map((item) => h("li", { class: "tight" },
          h("div", { class: "head" },
            h("strong", {}, item.name in WHERE && WHERE[item.name]
              ? h("a", { href: `#/site/${c.id}/${WHERE[item.name]}` }, itemName(item.name))
              : itemName(item.name)),
            tag(item.required || item.state !== "missing" ? item.state : "optional",
              item.state === "missing" && !item.required ? "Missing, optional" : words(item.state))),
          h("span", { class: "soft small" }, item.explanation)))))),
    editor,
  ];
}

async function siteForm(c) {
  const { site } = c;
  const fields = [
    { name: "name", label: "Name", required: true, value: site.name },
    { name: "location_description", label: "Where it is", value: site.location_description },
    { name: "time_zone", label: "Time zone", value: site.time_zone, example: "Europe/Berlin" },
    { name: "latitude", label: "Latitude", type: "number", value: site.location?.latitude,
      help: "WGS 84, in degrees. North is positive." },
    { name: "longitude", label: "Longitude", type: "number", value: site.location?.longitude,
      help: "East is positive." },
    { name: "location_classification", label: "How the location is known", type: "choice", required: true,
      options: await choices("Classification"), value: site.location_classification },
    evidenceField(c.evidence, "location_evidence_ids", site.location_evidence_ids),
  ];
  return form(fields, "Save", ({ latitude, longitude, ...values }) => {
    if ((latitude === null) !== (longitude === null)) {
      throw Object.assign(new Error("Enter both latitude and longitude, or neither."), { fields: [] });
    }
    const location = latitude === null ? null : { latitude, longitude };
    return saveChanges(site, { ...values, location }, (body) => patch(c.base, body), c.reload);
  });
}

// Boundary

const flags = (list) => list.length
  ? h("ul", { class: "small" }, list.map((f) => h("li", {}, h("strong", {}, `${words(f.code)}: `), f.explanation)))
  : null;

function verification(v) {
  const m = v.measures;
  return [
    facts([
      ["Coordinate system", v.crs_name ?? "Unknown"],
      m && ["Area", quantity(m.area)],
      m && ["Perimeter", quantity(m.perimeter)],
      m && ["Centre", `${degrees(m.centroid.latitude)}, ${degrees(m.centroid.longitude)}`],
      m && ["Direction of the long side", m.long_axis_bearing === null
        ? "Not clear for this shape" : `${number(m.long_axis_bearing)}° from north`],
    ]),
    flags(v.flags),
  ];
}

async function boundary(c) {
  const list = await all(`${c.base}/boundaries`);
  const [current, ...older] = newestFirst(list.items);
  const checked = h("div", { "aria-live": "polite" });
  const input = form([
    { name: "file", label: "GeoJSON file", type: "file", accept: ".geojson,.json" },
    { name: "corners", label: "Or type the corners", type: "area", rows: 5, code: true,
      example: "9.0000, 51.4500\n9.0012, 51.4500\n9.0012, 51.4505",
      help: "One corner per line: x, y. For latitude and longitude, write longitude first." },
    { name: "crs", label: "Coordinate system", value: "EPSG:4326",
      help: "EPSG:4326 is latitude and longitude. A survey plan names its own, such as EPSG:25832. " +
        "Leave it empty if you do not know it." },
    { name: "classification", label: "How it is known", type: "choice", required: true,
      options: await choices("Classification"), value: "unknown" },
    { name: "uncertainty", label: "Position uncertainty", type: "quantity", units: ["m", "cm", "mm"],
      help: "Standard uncertainty of each coordinate. Fill it in only if the source states it." },
    evidenceField(c.evidence),
  ], "Save boundary", async (values, action) => {
    const geojson = await boundaryInput(values);
    const { crs } = values;
    if (action === "check") {
      const result = await post("/boundaries/validate", { geojson, crs });
      const m = result.measures;
      checked.replaceChildren(h("div", { class: "stack" },
        h("h3", {}, "Check only, not saved yet"),
        m ? null : h("p", {}, "The shape is valid, but it has no measures without a coordinate system."),
        ...verification(result).filter(Boolean)));
      checked.scrollIntoView({ block: "nearest" });
      return;
    }
    await post(`${c.base}/boundaries`, { geojson, crs, classification: values.classification,
      evidence_ids: values.evidence_ids, position_uncertainty: standard(values.uncertainty) });
    notify("Boundary saved.");
    await c.reload();
  }, [h("button", { type: "submit", value: "check" }, "Check without saving")]);
  return [
    invalidBanner(list.invalid),
    current ? [
      h("div", { class: "head" }, h("h2", {}, "Current boundary"),
        h("div", { class: "row" }, tag(current.verification.status), tag(current.classification),
          button("Download GeoJSON", async () => {
            const feature = await get(`${c.base}/boundary.geojson`);
            download(`${fileName(c.site.name)}.geojson`, JSON.stringify(feature, null, 2), "application/geo+json");
          }))),
      h("div", { class: "split" }, await currentPlan(c.base, list.items),
        h("div", { class: "tight" }, verification(current.verification), facts([
          ["Position uncertainty", uncertainty(current.position_uncertainty)],
          ["Sources", c.sources(current.evidence_ids) || null],
          ["Saved", `${moment(current.created_at)}, revision ${current.revision}`],
        ]))),
    ] : null,
    section(current ? "Replace the boundary" : "Add a boundary",
      h("div", { class: "stack" },
        current ? h("p", {}, "The present boundary is kept as an older revision. Results that used it " +
          "become out of date.") : null, input, checked), !current),
    older.length ? section(`Older revisions (${older.length})`, table(
      ["Revision", "Saved", "Classification", "Area"], older.map((b) => [b.revision, moment(b.created_at),
        tag(b.classification), shown(b.verification.measures?.area)]), "Older revisions")) : null,
  ];
}

// Data

const CLIMATE_UNITS = ["degC", "degF", "K", "%", "m/s", "km/h", "W/m2", "mm", "m"].map((u) => [u, unit(u)]);

async function data(c) {
  const [observations, climate, assumptions, properties, classes, units, confidence, impact, variables,
    statistics] = await Promise.all([
    all(`${c.base}/observations`), all(`${c.base}/climate-series`), all(`${c.base}/assumptions`),
    ...["ObservedProperty", "Classification", "Unit", "Confidence", "Impact", "ClimateVariable",
      "SampleStatistic"].map(choices)]);
  const classification = { name: "classification", label: "How it is known", type: "choice", required: true,
    options: classes };
  const post_ = (path, message) => async (body) => {
    await post(`${c.base}/${path}`, body);
    notify(message);
    await c.reload();
  };
  const observe = form([
    { name: "observed_property", label: "What", type: "choice", required: true, options: properties },
    { name: "value", label: "Value", type: "quantity", units: ["m", "deg", "degC", "m/s", "%", "K", "ft"] },
    classification,
    { name: "uncertainty", label: "Standard uncertainty", type: "quantity",
      units: ["m", "deg", "K", "m/s", "%"], help: "Only if the source states it. For temperatures in K." },
    { name: "method", label: "Method", help: "Needed for measured and observed values." },
    { name: "observed_at", label: "When (UTC)", type: "utc", help: "Needed for measured and observed values." },
    { name: "statement", label: "Description", type: "area", rows: 2,
      help: "For something that has no number." },
    evidenceField(c.evidence),
  ], "Add observation", ({ uncertainty: u, ...values }) =>
    post_("observations", "Observation added.")({ ...values, uncertainty: standard(u) }));
  const assume = form([
    { name: "description", label: "What is assumed", required: true, wide: true },
    { name: "reason", label: "Why", required: true, wide: true },
    { name: "origin", label: "Who assumes it", required: true, help: "A role, not a personal name." },
    { name: "value", label: "Value", type: "quantity", units },
    { name: "confidence", label: "Confidence", type: "choice", required: true, options: confidence,
      value: "not_stated" },
    { name: "impact", label: "Impact if it is wrong", type: "choice", required: true, options: impact,
      value: "not_assessed" },
    evidenceField(c.evidence),
    { name: "synthetic", label: "This is invented for an example", type: "check" },
  ], "Add assumption", post_("assumptions", "Assumption added."));
  const measure = form([
    { name: "name", label: "Name", required: true },
    { name: "variable", label: "Variable", type: "choice", required: true, options: variables },
    { name: "statistic", label: "Each sample is", type: "choice", required: true, options: statistics },
    { name: "unit", label: "Unit", type: "choice", required: true,
      options: CLIMATE_UNITS },
    { name: "start", label: "Start of the first sample", type: "datetime-local", required: true },
    { name: "offset", label: "UTC offset of the start", value: "+00:00", required: true,
      help: "Such as +01:00. Climate data normally keeps one offset all year." },
    { name: "interval_minutes", label: "Minutes between samples", type: "number", required: true, value: 60 },
    { name: "measurement_location", label: "Where it was measured", required: true,
      help: "Data from a station elsewhere is marked as such." },
    classification,
    { name: "values", label: "Samples", type: "area", rows: 6, required: true, code: true,
      help: "One per line, or separated by commas or semicolons. Leave a line empty for a missing sample." },
    evidenceField(c.evidence),
  ], "Add climate series", ({ offset, start, values, ...rest }) => {
    if (!/^[+-]\d\d:\d\d$/.test(offset)) {
      throw Object.assign(new Error("Write the UTC offset like +01:00."), { fields: [] });
    }
    const time = start.length === 16 ? `${start}:00` : start;
    return post_("climate-series", "Climate series added.")(
      { ...rest, start: time + offset, values: readSamples(values) });
  });
  const needText = async (file) => {
    if (!file) throw Object.assign(new Error("Choose a file."), { fields: [] });
    return file.text();
  };
  const weather = form([
    { name: "file", label: "Weather file (EPW)", type: "file", accept: ".epw" },
    { ...classification, help: "A typical year (TMY) is modelled or estimated, not measured." },
    { name: "nominal_year", label: "Nominal year", type: "number",
      help: "Only for a typical year. It labels the hours; choose one that is not a leap year." },
    evidenceField(c.evidence),
  ], "Import weather file", async ({ file, ...values }) =>
    post_("climate-files/epw", "Weather file imported.")({ ...values, content: await needText(file) }));
  const tableFile = form([
    { name: "file", label: "Table (CSV)", type: "file", accept: ".csv,.txt,.tsv" },
    { name: "time_column", label: "Column with the times", required: true,
      help: "The name in the header line. Times look like 2026-01-31T14:00." },
    { name: "value_column", label: "Column with the samples", required: true },
    { name: "utc_offset", label: "UTC offset of the times", example: "+01:00",
      help: "Only if the times in the file state none." },
    { name: "name", label: "Name", required: true },
    { name: "variable", label: "Variable", type: "choice", required: true, options: variables },
    { name: "statistic", label: "Each sample is", type: "choice", required: true, options: statistics },
    { name: "unit", label: "Unit", type: "choice", required: true, options: CLIMATE_UNITS },
    { name: "measurement_location", label: "Where it was measured", required: true },
    classification, evidenceField(c.evidence),
  ], "Import table", async ({ file, ...values }) =>
    post_("climate-files/csv", "Table imported.")({ ...values, content: await needText(file) }));
  return [
    invalidBanner([...observations.invalid, ...climate.invalid, ...assumptions.invalid]),
    h("div", { class: "tight" }, h("h2", {}, "Observations"),
      h("p", { class: "soft" }, "Single facts about the site. Records are kept as they are. To correct one, add a new one.")),
    observations.items.length ? table(["What", "Value", "Uncertainty", "Known as", "Sources"],
      observations.items.map((o) => [words(o.observed_property),
        [o.value === null ? null : shown(o.value), o.statement && h("div", {}, o.statement),
          o.observed_at && h("div", { class: "soft small" }, moment(o.observed_at))],
        uncertainty(o.uncertainty), tag(o.classification), c.sources(o.evidence_ids) || "None"]),
      "Observations") : null,
    section("Add an observation", observe),
    h("h2", {}, "Assumptions"),
    assumptions.items.length
      ? h("ul", { class: "list" }, assumptions.items.map((a) => assumption(c, a)))
      : h("p", { class: "soft" }, "None recorded. Write down what is taken for granted, so that it can be checked."),
    section("Add an assumption", assume),
    h("h2", {}, "Climate"),
    climate.items.map((series) => climateSeries(c, series)),
    climate.items.length ? null : h("p", { class: "soft" }, "No climate series yet."),
    section("Import a weather file (EPW)", weather),
    section("Import a table (CSV)", tableFile),
    section("Type a climate series", measure),
  ];
}

function assumption(c, a) {
  const send = (status, note) => post(`/assumptions/${a.id}/review`,
    { status, note, expected_version: a.version }).then(() => {
    notify("Review saved.");
    return c.reload();
  });
  return h("li", { class: "tight" },
    h("div", { class: "head" }, h("h3", {}, a.description),
      h("div", { class: "row" }, tag(a.review_status), a.synthetic ? tag("synthetic") : null)),
    h("p", {}, a.reason),
    a.value ? h("p", {}, `Value: ${quantity(a.value)}`) : null,
    h("p", { class: "soft small" }, `Assumed by ${a.origin}. Confidence: ${words(a.confidence).toLowerCase()}. ` +
      `Impact: ${words(a.impact).toLowerCase()}.${a.review_note ? ` Review: ${a.review_note}` : ""}`),
    h("details", {}, h("summary", {}, "Review"), form([
      { name: "status", label: "Result", type: "choice", required: true, value: a.review_status,
        options: ["unreviewed", "accepted", "rejected"] },
      { name: "note", label: "Note", value: a.review_note },
    ], "Save review", ({ status, note }) => send(status, note))));
}

function climateSeries(c, series) {
  const limit = 500;
  return h("div", { class: "tight" },
    h("div", { class: "head" }, h("h3", {}, series.name), tag(series.classification)),
    climateChart(series),
    facts([
      ["Samples", `${words(series.variable)}, ${words(series.statistic).toLowerCase()}, every ` +
        `${number(series.interval_minutes)} minutes`],
      ["Period", `${moment(series.start)} to ${moment(series.end)}`],
      ["Complete", `${number(series.completeness * 100)} %`],
      ["Measured at", series.measurement_location],
      ["Uncertainty", uncertainty(series.uncertainty)],
      ["Sources", c.sources(series.evidence_ids) || null],
    ]),
    h("details", {}, h("summary", {}, "Samples as a table"),
      series.values.length > limit
        ? h("p", { class: "soft" }, `The first ${limit} of ${series.values.length} samples. The project export has all.`)
        : null,
      table(["Start", unit(series.unit)], series.values.slice(0, limit).map((v, i) =>
        [moment(sampleTime(series, i)), v === null ? "Missing" : number(v)]), series.name)));
}

// Scenarios

const PARAMETERS = [
  ["building_length", "Building length", ["m", "ft"]], ["building_width", "Building width", ["m", "ft"]],
  ["floor_count", "Number of floors", ["count"]],
  ["floor_to_floor_height", "Floor-to-floor height", ["m", "cm", "ft"]],
  ["main_facade_azimuth", "Direction of the main facade", ["deg"], "Clockwise from north: 90 is east, 180 is south."],
  ["window_height", "Window height", ["m", "cm", "ft"]], ["overhang_depth", "Overhang depth", ["m", "cm", "ft"]],
];

async function scenarios(c) {
  const list = await all(`${c.base}/scenarios`);
  const create = form([
    { name: "name", label: "Name", required: true },
    { name: "building_use", label: "Use of the building" },
    { name: "description", label: "Description", wide: true },
    ...PARAMETERS.map(([name, label, units, help]) => ({ name, label, type: "quantity", units, help })),
    { name: "tolerance", label: "Standard uncertainty of the lengths", type: "quantity", units: ["m", "cm", "mm"],
      help: "Applies to every length above. Fill it in only if it is known." },
    { name: "reason", label: "Why these values", required: true, wide: true,
      help: "Stored with every value, for example: first sketch of the architect." },
    { name: "synthetic", label: "This is invented for an example", type: "check" },
  ], "Add scenario", async ({ name, building_use, description, tolerance, reason, synthetic, ...values }) => {
    const lengths = new Set(["m", "cm", "ft"]);
    const parameters = Object.entries(values).filter(([, value]) => value).map(([key, value]) => ({
      name: key, value, reason, uncertainty: standard(lengths.has(value.unit) ? tolerance : null) }));
    const made = await post(`${c.base}/scenarios`, { name, building_use, description, synthetic, parameters });
    notify(`Scenario "${made.name}" added.`);
    await c.reload();
  });
  return [
    invalidBanner(list.invalid),
    h("div", { class: "tight" }, h("h2", {}, "Scenarios"),
      h("p", { class: "soft" }, "Simple building blocks to compare. A scenario stays as it is, so its results stay " +
        "valid. For another idea, add another scenario.")),
    list.items.map((item) => h("div", { class: "tight" },
      h("div", { class: "head" }, h("h3", {}, item.name),
        h("div", { class: "row" }, item.synthetic ? tag("synthetic") : null,
          button("Analyse", async () => {
            const run = await post(`${c.base}/analyses`, { scenario_id: item.id });
            location.hash = `#/site/${c.id}/analysis/${run.id}`;
          }))),
      item.description ? h("p", {}, item.description) : null,
      table(["Parameter", "Value", "Uncertainty", "Reason"], item.parameters.map((p) =>
        [words(p.name), quantity(p.value), uncertainty(p.uncertainty), p.reason]), item.name))),
    section("Add a scenario", create, !list.items.length),
    list.items.length > 1
      ? h("section", { class: "stack" }, h("h2", {}, "Compare"), await comparison(c, list.items)) : null,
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
    h("span", {}, `${words(criterion.indicator)}, weight ${criterion.weight}: from ${quantity(criterion.worst)} ` +
      `(worst) to ${quantity(criterion.best)} (best). ${criterion.rationale}`),
    button("Remove", () => {
      criteria.splice(index, 1);
      refresh();
    }))));
  const add = form([
    { name: "indicator", label: "Result", type: "choice", required: true,
      options: [...indicators].filter(([, u]) => u).map(([i, u]) => [i, `${words(i)} (${unit(u) || "ratio"})`]) },
    { name: "weight", label: "Weight", type: "number", required: true, value: 1 },
    { name: "worst", label: "Value that scores 0", type: "number", required: true },
    { name: "best", label: "Value that scores 1", type: "number", required: true },
    { name: "rationale", label: "Why it matters", required: true, wide: true },
  ], "Add criterion", (values, _, node) => {
    const code = indicators.get(values.indicator);
    criteria.push({ ...values, worst: { magnitude: values.worst, unit: code },
      best: { magnitude: values.best, unit: code } });
    refresh();
    node.reset();
  });
  const run = form([
    { name: "scenario_ids", label: "Scenarios", type: "checks", options: [...names], value: [...names.keys()] },
    { name: "baseline", label: "Compare against", type: "choice", required: true, options: [...names],
      value: items[0].id },
  ], "Compare", async ({ scenario_ids, baseline }) => {
    const others = scenario_ids.filter((x) => x !== baseline);
    const answer = await post(`${c.base}/scenario-comparisons`,
      { scenario_ids: [baseline, ...others], criteria });
    result.replaceChildren(...compared(answer, names).filter(Boolean));
  });
  return [
    h("p", {}, "The comparison uses the newest results of each scenario. Analyse the scenarios first."),
    h("details", { class: "panel" }, h("summary", {}, "Score with your own criteria (optional)"),
      h("div", { class: "stack" }, h("p", {}, "The weights and limits are your judgement. The score only repeats them " +
        "in numbers."), chosen, add)),
    run, result,
  ];
}

function compared(answer, names) {
  const heads = answer.scenarios.map((x) => names.get(x.scenario_id) ?? x.scenario_name);
  return [
    answer.contains_synthetic_data ? syntheticBanner("This comparison uses invented values. Do not use it.") : null,
    answer.notes.length ? h("ul", {}, answer.notes.map((n) => h("li", {}, n))) : null,
    answer.scores.length ? table(["Scenario", "Score, 0 to 1", "Parts"], answer.scores.map((x) =>
      [names.get(x.scenario_id), x.total === null
        ? `No score. Missing: ${x.missing_criteria.map(words).join(", ")}` : number(x.total),
      x.parts.map((p) => `${words(p.indicator)} ${p.score === null ? "missing" : number(p.score)}`).join(", ")]),
    "Scores") : null,
    answer.weight_sensitivity.some((w) => w.order_changes)
      ? h("p", {}, h("strong", {}, "The order depends on the weights. "), "It changes if " +
        answer.weight_sensitivity.filter((w) => w.order_changes)
          .map((w) => `the weight of ${words(w.indicator).toLowerCase()} is multiplied by ${number(w.factor)}`)
          .join(", or if ") + ".")
      : answer.weight_sensitivity.length ? h("p", {}, "The order stays the same with the changed weights that were tried.") : null,
    table(["Result", ...heads, "Comparable"], answer.rows.map((row) => [
      [words(row.indicator), row.subject ? h("div", { class: "soft small" }, words(row.subject)) : null],
      ...row.cells.map((cell) => [
        cell.value === null ? h("span", { class: "soft" }, cell.note ?? "No result") : shown(cell.value),
        cell.difference_from_baseline ? h("div", { class: "soft small" },
          `Difference ${cell.difference_from_baseline.magnitude > 0 ? "+" : ""}${quantity(cell.difference_from_baseline)}`) : null,
        cell.uncertainty?.kind === "standard"
          ? h("div", { class: "soft small" }, `Uncertainty ${quantity(cell.uncertainty.value)} (standard)`) : null]),
      [tag(row.comparability), row.comparability === "comparable" ? null
        : h("div", { class: "soft small" }, row.explanation)],
    ]), "Comparison of scenarios"),
  ];
}

// Analysis

async function analysis(c) {
  const [runs, history, methods, options] = await Promise.all([
    get(`${c.base}/analyses?limit=20`), get(`${c.base}/analysis-history`), get("/analysis-methods"),
    all(`${c.base}/scenarios`)]);
  const names = new Map(options.items.map((x) => [x.id, x.name]));
  const titles = new Map(methods.map((m) => [m.id, m.name]));
  const validity = new Map(history.map((x) => [x.execution_id, x]));
  const started = [...new Map(history.map((x) => [x.run_id, x])).values()].reverse();
  const id = c.detail ?? started[0]?.run_id;
  const run = id ? runs.items.find((r) => r.id === id) ?? await get(`/analyses/${id}`) : null;
  const start = form([
    { name: "scenario_id", label: "Scenario", type: "choice", empty: "None, only the site", options: [...names] },
    { name: "local_instant", label: "Sun position at", type: "datetime-local",
      help: c.site.time_zone ? `Clock time in ${c.site.time_zone}.` : "Set the time zone of the site first." },
    { name: "day", label: "Sunrise and sunset on", type: "date" },
    { name: "heating_base", label: "Heating base temperature", type: "quantity", units: ["degC", "K", "degF"],
      help: "For heating degree days." },
    { name: "cooling_base", label: "Cooling base temperature", type: "quantity", units: ["degC", "K", "degF"] },
    { name: "method_ids", label: "Methods", type: "checks", options: methods.map((m) => [m.id, m.name]),
      help: "Choose none to run all of them. A method without its inputs says what is missing." },
  ], "Run analysis", async (values) => {
    const made = await post(`${c.base}/analyses`,
      { ...values, method_ids: values.method_ids.length ? values.method_ids : null });
    notify("Analysis finished.");
    location.hash = `#/site/${c.id}/analysis/${made.id}`;
  });
  return [
    invalidBanner(runs.invalid_records),
    section("Run an analysis", start, !run),
    run ? oneRun(c, run, titles, names, validity) : h("p", { class: "soft" }, "No analysis has been run yet."),
    started.length > 1 ? section(`All runs (${started.length})`, h("ul", { class: "list" }, started.map((x) =>
      h("li", { class: "head" },
        h("a", { href: `#/site/${c.id}/analysis/${x.run_id}`, "aria-current": x.run_id === id ? "true" : null },
          moment(x.executed_at)), h("span", {}, names.get(x.scenario_id) ?? "Site only"))))) : null,
    await sunSection(c),
    section("About the methods", h("div", { class: "stack" }, methods.map((m) => h("div", { class: "tight" },
      h("h3", {}, `${m.name} ${m.version}`), h("p", {}, m.description),
      facts([["Needs", m.required_inputs.map(words).join(", ")], ["Applies to", m.applicability],
        ["Checked", `${words(m.validation_status)}. ${m.validation_note}`]]))))),
  ];
}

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
    h("div", { class: "tight" }, h("h2", {}, "Sun paths"),
      h("p", { class: "soft" }, `Direction and height of the sun, with a dot at each full hour in ${paths.time_zone}. ` +
        "The outer circle is the horizon. Terrain, buildings, and clouds are not included. " +
        "The path of 21 September is close to that of 21 March."),
      paths.classification === "synthetic" ? h("div", {}, tag("synthetic")) : null),
    sunDiagram(paths),
    h("details", {}, h("summary", {}, "Hours as a table"),
      table(["Time", ...paths.days.map((d) => d.day)], hours.map((time) => [time,
        ...paths.days.map((d) => {
          const p = d.points.find((x) => clock(x) === time);
          return p ? `${p.altitude.toFixed(1)}° high, ${p.azimuth.toFixed(1)}° from north` : "Below the horizon";
        })]), "Sun position at each hour")));
}

function oneRun(c, run, titles, names, validity) {
  const settings = run.parameters;
  // Methods with results first; those that lack an input explain what to add.
  const order = [...run.executions].sort((a, b) => (b.results.length > 0) - (a.results.length > 0));
  const stale = run.executions.filter((e) => validity.get(e.id)?.currency === "stale");
  return h("div", { class: "stack" },
    h("div", { class: "head" },
      h("div", { class: "tight" }, h("h2", {}, `Results of ${moment(run.executed_at)}`),
        h("p", { class: "soft" }, [names.get(run.scenario_id) ?? "Site only",
          settings.instant && `sun at ${moment(settings.instant)}`, settings.day && `day ${settings.day}`,
          settings.heating_base && `heating base ${quantity(settings.heating_base)}`,
          settings.cooling_base && `cooling base ${quantity(settings.cooling_base)}`].filter(Boolean).join(", "))),
      tag(run.status)),
    run.contains_synthetic_data ? syntheticBanner("These results use invented values. Do not use them.") : null,
    stale.length ? h("div", { class: "problem" }, h("strong", {}, "Some of these results are out of date."),
      h("p", {}, "An input or a method has changed since. Run the analysis again.")) : null,
    order.map((e) => execution(c, e, titles, validity.get(e.id))));
}

function execution(c, e, titles, state) {
  const reasons = [...new Set(e.results.filter((r) => r.uncertainty?.kind === "not_propagated")
    .map((r) => r.uncertainty.reason.replace(/^Not propagated: /, "")))];
  return h("div", { class: "tight" },
    h("div", { class: "head" }, h("h3", {}, titles.get(e.method_id) ?? words(e.method_id)),
      h("div", { class: "row" }, tag(e.status), state && e.results.length ? tag(state.currency) : null)),
    state?.reasons.length ? h("p", { class: "soft small" }, state.reasons.join(" ")) : null,
    e.blockers.length ? h("ul", {}, e.blockers.map((b) => h("li", {}, b.explanation))) : null,
    e.results.length ? table(["Result", "Value", "Uncertainty", "Based on"], e.results.map((r) => [
      [words(r.indicator), r.subject ? h("div", { class: "soft small" }, words(r.subject)) : null],
      /^(extent|centroid)_/.test(r.indicator) && r.value.unit === "deg"
        ? degrees(r.value.magnitude) : shown(r.value),
      uncertainty(r.uncertainty),
      [tag(r.classification), flags(r.flags.filter((f) => f.code !== "synthetic_input"))]]),
    titles.get(e.method_id) ?? e.method_id) : null,
    reasons.length ? h("p", { class: "soft small" }, `Not propagated: ${reasons.join(" ")}`) : null,
    e.results.length ? h("details", {}, h("summary", {}, "Inputs and limits"), facts([
      ["Inputs", e.inputs.map((i) => i.description).join(", ")],
      ["Sources", c.sources([...new Set(e.inputs.flatMap((i) => i.evidence_ids))]) || "None"],
      ["Method", `${e.method_id} ${e.method_version}`],
      ["Limits", h("ul", {}, e.limitations.map((l) => h("li", {}, l)))]])) : null);
}

// Findings

const GROUPS = [["constraint", "Constraints"], ["conflicting_evidence", "Contradictions"],
  ["critical_assumption", "Critical assumptions"], ["opportunity", "Opportunities"],
  ["trade_off", "Trade-offs"], ["indication", "Indications"], ["missing_information", "Missing information"],
  ["next_analysis", "Next analyses"], ["professional_review", "Needs a professional"]];

async function findings(c) {
  const support = await get(`${c.base}/decision-support`);
  return [
    h("div", { class: "tight" }, h("h2", {}, "Findings"),
      h("p", { class: "soft" }, "Fixed rules derive these from the stored records and current results. They support a " +
        "decision; they do not make one.")),
    support.contains_synthetic_data ? syntheticBanner("Do not use the findings that carry this mark.") : null,
    support.findings.length ? null : h("p", {}, "There are no findings yet. Add data and run an analysis."),
    GROUPS.map(([key, title]) => {
      const list = support.findings.filter((f) => f.category === key);
      return list.length ? h("div", { class: "tight" }, h("h3", {}, title),
        h("ul", { class: "list" }, list.map((f) => finding(c, f)))) : null;
    }),
  ];
}

function finding(c, f) {
  const lines = (title, list) => (list.length ? [title, h("ul", {}, list.map((x) => h("li", {}, x)))] : null);
  return h("li", { class: "tight" },
    h("div", { class: "head" }, h("strong", {}, f.statement.replace(/^[a-z]+(_[a-z]+)*(?=: )/, words)),
      h("div", { class: "row" }, f.depends_on_synthetic_data ? tag("synthetic") : null, tag("strength", words(f.strength)))),
    h("details", {}, h("summary", {}, "Why"), facts([
      ["Kind", words(f.kind)], ["Reason", f.rationale], lines("Would no longer hold if", f.invalidated_by),
      lines("Would improve it", f.would_improve), lines("Not known", f.unknowns.map(words)),
      f.evidence_ids.length ? ["Sources", c.sources(f.evidence_ids)] : null, lines("Based on", f.basis)])));
}

// Report

async function report(c) {
  const text = await getText(`${c.base}/report?format=markdown`);
  const name = fileName(c.site.name);
  return [
    h("div", { class: "row no-print" },
      button("Print or save as PDF", () => window.print(), "main"),
      button("Download Markdown", () => download(`${name}.md`, text, "text/markdown")),
      button("Download JSON", async () => download(`${name}-report.json`,
        JSON.stringify(await get(`${c.base}/report`), null, 2), "application/json"))),
    renderMarkdown(text),
  ];
}
