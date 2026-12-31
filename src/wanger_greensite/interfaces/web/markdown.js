// Show the Markdown of a site report. It covers only what the report writer produces,
// and it builds elements, so text in a report can never become markup.

import { t } from "./language.js";
import { h } from "./dom.js";

const plain = (text) => text.replace(/\\([\\`*_{}[\]()#+\-.!|<>~&])/g, "$1")
  .replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&amp;", "&");

function inline(text) {
  return text.split(/((?<!\\)\*\*.+?(?<!\\)\*\*|(?<!\\)`[^`]+`)/).map((part) => {
    if (part.startsWith("**") && part.length > 4) return h("strong", {}, plain(part.slice(2, -2)));
    if (part.startsWith("`") && part.length > 2) return h("code", {}, part.slice(1, -1));
    return plain(part);
  });
}

const cells = (line) => line.trim().replace(/^\||(?<!\\)\|$/g, "").split(/(?<!\\)\|/)
  .map((c) => c.trim());

export function renderMarkdown(text, language) {
  const lines = text.split("\n");
  const out = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const take = (pattern) => {
      const block = [];
      while (i < lines.length && pattern.test(lines[i])) block.push(lines[i++]);
      i--;
      return block;
    };
    const heading = /^(#{1,4}) (.*)/.exec(line);
    if (!line.trim()) continue;
    if (heading) {
      out.push(h(`h${Math.min(heading[1].length + 1, 4)}`, {}, inline(heading[2])));
    } else if (line.startsWith("|")) {
      const [head, , ...rows] = take(/^\|/).map(cells);
      out.push(h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": t("Table") },
        h("table", {},
          h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, inline(c))))),
          h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => h("td", {}, inline(c)))))))));
    } else if (/^- /.test(line)) {
      out.push(h("ul", {}, take(/^(- |  )/).map((l) => h("li", {}, inline(l.replace(/^\s*- /, ""))))));
    } else if (/^\d+\. /.test(line)) {
      out.push(h("ol", {}, take(/^\d+\. /).map((l) => h("li", {}, inline(l.replace(/^\d+\. /, ""))))));
    } else if (line.startsWith(">")) {
      out.push(h("blockquote", {}, inline(take(/^>/).map((l) => l.replace(/^> ?/, "")).join(" "))));
    } else {
      out.push(h("p", {}, inline(take(/^(?!#|\||- |>|\d+\. ).*\S/).join(" "))));
    }
  }
  return h("article", { class: "report", lang: language }, out);
}
