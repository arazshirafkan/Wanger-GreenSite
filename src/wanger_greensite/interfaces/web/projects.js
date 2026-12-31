// The list of projects, and one project with its sites, sources, and decisions.

import { listed, t } from "./language.js";
import { all, choices, get, patch, post, remove } from "./api.js";
import { button, download, facts, fileName, h, invalidBanner, moment, notify, number, tag, words } from "./dom.js";
import { evidenceField, form, moreFields, saveChanges, section } from "./forms.js";

const go = (hash) => {
  location.hash = hash;
};

const projectFields = async (project = {}) => [
  { name: "name", label: t("Name"), required: true, value: project.name },
  { name: "intended_use", label: t("Intended use"), value: project.intended_use, example: "residential" },
  { name: "project_type", label: t("Type"), type: "choice", empty: t("Not stated"),
    options: await choices("ProjectType"), value: project.project_type },
  { name: "country", label: t("Country"), value: project.country, help: t("Two letters, such as DE.") },
  { name: "region", label: t("Region"), value: project.region },
  { name: "description", label: t("Description"), type: "area", value: project.description },
];

async function importProject({ file }) {
  if (!file) throw Object.assign(new Error(t("Choose an exported project file.")), { fields: [] });
  let content;
  try {
    content = JSON.parse(await file.text());
  } catch {
    throw Object.assign(new Error(t("The file is not valid JSON.")), { fields: [] });
  }
  const project = await post("/projects/import", content);
  notify(t("Project imported."));
  go(`#/project/${project.id}`);
}

const tryDemo = () => button(t("Open a synthetic example"), async () => {
  const site = await post("/projects/demo");
  go(`#/site/${site.id}`);
});

export async function projectsPage() {
  const { items, invalid } = await all("/projects");
  const create = form(await projectFields(), t("Create project"), async (values) => {
    const project = await post("/projects", values);
    go(`#/project/${project.id}`);
  });
  return {
    trail: [],
    title: t("Projects"),
    content: h("div", { class: "stack" },
      h("div", { class: "head" },
        h("div", { class: "tight" }, h("h1", {}, t("Projects")),
          h("p", { class: "soft" }, t("Collect what is known about a building site, see what follows from it, and see what is still missing."))),
        items.length ? tryDemo() : null),
      invalidBanner(invalid),
      items.length
        ? h("ul", { class: "list" }, items.map((p) =>
            h("li", { class: "head" },
              h("div", { class: "tight" },
                h("a", { class: "title", href: `#/project/${p.id}`, dir: "auto" }, p.name),
                h("span", { class: "soft" },
                  listed([p.intended_use, p.region, p.country].filter(Boolean)) || t("No details yet"))),
              h("span", { class: "soft small" }, t`Changed ${moment(p.updated_at)}`))))
        : h("div", { class: "empty" },
            h("h2", {}, t("No projects yet")),
            h("p", {}, t("Create your first project below. To look around first, open the example. It is invented and marked as synthetic everywhere.")),
            tryDemo()),
      section(t("New project"), create, !items.length),
      section(t("Import a project"),
        form([{ name: "file", label: t("Exported project (JSON)"), type: "file", accept: ".json",
          help: t("It keeps its identifiers, so it cannot be imported twice.") }], t("Import"), importProject))),
  };
}

