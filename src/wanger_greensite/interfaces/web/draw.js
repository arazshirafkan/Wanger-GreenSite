// The site plan and the climate chart. Both only draw values that the server supplied.

import { t } from "./language.js";
import { date, degrees, h, moment, number, quantity, s, unit } from "./dom.js";

// On a phone, fewer drawing units keep the lettering readable.
const narrow = () => window.innerWidth < 600;
const size = () => (narrow() ? { width: 340, height: 260, pad: 46 }
  : { width: 640, height: 400, pad: 48 });

/** The largest 1, 2, or 5 times a power of ten that is not above the limit. */
export function roundLength(limit) {
  const power = 10 ** Math.floor(Math.log10(limit));
  return power * [5, 2, 1].find((step) => step * power <= limit);
}

/** Convert polygons to drawing units. ``perUnit`` is pixels per metre, if that is known. */
export function layout(polygons, geographic, SIZE = size()) {
  const points = polygons.flat(2);
  const middle = points.reduce((sum, p) => sum + p[1], 0) / points.length;
  // Good enough for a picture of one site; every measure comes from the server.
  const scale = geographic ? [111320 * Math.cos((middle * Math.PI) / 180), 110574] : [1, 1];
  let [west, east, south, north] = [Infinity, -Infinity, Infinity, -Infinity];
  for (const [x, y] of points) {
    west = Math.min(west, x);
    east = Math.max(east, x);
    south = Math.min(south, y);
    north = Math.max(north, y);
  }
  const [wide, high] = [(east - west) * scale[0], (north - south) * scale[1]];
  const zoom = Math.min((SIZE.width - 2 * SIZE.pad) / (wide || 1e-9),
    (SIZE.height - 2 * SIZE.pad - 20) / (high || 1e-9));
  const left = (SIZE.width - wide * zoom) / 2;
  const top = (SIZE.height - 20 - high * zoom) / 2;
  const place = ([x, y]) => [left + (x - west) * scale[0] * zoom, top + (north - y) * scale[1] * zoom];
  return {
    path: polygons.flat().map((ring) =>
      `M${ring.map((p) => place(p).map((v) => v.toFixed(1)).join(" ")).join("L")}Z`).join(""),
    perMetre: geographic ? zoom : null,
  };
}

export function plan(polygons, geographic, label) {
  const { width, height, pad } = size();
  const { path, perMetre } = layout(polygons, geographic, { width, height, pad });
  const parts = [];
  if (perMetre) {
    const length = roundLength(width / 4 / perMetre);
    const step = length * perMetre;
    for (let x = 24 + step; x < width; x += step) {
      parts.push(s("line", { class: "grid", x1: x, x2: x, y1: 0, y2: height }));
    }
    for (let y = height - 24 - step; y > 0; y -= step) {
      parts.push(s("line", { class: "grid", x1: 0, x2: width, y1: y, y2: y }));
    }
    parts.push(
      s("path", { class: "bar", d: `M24 ${height - 30}v6h${step}v-6` }),
      s("text", { x: 24 + step + 8, y: height - 22 },
        length >= 1000 ? `${number(length / 1000)} km` : `${number(length)} m`),
      s("path", { class: "bar", d: `M${width - 28} 46V20m-6 8 6-8 6 8` }),
      s("text", { x: width - 28, y: 62, "text-anchor": "middle" }, "N"));
  }
  return h("div", { class: "plan" },
    s("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": label },
      parts, s("path", { class: "shape", "fill-rule": "evenodd", d: path })));
}

export function polygonsOf(geometry) {
  return geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
}

/** The start of each sample, in the time zone offset of the series. */
export function sampleTime(series, index) {
  const offset = /([+-])(\d\d):(\d\d)$/.exec(series.start);
  const minutes = offset ? (offset[1] === "-" ? -1 : 1) * (offset[2] * 60 + Number(offset[3])) : 0;
  const time = Date.parse(series.start) + (index * series.interval_minutes + minutes) * 60000;
  return new Date(time).toISOString().replace(/\.\d+Z$/, offset ? offset[0] : "Z");
}

