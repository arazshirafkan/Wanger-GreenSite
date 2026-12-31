// The list of projects, and one project with its sites, sources, and decisions.

import { all, choices, get, patch, post, remove } from "./api.js";
import { button, download, facts, fileName, h, invalidBanner, moment, notify, tag, words } from "./dom.js";
import { evidenceField, form, saveChanges, section } from "./forms.js";

const go = (hash) => {
  location.hash = hash;
};

const projectFields = async (project = {}) => [
  { name: "name", label: "Name", required: true, value: project.name },
  { name: "intended_use", label: "Intended use", value: project.intended_use, example: "residential" },
  { name: "project_type", label: "Type", type: "choice", empty: "Not stated",
    options: await choices("ProjectType"), value: project.project_type },
  { name: "country", label: "Country", value: project.country, help: "Two letters, such as DE." },
  { name: "region", label: "Region", value: project.region },
  { name: "description", label: "Description", type: "area", value: project.description },
];

async function importProject({ file }) {
  if (!file) throw Object.assign(new Error("Choose an exported project file."), { fields: [] });
  let content;
  try {
    content = JSON.parse(await file.text());
  } catch {
    throw Object.assign(new Error("The file is not valid JSON."), { fields: [] });
  }
  const project = await post("/projects/import", content);
  notify("Project imported.");
  go(`#/project/${project.id}`);
}

const tryDemo = () => button("Open a synthetic example", async () => {
  const site = await post("/projects/demo");
  go(`#/site/${site.id}`);
});

export async function projectsPage() {
  const { items, invalid } = await all("/projects");
  const create = form(await projectFields(), "Create project", async (values) => {
    const project = await post("/projects", values);
    go(`#/project/${project.id}`);
  });
  return {
    trail: [],
    title: "Projects",
    content: h("div", { class: "stack" },
      h("div", { class: "head" },
        h("div", { class: "tight" }, h("h1", {}, "Projects"),
          h("p", { class: "soft" }, "Collect what is known about a building site, see what follows " +
            "from it, and see what is still missing.")),
        items.length ? tryDemo() : null),
      invalidBanner(invalid),
      items.length
        ? h("ul", { class: "list" }, items.map((p) =>
            h("li", { class: "head" },
              h("div", { class: "tight" },
                h("a", { class: "title", href: `#/project/${p.id}`, dir: "auto" }, p.name),
                h("span", { class: "soft" },
                  [p.intended_use, p.region, p.country].filter(Boolean).join(", ") || "No details yet")),
              h("span", { class: "soft small" }, `Changed ${moment(p.updated_at)}`))))
        : h("div", { class: "empty" },
            h("h2", {}, "No projects yet"),
            h("p", {}, "Create your first project below. To look around first, open the example. " +
              "It is invented and marked as synthetic everywhere."),
            tryDemo()),
      section("New project", create, !items.length),
      section("Import a project",
        form([{ name: "file", label: "Exported project (JSON)", type: "file", accept: ".json",
          help: "It keeps its identifiers, so it cannot be imported twice." }], "Import", importProject))),
  };
}

const evidenceFields = async () => [
  { name: "source_name", label: "Name of the source", required: true, example: "Survey plan 12/2026" },
  { name: "evidence_type", label: "Kind", type: "choice", required: true,
    options: await choices("EvidenceType") },
  { name: "provider", label: "Provider", help: "An organization or a role." },
  { name: "reference", label: "Reference", help: "A web address, a file number, or a title." },
  { name: "published_at", label: "Published at (UTC)", type: "utc" },
  { name: "retrieved_at", label: "Retrieved at (UTC)", type: "utc" },
  { name: "terms", label: "License or terms of use" },
  { name: "attribution", label: "Required attribution" },
  { name: "confidence", label: "Confidence", type: "choice", value: "not_stated",
    required: true, options: await choices("Confidence") },
  { name: "spatial_coverage", label: "Area that it covers" },
  { name: "quality_notes", label: "Notes on quality", type: "area" },
  { name: "synthetic", label: "This is invented data, not about a real site", type: "check" },
];

const newEvidence = async (project, reload) =>
  form(await evidenceFields(), "Add source", async ({ terms, attribution, ...values }) => {
    if (attribution && !terms) {
      throw Object.assign(new Error("State the license or terms together with the attribution."),
        { fields: [] });
    }
    await post(`/projects/${project.id}/evidence`,
      { ...values, license: terms ? { terms, attribution } : null });
    notify("Source added.");
    await reload();
  });

