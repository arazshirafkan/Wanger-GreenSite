// The language of the interface. English text is the key of its translation, and text
// that people or the server wrote is never translated by chance.

import { FA } from "./fa.js";

const STORED = "greensite-language";

function chosen() {
  try {
    return localStorage.getItem(STORED);
  } catch {
    return null; // The browser keeps nothing; its own language decides.
  }
}

export const language = (chosen() ?? navigator.language).startsWith("fa") ? "fa" : "en";
export const rtl = language === "fa";

export function setLanguage(code) {
  try {
    localStorage.setItem(STORED, code);
  } catch {
    return;
  }
  location.reload();
}

/** Keep a number and its unit, or a time, in left-to-right order inside Persian text. */
export const fixed = (text) => (rtl ? `\u2066${text}\u2069` : text);

/** Keep inserted text together, in the direction of its own first letter. */
const apart = (text) => (rtl ? `\u2068${text}\u2069` : text);

/** Join a list in the reading direction of the page, whatever language its parts have. */
export const listed = (parts) => (rtl ? `\u200f${parts.map(apart).join("، ")}` : parts.join(", "));

/** Translate t("Text") or t`Text with ${value}`; the key of the second is "Text with {0}". */
export function t(text, ...values) {
  const key = typeof text === "string" ? text : text.reduce((all, part, i) => `${all}{${i - 1}}${part}`);
  const found = (rtl && FA[key]) || key;
  return values.length ? found.replace(/\{(\d)\}/g, (_, i) => apart(values[i])) : found;
}

/** Translate a fixed text of the server, if there is a translation. */
export const known = (text) => (rtl && FA[text]) || text;