/** One series over time. A missing sample leaves a gap; nothing is filled in. */
export function climateChart(series) {
  const [width, height, left, right, top, bottom] = [narrow() ? 340 : 720, 240, 56, 16, 28, 30];
  const { values } = series;
  const known = values.filter((v) => v !== null);
  if (!known.length) return h("p", {}, t("No sample has a value."));
  let low = known.reduce((a, b) => Math.min(a, b));
  let high = known.reduce((a, b) => Math.max(a, b));
  if (low === high) [low, high] = [low - 1, high + 1];
  const step = roundLength((high - low) / 2);
  low = Math.floor(low / step) * step;
  high = Math.ceil(high / step) * step;
  const x = (i) => left + ((width - left - right) * i) / Math.max(1, values.length - 1);
  const y = (v) => top + ((height - top - bottom) * (high - v)) / (high - low);
  const lines = [];
  for (let i = 0; i <= Math.round((high - low) / step); i++) {
    const value = low + i * step;
    lines.push(s("line", { class: "axis", x1: left, x2: width - right, y1: y(value), y2: y(value) }),
      s("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end" }, number(Number(value.toPrecision(10)))));
  }
  let path = "";
  const alone = [];
  values.forEach((v, i) => {
    if (v === null) return;
    const starts = i === 0 || values[i - 1] === null;
    path += `${starts ? "M" : "L"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`;
    if (values.length <= 40 || (starts && (values[i + 1] ?? null) === null)) {
      alone.push(s("circle", { class: "dot", cx: x(i), cy: y(v), r: values.length <= 40 ? 4.5 : 3 }));
    }
  });
  const hair = s("line", { class: "hair", y1: top, y2: height - bottom, visibility: "hidden" });
  const tip = h("div", { class: "tip", hidden: true });
  const day = (i) => date(sampleTime(series, i));
  const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, role: "img",
    "aria-label": t`${series.name}: ${values.length} samples. The table below lists them.` },
    lines, s("text", { x: 4, y: 14 }, unit(series.unit)),
    s("text", { x: left, y: height - 8 }, day(0)),
    values.length > 1
      ? s("text", { x: width - right, y: height - 8, "text-anchor": "end" }, day(values.length - 1))
      : null,
    s("path", { class: "line", d: path }), alone, hair);
  const box = h("div", { class: "chart" }, svg, tip);
  svg.addEventListener("pointermove", (event) => {
    const area = svg.getBoundingClientRect();
    const at = ((event.clientX - area.left) / area.width) * width;
    const i = Math.max(0, Math.min(values.length - 1,
      Math.round(((at - left) / (width - left - right)) * (values.length - 1))));
    hair.setAttribute("x1", x(i));
    hair.setAttribute("x2", x(i));
    hair.setAttribute("visibility", "visible");
    tip.hidden = false;
    tip.textContent = `${moment(sampleTime(series, i))}: ${values[i] === null ? t("Missing")
      : quantity({ magnitude: values[i], unit: series.unit })}`;
    const room = box.clientWidth - tip.offsetWidth;
    tip.style.left = `${Math.max(0, Math.min(room, (x(i) / width) * area.width - tip.offsetWidth / 2))}px`;
  });
  svg.addEventListener("pointerleave", () => {
    hair.setAttribute("visibility", "hidden");
    tip.hidden = true;
  });
  return box;
}

/** Place a direction on the diagram: the horizon is the outer circle, the zenith its centre. */
export function onSky(azimuth, altitude, centre, radius) {
  const angle = (azimuth * Math.PI) / 180;
  const distance = (radius * (90 - altitude)) / 90;
  return [centre + distance * Math.sin(angle), centre - distance * Math.cos(angle)];
}

