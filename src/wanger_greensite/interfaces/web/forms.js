// Forms from a list of fields. The server checks every value; the form shows what it says.

import { t } from "./language.js";
import { h, notify, problem, unit, words } from "./dom.js";

let counter = 0;

const option = (value, label, selected) => h("option", { value, selected: value === selected }, label);

function control(field, id) {
  const shared = { id, name: field.name, required: field.required, "aria-describedby": `${id}-help` };
  const value = field.value ?? "";
  switch (field.type) {
    case "area": {
      const node = h("textarea", { ...shared, rows: field.rows ?? 3, placeholder: field.example,
        dir: field.code ? "ltr" : "auto", spellcheck: field.code ? "false" : null });
      node.value = value;
      return node;
    }
    case "choice":
      return h("select", shared,
        field.required && field.value !== undefined ? null : option("", field.empty ?? t("Choose")),
        field.options.map((o) => (Array.isArray(o) ? option(o[0], o[1], value) : option(o, words(o), value))));
    case "quantity":
      return h("div", { class: "pair" },
        h("input", { ...shared, inputmode: "decimal", value: value?.magnitude, autocomplete: "off" }),
        field.units.length > 1
          ? h("select", { name: `${field.name}:unit`, "aria-label": t`${field.label}: unit` },
              field.units.map((u) => option(u, unit(u) || t("Ratio"), value?.unit)))
          : h("input", { name: `${field.name}:unit`, value: field.units[0], readonly: true,
              "aria-label": t`${field.label}: unit` }));
    case "utc":
      return h("input", { ...shared, type: "datetime-local" });
    default:
      return h("input", { ...shared, type: field.type === "number" ? "text" : (field.type ?? "text"), value,
        accept: field.accept, placeholder: field.example, autocomplete: "off",
        dir: field.type ? "ltr" : "auto", inputmode: field.type === "number" ? "decimal" : null });
  }
}

function render(field) {
  if (field instanceof Node) return field;
  const id = `f${++counter}`;
  const help = field.help ? h("span", { class: "help", id: `${id}-help` }, field.help) : null;
  const css = `field ${field.wide || field.type === "area" ? "wide" : ""}`;
  if (field.type === "check") {
    return h("div", { class: css },
      h("label", { class: "check" },
        h("input", { type: "checkbox", id, name: field.name, checked: field.value }), field.label),
      help);
  }
  if (field.type === "checks") {
    return h("fieldset", { class: `${css} wide` },
      h("legend", {}, field.label), help,
      field.options.length
        ? field.options.map(([value, label]) =>
            h("label", { class: "check" },
              h("input", { type: "checkbox", name: field.name, value,
                checked: field.value?.includes(value) }), label))
        : h("span", { class: "soft" }, field.none));
  }
  return h("div", { class: css }, h("label", { for: id }, field.label), control(field, id), help);
}

function invalid(message, name) {
  return Object.assign(new Error(message), { fields: [], name });
}

export function parseNumber(text, label) {
  const value = Number(text.trim().replace(",", "."));
  if (!text.trim() || !Number.isFinite(value)) throw invalid(t`${label}: enter a number.`);
  return value;
}

/** Read the form as the JSON of a request. An empty field becomes null. */
function read(form, fields) {
  const data = new FormData(form);
  const result = {};
  for (const field of fields) {
    if (field instanceof Node) continue;
    const text = data.get(field.name);
    switch (field.type) {
      case "check":
        result[field.name] = data.has(field.name);
        break;
      case "checks":
        result[field.name] = data.getAll(field.name);
        break;
      case "file":
        result[field.name] = text && text.size ? text : null;
        break;
      case "number":
        result[field.name] = text.trim() ? parseNumber(text, field.label) : null;
        break;
      case "utc":
        result[field.name] = text ? `${text.length === 16 ? `${text}:00` : text}Z` : null;
        break;
      case "quantity":
        result[field.name] = text.trim()
          ? { magnitude: parseNumber(text, field.label), unit: data.get(`${field.name}:unit`) }
          : null;
        break;
      default:
        result[field.name] = text.trim() || null;
    }
  }
  return result;
}

/**
 * Build a form. ``submit`` gets the values and the value of the pressed button. If it
 * throws, the message is shown and the input stays in place.
 */
export function form(fields, label, submit, extra = []) {
  const button = h("button", { type: "submit", class: "main" }, label);
  const node = h("form", { novalidate: true },
    fields.map(render), h("div", { class: "row" }, button, extra));
  node.addEventListener("submit", async (event) => {
    event.preventDefault();
    node.querySelector(":scope > .problem")?.remove();
    const missing = [...node.querySelectorAll("[required]")].find((i) => !i.value.trim());
    if (missing) {
      const name = node.querySelector(`label[for="${missing.id}"]`)?.textContent;
      return refuse(invalid(t`${name}: this field is needed.`), missing);
    }
    button.disabled = true;
    try {
      await submit(read(node, fields), event.submitter?.value, node);
    } catch (error) {
      refuse(error);
    } finally {
      button.disabled = false;
    }
  });
  function refuse(error, input) {
    const box = problem(error);
    node.lastElementChild.before(box);
    if (input) input.focus();
    else box.scrollIntoView({ block: "nearest" });
  }
  return node;
}

/** A closed form that opens in place. */
export const section = (title, content, open = false) =>
  h("details", { class: "panel", open }, h("summary", {}, title), content);

/** Send only what changed, together with the version that the person was looking at. */
export function changes(before, after) {
  const result = {};
  for (const [name, value] of Object.entries(after)) {
    if (JSON.stringify(value ?? null) !== JSON.stringify(before[name] ?? null)) result[name] = value;
  }
  return result;
}

export async function saveChanges(before, after, send, reload) {
  const changed = changes(before, after);
  if (!Object.keys(changed).length) return notify(t("Nothing has changed."));
  try {
    await send({ ...changed, expected_version: before.version });
  } catch (error) {
    if (error.code === "version_conflict") {
      error.hint = t("Someone changed the same field after you opened this page. Copy what you typed if you need it, reload the page, and decide which value is right.");
    }
    throw error;
  }
  notify(t("Saved."));
  await reload();
}

// Fields that several forms share

export const evidenceField = (evidence, name = "evidence_ids", value = []) => ({
  name, type: "checks", label: t("Sources"), value,
  options: evidence.map((e) => [e.id, e.source_name + (e.synthetic ? t(" (synthetic)") : "")]),
  none: t("No source is registered yet. Add one on the project page."),
});

export const standard = (value) => (value ? { kind: "standard", value } : { kind: "not_stated" });