const evidenceFields = async (evidence) => [
  { name: "source_name", label: t("Name of the source"), required: true, example: t("Survey plan 12/2026") },
  { name: "evidence_type", label: t("Kind"), type: "choice", required: true,
    options: await choices("EvidenceType") },
  { name: "provider", label: t("Provider"), help: t("An organization or a role.") },
  { name: "reference", label: t("Reference"), help: t("A web address, a file number, or a title.") },
  { name: "published_at", label: t("Published at (UTC)"), type: "utc" },
  { name: "retrieved_at", label: t("Retrieved at (UTC)"), type: "utc" },
  { name: "terms", label: t("License or terms of use") },
  { name: "attribution", label: t("Required attribution") },
  { name: "confidence", label: t("Confidence"), type: "choice", value: "not_stated",
    required: true, options: await choices("Confidence") },
  { name: "spatial_coverage", label: t("Area that it covers") },
  { name: "quality_notes", label: t("Notes on quality"), type: "area" },
  { name: "synthetic", label: t("This is invented data, not about a real site"), type: "check" },
  moreFields([
    { name: "file", label: t("Source file"), type: "file", wide: true,
      help: t("The file stays on your computer. Its name, size, and SHA-256 checksum are stored, so that it can be recognized later.") },
    { name: "steps", label: t("Processing steps"), type: "area", rows: 3,
      help: t("What was done to the data before you entered it. One step per line, in order.") },
    { name: "observed_from", label: t("Data starts at (UTC)"), type: "utc" },
    { name: "observed_to", label: t("Data ends at (UTC)"), type: "utc" },
    { name: "dataset_version", label: t("Edition of the dataset"), help: t("For example a release number or date.") },
    { name: "resolution", label: t("Resolution"), help: t("For example: 1 m grid, or hourly.") },
    { name: "crs", label: t("Coordinate system"), code: true, example: "EPSG:25832" },
    { name: "original_units", label: t("Original units") },
    { name: "supersedes_id", label: t("Replaces the source"), type: "choice", empty: t("None"),
      options: evidence.map((e) => [e.id, e.source_name]) },
  ]),
];

/** Describe a file without sending it anywhere. */
async function describeFile(file) {
  if (!file) return null;
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  const sha256 = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return { name: file.name, media_type: file.type || null, size_bytes: file.size, sha256 };
}

const newEvidence = async (project, evidence, reload) =>
  form(await evidenceFields(evidence), t("Add source"), async ({ terms, attribution, file, steps, ...values }) => {
    if (attribution && !terms) {
      throw Object.assign(new Error(t("State the license or terms together with the attribution.")),
        { fields: [] });
    }
    await post(`/projects/${project.id}/evidence`,
      { ...values, license: terms ? { terms, attribution } : null, file: await describeFile(file),
        transformations: (steps ?? "").split("\n").map((x) => x.trim()).filter(Boolean)
          .map((description) => ({ description })) });
    notify(t("Source added."));
    await reload();
  });

const evidenceDetails = (e, names) => facts([
  [t("Provider"), e.provider], [t("Reference"), e.reference], [t("Terms"), e.license?.terms],
  e.license?.attribution && [t("Attribution"), e.license.attribution],
  [t("Confidence"), words(e.confidence)],
  e.spatial_coverage && [t("Covers"), e.spatial_coverage],
  e.retrieved_at && [t("Retrieved"), moment(e.retrieved_at)],
  e.published_at && [t("Published"), moment(e.published_at)],
  e.observed_from && [t("Data starts at (UTC)"), moment(e.observed_from)],
  e.observed_to && [t("Data ends at (UTC)"), moment(e.observed_to)],
  e.dataset_version && [t("Edition of the dataset"), e.dataset_version],
  e.resolution && [t("Resolution"), e.resolution],
  e.crs && [t("Coordinate system"), e.crs],
  e.original_units && [t("Original units"), e.original_units],
  e.supersedes_id && [t("Replaces the source"), names.get(e.supersedes_id) ?? e.supersedes_id],
  e.file && [t("File"), [e.file.name,
    e.file.size_bytes !== null && h("div", { class: "soft small" }, t`${number(e.file.size_bytes)} bytes`),
    e.file.sha256 && h("div", { class: "soft small" }, `SHA-256 ${e.file.sha256}`)]],
  e.transformations.length && [t("Processing steps"),
    h("ol", {}, e.transformations.map((s) => h("li", {}, s.description)))],
  e.quality_notes && [t("Notes"), e.quality_notes],
  [t("Added"), moment(e.created_at)],
]);