/** The sun as seen from the site, with north at the top like on the plan. */
export function sunDiagram(paths) {
  const [size, centre, radius] = [360, 180, 150];
  const day = (d) => date(d.day);
  const sky = (p) => onSky(p.azimuth, p.altitude, centre, radius);
  const parts = [0, 30, 60].map((altitude) => {
    const r = (radius * (90 - altitude)) / 90;
    return [s("circle", { class: "axis", cx: centre, cy: centre, r }),
      altitude ? s("text", { x: centre + 4, y: centre - r - 3 }, `${altitude}°`) : null];
  });
  for (const [name, azimuth] of [["N", 0], ["E", 90], ["S", 180], ["W", 270]]) {
    const [x, y] = onSky(azimuth, -10, centre, radius);
    const [x2, y2] = onSky(azimuth, 0, centre, radius);
    parts.push(s("line", { class: "axis", x1: centre, y1: centre, x2, y2 }),
      s("text", { x, y: y + 4, "text-anchor": "middle" }, name));
  }
  const all = [];
  const names = [];
  paths.days.forEach((d, index) => {
    if (!d.points.length) return;
    const css = `d${index + 1}`;
    // A gap means that the sun was below the horizon in between.
    let previous = null;
    const path = d.points.map((p) => {
      const time = Date.parse(p.time);
      const move = previous === null || time - previous > 11 * 60000;
      previous = time;
      return (move ? "M" : "L") + sky(p).map((v) => v.toFixed(1)).join(" ");
    }).join("");
    parts.push(s("path", { class: `path ${css}`, d: path }));
    for (const p of d.points) {
      all.push([...sky(p), p]);
      if (p.time.slice(14, 16) === "00") {
        const [cx, cy] = sky(p);
        parts.push(s("circle", { class: `hour ${css}`, cx, cy, r: 3 }));
      }
    }
    const top = d.points.reduce((a, b) => (b.altitude > a.altitude ? b : a));
    const [x, y] = sky(top);
    names.push(s("text", { class: "name", x, y: y - 12, "text-anchor": "middle" }, day(d)));
  });
  const mark = s("circle", { class: "dot", r: 6, visibility: "hidden" });
  const svg = s("svg", { viewBox: `0 0 ${size} ${size}`, role: "img",
    "aria-label": t("Path of the sun across the sky. The table below lists the hours.") }, parts, names, mark);
  const tip = h("div", { class: "tip", hidden: true });
  const box = h("div", { class: "chart sun" }, svg, tip);
  svg.addEventListener("pointermove", (event) => {
    if (!all.length) return;
    const area = svg.getBoundingClientRect();
    const [x, y] = [((event.clientX - area.left) / area.width) * size,
      ((event.clientY - area.top) / area.height) * size];
    const near = all.reduce((a, b) =>
      (Math.hypot(b[0] - x, b[1] - y) < Math.hypot(a[0] - x, a[1] - y) ? b : a));
    mark.setAttribute("cx", near[0]);
    mark.setAttribute("cy", near[1]);
    mark.setAttribute("visibility", "visible");
    tip.hidden = false;
    tip.textContent = `${moment(near[2].time)}: ${t`${degrees(near[2].altitude, 0)} high, ${degrees(near[2].azimuth, 0)} from north`}`;
  });
  svg.addEventListener("pointerleave", () => {
    mark.setAttribute("visibility", "hidden");
    tip.hidden = true;
  });
  const legend = h("p", { class: "row small" }, paths.days.map((d, index) => h("span", { class: "row" },
    s("svg", { class: "key sun", viewBox: "0 0 22 10", "aria-hidden": "true" },
      s("path", { class: `path d${index + 1}`, d: "M1 5H21" })),
    d.points.length ? day(d) : t`${day(d)}: the sun does not rise`)));
  return h("div", { class: "tight" }, legend, box);
}
