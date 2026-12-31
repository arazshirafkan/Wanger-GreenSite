// Turn what a person typed into the GeoJSON that the server checks.

import { t } from "./language.js";

function refuse(message) {
  return Object.assign(new Error(message), { fields: [] });
}

/** Read one "x, y" pair per line and close the ring. */
export function cornersToGeojson(text) {
  const ring = text.split("\n").map((line) => line.trim()).filter(Boolean).map((line, index) => {
    const parts = line.split(/[\s,;]+/).filter(Boolean);
    const pair = parts.map(Number);
    if (parts.length !== 2 || !pair.every(Number.isFinite)) {
      throw refuse(t`Corner ${index + 1}: write two numbers with a decimal point, such as 9.0012, 51.4501.`);
    }
    return pair;
  });
  if (ring.length < 3) throw refuse(t("A boundary needs at least three corners."));
  const [first, last] = [ring[0], ring.at(-1)];
  if (first[0] !== last[0] || first[1] !== last[1]) ring.push([...first]);
  return { type: "Polygon", coordinates: [ring] };
}

export async function boundaryInput({ file, corners }) {
  if (file && corners) throw refuse(t("Choose a file or type the corners, not both."));
  if (corners) return cornersToGeojson(corners);
  if (!file) throw refuse(t("Choose a GeoJSON file, or type the corners."));
  try {
    return JSON.parse(await file.text());
  } catch {
    throw refuse(t("The file is not valid JSON. Export the boundary as GeoJSON."));
  }
}

/** Read climate samples: one per line or separated by commas or semicolons. */
export function readSamples(text) {
  const parts = text.trim().split(/\r?\n|[,;]/).map((p) => p.trim());
  return parts.map((part, index) => {
    if (part === "" || part === "-") return null;
    const value = Number(part);
    if (!Number.isFinite(value)) {
      throw refuse(t`Sample ${index + 1} is not a number: "${part.slice(0, 30)}". Use a decimal point.`);
    }
    return value;
  });
}