export async function projectPage([id], reload) {
  const base = `/projects/${id}`;
  const [project, sites, evidence, decisions] = await Promise.all([
    get(base), all(`${base}/sites`), all(`${base}/evidence`), all(`${base}/decisions`),
  ]);
  const scenarios = (await Promise.all(sites.items.map(async (site) =>
    (await all(`/sites/${site.id}/scenarios`)).items.map((c) => [c.id, `${site.name}: ${c.name}`])))).flat();
  const edit = form(await projectFields(project), t("Save"), (values) =>
    saveChanges(project, values, (body) => patch(base, body), reload));
  const site = form([
    { name: "name", label: t("Name"), required: true },
    { name: "location_description", label: t("Where it is"), help: t("In words. You can add coordinates later.") },
    { name: "time_zone", label: t("Time zone"), example: "Europe/Berlin",
      help: t("Needed to enter clock times for the sun.") },
  ], t("Add site"), async (values) => {
    const created = await post(`${base}/sites`, values);
    go(`#/site/${created.id}`);
  });
  const decide = form([
    { name: "decision", label: t("What was decided"), type: "area", required: true, rows: 2 },
    { name: "rationale", label: t("Why"), type: "area", required: true, rows: 2 },
    { name: "decided_by_role", label: t("Decided by"), required: true,
      help: t("A role, such as project architect. Do not enter a personal name.") },
    { name: "scenario_id", label: t("Scenario"), type: "choice", empty: t("None"), options: scenarios },
    evidenceField(evidence.items),
  ], t("Record decision"), async (values) => {
    await post(`${base}/decisions`, values);
    notify(t("Decision recorded."));
    await reload();
  });
  const erase = form([
    h("p", { class: "wide" }, t("This removes the project with all sites, sources, and results. It cannot be undone. Export the project first if you may need it.")),
    { name: "confirm", label: t("Type the project name to confirm"), required: true },
  ], t("Delete permanently"), async ({ confirm }) => {
    await remove(`${base}?confirm_name=${encodeURIComponent(confirm)}`);
    notify(t("Project deleted."));
    go("#/");
  });
  const scenarioNames = new Map(scenarios);
  const sourceNames = new Map(evidence.items.map((e) => [e.id, e.source_name]));
  return {
    trail: [],
    title: project.name,
    content: h("div", { class: "stack" },
      h("div", { class: "head" },
        h("div", { class: "tight" }, h("h1", { dir: "auto" }, project.name),
          project.description ? h("p", {}, project.description) : null,
          h("p", { class: "soft" },
            listed([project.intended_use, project.project_type && words(project.project_type),
              project.region, project.country].filter(Boolean)))),
        button(t("Export project"), async () => {
          const content = await get(`${base}/export`);
          download(`${fileName(project.name)}.json`, JSON.stringify(content, null, 2), "application/json");
        })),
      invalidBanner([...sites.invalid, ...evidence.invalid, ...decisions.invalid]),
      h("section", { class: "stack" }, h("h2", {}, t("Sites")),
        sites.items.length
          ? h("ul", { class: "list" }, sites.items.map((item) => h("li", { class: "tight" },
              h("a", { class: "title", href: `#/site/${item.id}`, dir: "auto" }, item.name),
              h("span", { class: "soft" }, item.location_description ?? t("No description of the location")))))
          : h("p", { class: "soft" }, t("Add the first site to start.")),
        section(t("Add a site"), site, !sites.items.length)),
      h("section", { class: "stack" },
        h("div", { class: "tight" }, h("h2", {}, t("Sources")),
          h("p", { class: "soft" }, t("Where the information comes from. Values refer to these, so that every result can be traced back."))),
        evidence.items.length
          ? h("ul", { class: "list" }, evidence.items.map((e) => h("li", {},
              h("details", {}, h("summary", {}, `${e.source_name} (${words(e.evidence_type).toLowerCase()}) `,
                e.synthetic ? tag("synthetic") : null), evidenceDetails(e, sourceNames)))))
          : null,
        section(t("Add a source"), await newEvidence(project, evidence.items, reload))),
      h("section", { class: "stack" }, h("h2", {}, t("Decisions")),
        decisions.items.length
          ? h("ul", { class: "list" }, decisions.items.map((d) => h("li", { class: "tight" },
              h("h3", {}, d.decision), h("p", {}, d.rationale),
              h("p", { class: "soft small" }, [`${d.decided_by_role}, ${moment(d.created_at)}`,
                d.scenario_id && scenarioNames.get(d.scenario_id),
                listed(d.evidence_ids.map((e) => sourceNames.get(e)))].filter(Boolean).join(". ")))))
          : h("p", { class: "soft" }, t("Record what was decided and why, so that it can be followed later.")),
        section(t("Record a decision"), decide)),
      h("section", { class: "stack" }, h("h2", {}, t("Settings")),
        section(t("Edit project"), edit), section(t("Delete project"), erase))),
  };
}
