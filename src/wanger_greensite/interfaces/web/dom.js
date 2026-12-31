import { fixed, known, rtl, server, t } from "./language.js";

// Small helpers for building the page. All text goes in as text, never as markup.

export function h(tag, properties, ...children) {
  const node = document.createElement(tag);
  fill(node, properties, children);
  return node;
}

export function s(tag, properties, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  fill(node, properties, children);
  return node;
}

function fill(node, properties, children) {
  for (const [name, value] of Object.entries(properties ?? {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
}

let clear;
export function notify(text) {
  document.getElementById("notice").replaceChildren(h("p", {}, text));
  clearTimeout(clear);
  clear = setTimeout(() => document.getElementById("notice").replaceChildren(), 6000);
}

// Words and numbers

/** Coordinates keep the digits that tell places on one site apart. */
export const degrees = (value, digits = 6) => fixed(`${value.toFixed(digits)}°`);

export const words = (code) => {
  const text = String(code).replaceAll("_", " ").replaceAll("-", " ");
  return known(text.charAt(0).toUpperCase() + text.slice(1));
};

export function number(value) {
  const size = Math.abs(value);
  if (size !== 0 && (size >= 1e9 || size < 1e-4)) return value.toExponential(3);
  const digits = size >= 1000 ? 0 : Math.max(0, 3 - Math.floor(Math.log10(size || 1)));
  return value.toLocaleString("en", { maximumFractionDigits: Math.min(digits, 6) });
}

const UNITS = { 1: "", count: "", deg: "°", degC: "°C", degF: "°F", m2: "m²", ft2: "ft²", m3: "m³",
  "W/m2": "W/m²", "K.d": "K·d" };
export const unit = (code) => UNITS[code] ?? code;

export function quantity(value, signed = false) {
  const symbol = unit(value.unit);
  const sign = signed && value.magnitude > 0 ? "+" : "";
  return fixed(sign + number(value.magnitude) +
    (symbol === "°" ? "°" : symbol ? `\u00a0${symbol}` : ""));
}

/** Show the clock time that the server stated, without moving it to this computer's zone. */
export function moment(text) {
  const match = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)(?::\d\d(?:\.\d+)?)?(Z|[+-]\d\d:\d\d)?/.exec(text);
  if (!match) return text;
  const zone = !match[5] || match[5] === "Z" || match[5] === "+00:00" ? "UTC" : `UTC${match[5]}`;
  return fixed(`${date(text)}, ${match[4]} ${zone}`);
}

/** The date in a time that the server stated. */
export function date(text) {
  const match = /^(\d{4})-(\d\d)-(\d\d)/.exec(text);
  // English month names inside Persian text would be hard to read.
  if (rtl) return fixed(match[0]);
  const month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[match[2] - 1];
  return `${Number(match[3])} ${month} ${match[1]}`;
}

/** A result is a quantity, a time, or an explained unknown. */
export function shown(value) {
  if (value === null || value === undefined) return t("Not available");
  if (typeof value === "string") return moment(value);
  if ("magnitude" in value) return quantity(value);
  return h("span", { class: "soft" }, t`Unknown: ${server(value.explanation) || words(value.reason)}`);
}

export function uncertainty(value) {
  switch (value?.kind) {
    case "standard":
      return t`Standard ${quantity(value.value)}`;
    case "expanded":
      return fixed(`±${quantity(value.half_width)} (k = ${number(value.coverage_factor)})`);
    case "interval":
      return [t`${quantity(value.lower)} to ${quantity(value.upper)}`,
        h("div", { class: "soft small" }, server(value.meaning))];
    case "method_error_bound":
      return t`Method error up to ${quantity(value.half_width)}`;
    case "not_propagated":
      return h("span", { class: "soft" }, t("Not propagated"));
    default:
      return h("span", { class: "soft" }, t("Not stated"));
  }
}

// Labels

const GOOD = new Set(["succeeded", "current", "comparable", "present", "verified", "accepted",
  "strongly_supported", "reference_tested", "propagated", "bounded"]);
const WARN = new Set(["partial", "stale", "weak", "blocked", "incompatible", "missing_values",
  "crs_unknown", "preliminary", "conditional", "running", "unknown", "experimental"]);
const BAD = new Set(["failed", "invalid", "missing", "rejected", "unsupported"]);

export function tag(code, text) {
  const tone = code === "synthetic" ? "invented" : GOOD.has(code) ? "good" : WARN.has(code)
    ? "warn" : BAD.has(code) ? "bad" : "";
  return h("span", { class: `tag ${tone}` }, text ?? words(code));
}

export const syntheticBanner = (what) =>
  h("p", { class: "synthetic" }, h("span", {}, t`Synthetic data. ${what}`));

export function invalidBanner(records) {
  if (!records.length) return null;
  return h("div", { class: "problem" },
    h("strong", {}, t("Some stored records are not valid and are left out.")),
    h("ul", {}, records.map((r) => h("li", {}, `${words(r.record_type)} ${r.id}: ${server(r.reason)}`))));
}

export function problem(error) {
  return h("div", { class: "problem", role: "alert" },
    h("strong", {}, server(error.message)),
    error.hint ? h("p", {}, server(error.hint)) : null,
    error.fields?.length
      ? h("ul", {}, error.fields.map((f) =>
          h("li", {}, `${words(f.field.replace(/^(body|query|path)\./, ""))}: ${server(f.message)}`)))
      : null);
}

// Structures

export const facts = (pairs) =>
  h("dl", { class: "facts" }, pairs.filter(Boolean).map(([name, value]) =>
    [h("dt", {}, name), h("dd", {}, value ?? h("span", { class: "soft" }, t("Not supplied")))]));

export function table(columns, rows, caption) {
  return h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": caption },
    h("table", {},
      h("thead", {}, h("tr", {}, columns.map((c) => h("th", { scope: "col" }, c)))),
      h("tbody", {}, rows.map((cells) => h("tr", {}, cells.map((c) => h("td", {}, c)))))));
}

export function button(text, action, kind = "") {
  const node = h("button", { type: "button", class: kind }, text);
  node.addEventListener("click", async () => {
    node.disabled = true;
    try {
      await action(node);
    } catch (error) {
      node.closest("section, main")?.prepend(problem(error));
      node.closest("section, main")?.scrollIntoView({ block: "nearest" });
    } finally {
      node.disabled = false;
    }
  });
  return node;
}

export function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  h("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const fileName = (text) =>
  text.normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").slice(0, 60) || "site";
