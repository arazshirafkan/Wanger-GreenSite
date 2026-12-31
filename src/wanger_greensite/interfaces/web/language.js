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

// The codes and texts that the server writes. reporting/persian.py applies the same rules.
const SERVER = rtl ? await (await fetch("fa.json")).json() : { codes: {}, texts: {} };
const TEMPLATES = Object.entries(SERVER.texts).map(([text, translation]) => {
  const parts = text.split(/\{(\d)\}/);
  return { parts: parts.filter((_, i) => i % 2 === 0), places: parts.filter((_, i) => i % 2), translation };
}).filter((x) => x.places.length);
const literal = (x) => x.parts.join("").length;
TEMPLATES.sort((a, b) => literal(b) - literal(a));
const MAX_SENTENCES = 6;

/** Translate a code such as "Site area", or the name of a method. */
export const known = (text) => SERVER.codes[text] ?? text;

function code(text) {
  const words = text.replaceAll("_", " ").replaceAll("-", " ");
  return SERVER.codes[words.charAt(0).toUpperCase() + words.slice(1)] ?? null;
}

/** Return the inserted texts. The search is linear, also for long text of a person. */
function match(parts, text) {
  if (!text.startsWith(parts[0])) return null;
  const values = [];
  let start = parts[0].length;
  for (const part of parts.slice(1, -1)) {
    const end = text.indexOf(part, start + 1);
    if (end < 0) return null;
    values.push(text.slice(start, end));
    start = end + part.length;
  }
  const end = text.length - parts.at(-1).length;
  return end <= start || !text.endsWith(parts.at(-1)) ? null : [...values, text.slice(start, end)];
}

function sentence(text) {
  if (Object.hasOwn(SERVER.texts, text)) return SERVER.texts[text];
  for (const { parts, places, translation } of TEMPLATES) {
    const values = match(parts, text);
    if (values) {
      return translation.replace(/\{(\d)(\*?)\}/g, (_, place, deep) => {
        const value = values[places.indexOf(place)];
        return deep ? inserted(value) : apart(value);
      });
    }
  }
  return null;
}

function inserted(text) {
  const one = (part) => code(part) ?? sentence(part);
  const parts = text.split(", ");
  return one(text) ?? (parts.length > 1 && parts.some(one)
    ? parts.map((part) => one(part) ?? apart(part)).join("، ") : server(text));
}

/** Translate sentence by sentence, with as few sentences per template as possible. */
function split(sentences, allKnown) {
  const done = [];
  for (let start = 0; start < sentences.length;) {
    let end = start + 1;
    let found = null;
    for (; end <= Math.min(sentences.length, start + MAX_SENTENCES); end++) {
      found = sentence(sentences.slice(start, end).join(" "));
      if (found !== null) break;
    }
    if (found === null) {
      if (allKnown) return null;
      end = start + 1;
    }
    done.push(found ?? apart(sentences[start]));
    start = end;
  }
  return done.join(" ");
}

/** Translate a text that the server wrote. A sentence without a translation stays English. */
export function server(text) {
  if (!rtl || !text) return text;
  if (Object.hasOwn(SERVER.texts, text)) return SERVER.texts[text];
  const started = /^([a-z]+(?:_[a-z]+)*): (.*)$/s.exec(text);
  if (started && code(started[1])) return `${code(started[1])}: ${server(started[2])}`;
  const sentences = text.split(/(?<=[.:]) (?=\S)/);
  if (sentences.length === 1) return sentence(text) ?? text;
  // A template for the whole text could take a second sentence for an inserted name.
  return split(sentences, true) ?? sentence(text) ?? split(sentences, false);
}
