"use strict";

const byId = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("en-MY");
const svgNS = "http://www.w3.org/2000/svg";
const palette = ["#440154", "#414487", "#2a788e", "#22a884", "#7ad151", "#fde725"];
let rates = [];
let boundaries = [];

function regionFor(state) {
  if (state === "Sarawak" || state === "Sabah") return state;
  return state === "W.P. Labuan" ? "Labuan" : "Peninsular Malaysia";
}

function options(element, values) {
  element.replaceChildren(...values.map((value) => {
    const option = document.createElement("option");
    option.value = String(value);
    option.textContent = String(value);
    return option;
  }));
}

function color(value, maximum) {
  const position = Math.min(1, Math.max(0, value / (maximum || 1))) * (palette.length - 1);
  const low = Math.min(palette.length - 2, Math.floor(position));
  const fraction = position - low;
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const a = rgb(palette[low]);
  const b = rgb(palette[low + 1]);
  return "rgb(" + a.map((v, i) => Math.round(v + (b[i] - v) * fraction)).join(",") + ")";
}

function polygons(geometry) {
  if (geometry.type === "Polygon") return [geometry.coordinates];
  if (geometry.type === "MultiPolygon") return geometry.coordinates;
  if (geometry.type === "GeometryCollection") return geometry.geometries.flatMap(polygons);
  return [];
}

function drawMap(features, rows, maximum) {
  const map = byId("map");
  map.replaceChildren();
  const lookup = new Map();
  for (const row of rows) {
    for (const district of row.admin_districts.split("|")) {
      lookup.set(row.state + "|" + district, row);
    }
  }
  let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
  for (const feature of features) {
    for (const polygon of polygons(feature.geometry)) {
      for (const ring of polygon) {
        for (const [x, y] of ring) {
          west = Math.min(west, x); east = Math.max(east, x);
          south = Math.min(south, y); north = Math.max(north, y);
        }
      }
    }
  }
  if (!Number.isFinite(west)) return;
  const scale = Math.min(960 / Math.max(east - west, .001), 400 / Math.max(north - south, .001));
  const offsetX = (1000 - (east - west) * scale) / 2;
  const offsetY = (440 - (north - south) * scale) / 2;
  const project = ([x, y]) => [offsetX + (x - west) * scale, offsetY + (north - y) * scale];
  for (const feature of features) {
    const path = document.createElementNS(svgNS, "path");
    const segments = [];
    for (const polygon of polygons(feature.geometry)) {
      for (const ring of polygon) {
        segments.push(ring.map((point, i) => {
          const [x, y] = project(point);
          return (i ? "L" : "M") + x.toFixed(1) + "," + y.toFixed(1);
        }).join("") + "Z");
      }
    }
    path.setAttribute("d", segments.join(""));
    path.setAttribute("fill-rule", "evenodd");
    const row = lookup.get(feature.properties.location_id);
    path.setAttribute("fill", row ? color(row.crimes_per_10k, maximum) : "#dce3e8");
    const title = document.createElementNS(svgNS, "title");
    title.textContent = feature.properties.district + ", " + feature.properties.state;
    path.append(title);
    if (row) {
      const describe = () => {
        byId("detail").textContent = row.district + ", " + row.state + " | " +
          row.crimes_per_10k.toFixed(2) + " per 10,000 | " + number.format(row.crimes) +
          " crimes | " + number.format(row.population) + " residents | Police districts: " + row.police_districts;
      };
      path.setAttribute("tabindex", "0");
      path.setAttribute("role", "button");
      path.setAttribute("aria-label", title.textContent + ", " + row.crimes_per_10k.toFixed(2) + " per 10,000");
      path.addEventListener("click", describe);
      path.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          describe();
        }
      });
    }
    map.append(path);
  }
}

function drawRanking(rows) {
  const target = byId("ranking");
  target.replaceChildren();
  const top = [...rows].sort((a, b) => b.crimes_per_10k - a.crimes_per_10k).slice(0, 10);
  const maximum = top[0]?.crimes_per_10k || 1;
  for (const row of top) {
    const item = document.createElement("div");
    item.className = "rank";
    const label = document.createElement("div");
    label.className = "rank-label";
    const name = document.createElement("span");
    name.textContent = row.district + ", " + row.state;
    const value = document.createElement("b");
    value.textContent = row.crimes_per_10k.toFixed(2);
    label.append(name, value);
    const track = document.createElement("div");
    track.className = "track";
    const bar = document.createElement("div");
    bar.className = "bar";
    bar.style.width = (100 * row.crimes_per_10k / maximum) + "%";
    track.append(bar);
    item.append(label, track);
    target.append(item);
  }
}

function render() {
  const year = Number(byId("year").value);
  const category = byId("category").value;
  const region = byId("region").value;
  const state = byId("state").value;
  const rows = rates.filter((r) => r.year === year && r.category === category &&
    (region === "All regions" || r.region === region) && (state === "All states" || r.state === state));
  const crimes = rows.reduce((sum, r) => sum + r.crimes, 0);
  const population = rows.reduce((sum, r) => sum + r.population, 0);
  byId("crimes").textContent = number.format(crimes);
  byId("population").textContent = number.format(population);
  byId("rate").textContent = population ? (crimes / population * 10000).toFixed(2) : "-";
  byId("groups").textContent = number.format(rows.length);
  byId("status").textContent = year + " data | " + rows.length + " mapped groups | Rates are estimates";
  byId("detail").textContent = "Select a colored district to see its estimate.";
  const maximum = Math.max(...rates.filter((r) => r.category === category).map((r) => r.crimes_per_10k));
  byId("legend-max").textContent = "0 to " + maximum.toFixed(2) + " per 10,000";
  const features = boundaries.filter((f) => (region === "All regions" || regionFor(f.properties.state) === region) &&
    (state === "All states" || f.properties.state === state));
  drawMap(features, rows, maximum);
  drawRanking(rows);
}

function updateStates() {
  const region = byId("region").value;
  const states = [...new Set(rates.filter((r) => region === "All regions" || r.region === region).map((r) => r.state))].sort();
  options(byId("state"), ["All states", ...states]);
}

async function initialize() {
  try {
    const responses = await Promise.all([fetch("rates.json"), fetch("districts.geojson")]);
    if (responses.some((response) => !response.ok)) throw new Error("Data unavailable");
    const data = await Promise.all(responses.map((response) => response.json()));
    rates = data[0];
    boundaries = data[1].features;
    options(byId("year"), [...new Set(rates.map((r) => r.year))].sort((a, b) => b - a));
    options(byId("region"), ["All regions", "Sarawak", "Peninsular Malaysia", "Sabah", "Labuan"]);
    updateStates();
    byId("region").addEventListener("change", () => { updateStates(); render(); });
    for (const id of ["year", "category", "state"]) byId(id).addEventListener("change", render);
    render();
  } catch (error) {
    byId("status").textContent = "The district data could not be loaded. Please refresh the page.";
  }
}

initialize();
