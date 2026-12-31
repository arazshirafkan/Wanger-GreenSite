// The only place that talks to the server. Records are plain JSON of docs/openapi.json.

import { t } from "./language.js";

const ROOT = "/api/v1";

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail.message);
    this.status = status;
    this.code = detail.code;
    this.hint = detail.hint;
    this.fields = detail.fields ?? [];
  }
}

async function request(method, path, body) {
  let response;
  try {
    response = await fetch(ROOT + path, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, {
      code: "unreachable",
      message: t("GreenSite does not answer."),
      hint: t("Check that 'greensite serve' is still running, then try again."),
    });
  }
  if (response.ok) return response;
  const detail = await response.json().then(
    (content) => content.error,
    () => null,
  );
  throw new ApiError(
    response.status,
    detail ?? { code: "http_error", message: t`The request failed (${response.status}).` },
  );
}

export const get = async (path) => (await request("GET", path)).json();
export const getText = async (path) => (await request("GET", path)).text();
export const post = async (path, body) => (await request("POST", path, body)).json();
export const patch = async (path, body) => (await request("PATCH", path, body)).json();
export const remove = (path) => request("DELETE", path);

/** Read every page of a list. Unreadable records are collected once. */
export async function all(path) {
  const items = [];
  const invalid = new Map();
  for (let offset = 0; ; offset += 200) {
    const page = await get(`${path}?limit=200&offset=${offset}`);
    items.push(...page.items);
    for (const record of page.invalid_records) invalid.set(record.id, record);
    if (offset + 200 >= page.total) return { items, invalid: [...invalid.values()] };
  }
}

let contract;
/** The allowed values of a field type, from the server, so that they cannot differ. */
export async function choices(type) {
  contract ??= fetch("/openapi.json").then((r) => r.json());
  return (await contract).components.schemas[type].enum;
}