const evidenceDetails = (e) => facts([
  ["Provider", e.provider], ["Reference", e.reference], ["Terms", e.license?.terms],
  e.license?.attribution && ["Attribution", e.license.attribution],
  ["Confidence", words(e.confidence)],
  e.spatial_coverage && ["Covers", e.spatial_coverage],
  e.retrieved_at && ["Retrieved", moment(e.retrieved_at)],
  e.published_at && ["Published", moment(e.published_at)],
  e.file && ["File", e.file.name],
  e.quality_notes && ["Notes", e.quality_notes],
  ["Added", moment(e.created_at)],
]);

export async function projectPage([id], reload) {
  const base = `/projects/${id}`;
  const [project, sites, evidence, decisions] = await Promise.all([
    get(base), all(`${base}/sites`), all(`${base}/evidence`), all(`${base}/decisions`),
  ]);
  const scenarios = (await Promise.all(sites.items.map(async (site) =>
    (await all(`/sites/${site.id}/scenarios`)).items.map((c) => [c.id, `${site.name}: ${c.name}`])))).flat();
  const edit = form(await projectFields(project), "Save", (values) =>
    saveChanges(project, values, (body) => patch(base, body), reload));
  const site = form([
    { name: "name", label: "Name", required: true },
    { name: "location_description", label: "Where it is", help: "In words. You can add coordinates later." },
    { name: "time_zone", label: "Time zone", example: "Europe/Berlin",
      help: "Needed to enter clock times for the sun." },
  ], "Add site", async (values) => {
    const created = await post(`${base}/sites`, values);
    go(`#/site/${created.id}`);
  });
  const decide = form([
    { name: "decision", label: "What was decided", type: "area", required: true, rows: 2 },
    { name: "rationale", label: "Why", type: "area", required: true, rows: 2 },
    { name: "decided_by_role", label: "Decided by", required: true,
      help: "A role, such as project architect. Do not enter a personal name." },
    { name: "scenario_id", label: "Scenario", type: "choice", empty: "None", options: scenarios },
    evidenceField(evidence.items),
  ], "Record decision", async (values) => {
    await post(`${base}/decisions`, values);
    notify("Decision recorded.");
    await reload();
  });
  const erase = form([
    h("p", { class: "wide" }, "This removes the project with all sites, sources, and results. " +
      "It cannot be undone. Export the project first if you may need it."),
    { name: "confirm", label: "Type the project name to confirm", required: true },
  ], "Delete permanently", async ({ confirm }) => {
    await remove(`${base}?confirm_name=${encodeURIComponent(confirm)}`);
    notify("Project deleted.");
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
            [project.intended_use, project.project_type && words(project.project_type),
              project.region, project.country].filter(Boolean).join(", "))),
        button("Export project", async () => {
          const content = await get(`${base}/export`);
          download(`${fileName(project.name)}.json`, JSON.stringify(content, null, 2), "application/json");
        })),
      invalidBanner([...sites.invalid, ...evidence.invalid, ...decisions.invalid]),
      h("section", { class: "stack" }, h("h2", {}, "Sites"),
        sites.items.length
          ? h("ul", { class: "list" }, sites.items.map((item) => h("li", { class: "tight" },
              h("a", { class: "title", href: `#/site/${item.id}`, dir: "auto" }, item.name),
              h("span", { class: "soft" }, item.location_description ?? "No description of the location"))))
          : h("p", { class: "soft" }, "Add the first site to start."),
        section("Add a site", site, !sites.items.length)),
      h("section", { class: "stack" },
        h("div", { class: "tight" }, h("h2", {}, "Sources"),
          h("p", { class: "soft" }, "Where the information comes from. Values refer to these, so that " +
            "every result can be traced back.")),
        evidence.items.length
          ? h("ul", { class: "list" }, evidence.items.map((e) => h("li", {},
              h("details", {}, h("summary", {}, `${e.source_name} (${words(e.evidence_type).toLowerCase()}) `,
                e.synthetic ? tag("synthetic") : null), evidenceDetails(e)))))
          : null,
        section("Add a source", await newEvidence(project, reload))),
      h("section", { class: "stack" }, h("h2", {}, "Decisions"),
        decisions.items.length
          ? h("ul", { class: "list" }, decisions.items.map((d) => h("li", { class: "tight" },
              h("h3", {}, d.decision), h("p", {}, d.rationale),
              h("p", { class: "soft small" }, [`${d.decided_by_role}, ${moment(d.created_at)}`,
                d.scenario_id && scenarioNames.get(d.scenario_id),
                d.evidence_ids.map((e) => sourceNames.get(e)).join(", ")].filter(Boolean).join(". ")))))
          : h("p", { class: "soft" }, "Record what was decided and why, so that it can be followed later."),
        section("Record a decision", decide)),
      h("section", { class: "stack" }, h("h2", {}, "Settings"),
        section("Edit project", edit), section("Delete project", erase))),
  };
}
