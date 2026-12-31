// Shows the page that the address names, for example #/site/ID/boundary.

import { language, rtl, setLanguage, t } from "./language.js";
import { get } from "./api.js";
import { h, problem } from "./dom.js";
import { projectPage, projectsPage } from "./projects.js";
import { sitePage } from "./site.js";

const main = document.getElementById("main");
const trail = document.getElementById("trail");
const PAGES = { "": projectsPage, project: projectPage, site: sitePage };
let latest = 0;

async function show({ keep = false } = {}) {
  const turn = ++latest;
  const [, name = "", ...parts] = location.hash.split("/");
  main.setAttribute("aria-busy", "true");
  let page;
  try {
    const build = PAGES[name];
    if (!build) throw Object.assign(new Error(t("This page does not exist.")), { fields: [] });
    page = await build(parts, () => show({ keep: true }));
  } catch (error) {
    page = { trail: [], title: t("Problem"), content: h("div", { class: "stack" }, problem(error),
      h("p", {}, h("a", { href: "#/" }, t("Go to all projects")))) };
  }
  if (turn !== latest) return; // The person has moved on.
  const position = window.scrollY;
  const next = () => h("span", { "aria-hidden": "true" }, "/");
  trail.replaceChildren(...(name ? [h("a", { href: "#/" }, t("Projects")), next(),
    ...page.trail.flatMap(([text, href]) => [h("a", { href }, text), next()]),
    h("span", {}, page.title)] : []));
  document.title = `${page.title} – GreenSite`;
  main.replaceChildren(page.content);
  main.removeAttribute("aria-busy");
  const tabs = main.querySelector(".sections");
  if (tabs) tabs.scrollLeft = tabs.querySelector("[aria-current]").offsetLeft - 24;
  window.scrollTo(0, keep ? position : 0);
  if (!keep) main.focus({ preventScroll: true });
}

document.documentElement.lang = language;
document.documentElement.dir = rtl ? "rtl" : "ltr";
for (const node of document.querySelectorAll("[data-text]")) node.textContent = t(node.dataset.text);
trail.setAttribute("aria-label", t("You are here"));
const other = document.getElementById("language");
other.textContent = rtl ? "English" : "فارسی";
other.lang = rtl ? "en" : "fa";
other.addEventListener("click", () => setLanguage(rtl ? "en" : "fa"));

window.addEventListener("hashchange", () => show());
get("/health").then(({ version }) => {
  document.getElementById("version").textContent = t`Version ${version}`;
}, () => {});
show();
