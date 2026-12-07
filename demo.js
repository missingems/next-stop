"use strict";

const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const SINGAPORE = [[103.52, 1.13], [104.12, 1.52]];
const LATITUDE = 1.35;
const METERS_PER_DEGREE = 111_320;
const FRAME_MS = 1000 / 30;

const params = new URLSearchParams(location.search);
const ride = params.has("ride");
const mini = params.has("mini") || ride;
const rideState = { target: +(params.get("p") ?? 0), bus: null, padding: null, paused: false, bearing: null, stops: [], markers: [] };
const PLAYBACK = mini ? +(params.get("playback") ?? 1) : 1;
if (mini && params.has("seed")) {
  let seed = +params.get("seed") >>> 0;
  Math.random = () => {
    seed = (seed + 0x6d2b79f5) >>> 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
if (mini) document.documentElement.classList.add("mini");
if (ride) document.documentElement.classList.add("ride");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
const darkQuery = matchMedia("(prefers-color-scheme: dark)");

const OPERATORS = { SBST: "#662480", SMRT: "#c7141a", TTS: "#0d666b", GAS: "#1a59c7" };
const LOADS = [
  { color: "#00ab35", weight: 6 },
  { color: "#ff9300", weight: 3 },
  { color: "#de2121", weight: 1 },
];

const SKIES = {
  clear: { title: "Fair", cloud: 0, rain: 0, haze: 0, wind: [0, 0] },
  partly: { title: "Partly Cloudy", cloud: 0.4, rain: 0, haze: 0, wind: [0, 0] },
  cloudy: { title: "Cloudy", cloud: 0.75, rain: 0, haze: 0, wind: [0, 0] },
  showers: { title: "Showers", cloud: 1, rain: 0.65, haze: 0, wind: [0, 0] },
  haze: { title: "Hazy", cloud: 0, rain: 0, haze: 0.7, wind: [0, 0] },
  windy: { title: "Windy", cloud: 0.35, rain: 0, haze: 0, wind: [6.5, -5.5] },
};

const pick = (list) => list[Math.floor(Math.random() * list.length)];
const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
const smoothstep = (low, high, value) => {
  const t = clamp((value - low) / (high - low), 0, 1);
  return t * t * (3 - 2 * t);
};
const pixelsPerMeter = (zoom) => (2 ** zoom * 512) / (40_075_016.686 * Math.cos((LATITUDE * Math.PI) / 180));
const toLocal = ([lng, lat]) => [
  (lng - 103.82) * METERS_PER_DEGREE * Math.cos((LATITUDE * Math.PI) / 180),
  (LATITUDE - lat) * METERS_PER_DEGREE,
];
const toLngLat = ([x, y]) => [103.82 + x / (METERS_PER_DEGREE * Math.cos((LATITUDE * Math.PI) / 180)), LATITUDE - y / METERS_PER_DEGREE];

function decodePolyline(encoded) {
  const points = [];
  let index = 0, lat = 0, lng = 0;
  while (index < encoded.length) {
    for (let axis = 0; axis < 2; axis++) {
      let shift = 0, result = 0, byte;
      do {
        byte = encoded.charCodeAt(index++) - 63;
        result |= (byte & 0x1f) << shift;
        shift += 5;
      } while (byte >= 0x20);
      const delta = result & 1 ? ~(result >> 1) : result >> 1;
      if (axis === 0) lat += delta; else lng += delta;
    }
    points.push([lng / 1e5, lat / 1e5]);
  }
  return points;
}

// Map style: the app's day and night recolouring of OpenFreeMap Liberty.

const DAY_FILLS = { park: "#d3dfcb", landcover_wood: "#cadbbf", landcover_grass: "#d6e0cf", water: "#a5cdf5", landuse_residential: "#e6e5e2", building: "#d9d8d5" };
const NIGHT_FILLS = { park: "#1a2a1f", landcover_wood: "#1d3524", landcover_grass: "#1c3123", water: "#0e2135", landuse_residential: "#181d24", building: "#22262d" };
const BUILDING_POI_CLASSES = ["rail", "railway", "lodging", "hospital", "college", "school", "museum", "stadium", "town_hall", "place_of_worship", "library", "theatre", "cinema"];
const BUILDING_POI_SUBCLASSES = ["mall", "department_store"];
const HIDDEN_LAYERS = ["highway-shield-non-us", "highway-shield-us-interstate", "road_shield_us", "airport"];
const ROAD_METERS = [["motorway_link", 8], ["_link", 8], ["motorway", 14], ["trunk_primary", 16], ["secondary_tertiary", 12], ["minor", 8], ["street", 8], ["service_track", 5]];
const CURB_METERS = 2.5;
const ASPHALT = "#cfcecb";
const CURB = "#b9b8b5";
const METRIC_ZOOM = 16;
const MAXIMUM_ZOOM = 22;

function fading(color, target) {
  const source = Array.isArray(color) && color[0] === "interpolate" ? color[color.length - 1] : color;
  return ["interpolate", ["linear"], ["zoom"], 16, source, 17.5, target];
}

function evaluateStops(stops, base, zoom) {
  if (zoom <= stops[0][0]) return stops[0][1];
  const last = stops[stops.length - 1];
  if (zoom >= last[0]) return last[1];
  const upper = stops.findIndex(([z]) => z >= zoom);
  const [z0, v0] = stops[upper - 1], [z1, v1] = stops[upper];
  const fraction = base === 1 ? (zoom - z0) / (z1 - z0) : (base ** (zoom - z0) - 1) / (base ** (z1 - z0) - 1);
  return v0 + (v1 - v0) * fraction;
}

function metricWidth(width, meters) {
  if (!Array.isArray(width) || width[0] !== "interpolate" || width.length < 5) return width;
  const base = width[1][1] ?? 1;
  const stops = [];
  for (let i = 3; i < width.length - 1; i += 2) stops.push([width[i], width[i + 1]]);
  const start = Math.max(evaluateStops(stops, base, METRIC_ZOOM), meters * pixelsPerMeter(METRIC_ZOOM));
  const result = ["interpolate", ["exponential", 2], ["zoom"]];
  for (const [zoom, value] of stops) if (zoom < METRIC_ZOOM) result.push(zoom, value);
  result.push(METRIC_ZOOM, start, MAXIMUM_ZOOM, start * 2 ** (MAXIMUM_ZOOM - METRIC_ZOOM));
  return result;
}

function themedStyle(source, dark) {
  const style = structuredClone(source);
  for (const layer of style.layers) {
    layer.paint ??= {};
    layer.layout ??= {};
    const sourceLayer = layer["source-layer"];

    if (layer.type === "symbol" && sourceLayer === "poi") {
      const building = ["any", ["in", ["get", "class"], ["literal", BUILDING_POI_CLASSES]], ["in", ["get", "subclass"], ["literal", BUILDING_POI_SUBCLASSES]]];
      layer.filter = layer.filter ? ["all", layer.filter, building] : building;
      delete layer.layout["icon-image"];
      layer.layout["text-anchor"] = "center";
      layer.layout["text-offset"] = [0, 0];
    }
    if (HIDDEN_LAYERS.includes(layer.id)) layer.layout.visibility = "none";

    if (layer.type === "line" && sourceLayer === "transportation") {
      const id = layer.id.replace("_casing", "");
      const road = ROAD_METERS.find(([suffix]) => id.endsWith(suffix));
      if (road) {
        const casing = layer.id.endsWith("_casing");
        layer.paint["line-width"] = metricWidth(layer.paint["line-width"], casing ? road[1] + CURB_METERS : road[1]);
        layer.paint["line-color"] = fading(layer.paint["line-color"], casing ? CURB : ASPHALT);
      }
    }

    if (dark) applyNight(layer, sourceLayer); else applyDay(layer, sourceLayer);
  }
  style.light = dark ? { anchor: "viewport", color: "#a9b8d6", intensity: 0.3 } : { anchor: "map", position: [1.4, 200, 35], color: "#ffffff", intensity: 0.55 };
  return style;
}

function applyDay(layer, sourceLayer) {
  const paint = layer.paint;
  switch (layer.type) {
    case "background":
      paint["background-color"] = "#e8e7e4";
      break;
    case "fill":
      if (layer.id === "road_area_pattern") break;
      paint["fill-color"] = DAY_FILLS[layer.id] ?? "#e8e7e4";
      paint["fill-outline-color"] = paint["fill-color"];
      break;
    case "fill-extrusion":
      paint["fill-extrusion-color"] = "#dddcd9";
      paint["fill-extrusion-vertical-gradient"] = true;
      break;
    case "line":
      if (sourceLayer === "transportation") {
        const casing = layer.id.endsWith("_casing"), path = layer.id.includes("path");
        const highway = layer.id.includes("motorway") || layer.id.includes("trunk");
        const surface = highway ? (casing ? "#e2b860" : "#f9d98b") : casing ? "#d6d2cb" : path ? "#e3dfd8" : "#ffffff";
        paint["line-color"] = fading(surface, casing ? CURB : ASPHALT);
      } else if (sourceLayer === "waterway") {
        paint["line-color"] = "#a5cdf5";
      } else {
        paint["line-color"] = "#cbc7c0";
      }
      break;
    case "symbol":
      paint["text-color"] = "#4f4f53";
      paint["text-halo-color"] = "#ffffff";
      break;
  }
}

function applyNight(layer, sourceLayer) {
  const paint = layer.paint;
  switch (layer.type) {
    case "background":
      paint["background-color"] = "#11161d";
      break;
    case "raster":
      layer.layout.visibility = "none";
      break;
    case "fill":
      paint["fill-color"] = NIGHT_FILLS[layer.id] ?? "#171c23";
      paint["fill-outline-color"] = paint["fill-color"];
      if (layer.id === "road_area_pattern") paint["fill-opacity"] = 0.12;
      break;
    case "fill-extrusion":
      paint["fill-extrusion-color"] = "#2a2f37";
      break;
    case "line":
      if (sourceLayer === "transportation") {
        const casing = layer.id.endsWith("_casing"), path = layer.id.includes("path");
        paint["line-color"] = casing ? "#1b1e23" : path ? "#4a4f57" : "#3a3e45";
      } else {
        paint["line-color"] = "#2a323d";
      }
      break;
    case "symbol":
      paint["text-color"] = "#c9d1db";
      paint["text-halo-color"] = "#0b0f14";
      break;
  }
}

// Weather: the app's presets. The shade, haze, motes and gusts are screen-space overlays as in
// the app; rain and clouds are drawn in the map by WeatherLayer.

class Weather {
  constructor(map, canvas) {
    this.map = map;
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.sky = SKIES.clear;
    this.dark = false;
    this.motes = [];
    this.gusts = [];
    this.moteClock = 0;
    this.gustClock = 0;
    this.started = performance.now();
    this.resize();
  }

  get wind() {
    const [x, y] = this.sky.wind;
    return { x, y, speed: Math.hypot(x, y) };
  }

  resize() {
    const scale = Math.min(devicePixelRatio || 1, 2);
    this.scale = scale;
    this.width = innerWidth;
    this.height = innerHeight;
    this.canvas.width = Math.round(this.width * scale);
    this.canvas.height = Math.round(this.height * scale);
    this.context.setTransform(scale, 0, 0, scale, 0, 0);
  }

  set(sky, dark) {
    this.sky = sky;
    this.dark = dark;
    this.motes = [];
    this.gusts = [];
    this.gustSprite = null;
    const shade = document.getElementById("shade");
    shade.style.background = dark ? "#000" : "rgb(56, 69, 87)";
    shade.style.opacity = String((sky.cloud * 0.08 + sky.rain * 0.16) * (dark ? 1.3 : 1));
    const haze = document.getElementById("haze");
    const tone = sky.haze > 0
      ? dark ? [140, 128, 107, 0.4] : [240, 230, 204, 0.7]
      : dark ? [128, 128, 128, 0.35] : [247, 247, 247, 0.8];
    const end = sky.haze > 0 ? 0.12 : 0;
    haze.style.background = `linear-gradient(rgba(${tone[0]},${tone[1]},${tone[2]},${tone[3]}) 0%, rgba(${tone[0]},${tone[1]},${tone[2]},${end}) 70%)`;
    haze.style.opacity = String(Math.max(sky.haze, sky.rain * 0.5));
    this.context.clearRect(0, 0, this.width, this.height);
  }

  screenAngle(x, y) {
    return Math.atan2(y, x) - (this.map.getBearing() * Math.PI) / 180;
  }

  step(now, dt) {
    if (reduceMotion || (this.sky.haze <= 0 && this.wind.speed < 5)) return;
    const ctx = this.context;
    ctx.clearRect(0, 0, this.width, this.height);
    if (this.sky.haze > 0) this.drawMotes(ctx, dt);
    if (this.wind.speed >= 5) this.drawGusts(ctx, dt, now);
  }

  drawMotes(ctx, dt) {
    const { x, y } = this.wind;
    const angle = this.screenAngle(x, y);
    const drift = Math.min(Math.hypot(x, y), 10) * 0.6;
    this.moteClock += dt * 4 * this.sky.haze;
    while (this.moteClock >= 1 && this.motes.length < 60) {
      this.moteClock -= 1;
      const heading = Math.random() * Math.PI * 2, velocity = 8 + (Math.random() * 2 - 1) * 6;
      this.motes.push({
        x: Math.random() * this.width, y: Math.random() * this.height,
        vx: Math.cos(heading) * velocity, vy: Math.sin(heading) * velocity,
        age: 0, life: 10 + (Math.random() * 2 - 1) * 3,
        scale: Math.max(0.05, 0.3 + (Math.random() * 2 - 1) * 0.25),
      });
    }
    this.moteClock = Math.min(this.moteClock, 1);
    const color = this.dark ? "179,163,138" : "255,247,230";
    const baseAlpha = this.dark ? 0.5 : 0.8;
    this.motes = this.motes.filter((mote) => (mote.age += dt) < mote.life);
    for (const mote of this.motes) {
      mote.vx += Math.cos(angle) * drift * dt;
      mote.vy += Math.sin(angle) * drift * dt;
      mote.x += mote.vx * dt;
      mote.y += mote.vy * dt;
      const radius = 16 * (mote.scale + 0.09 * mote.age);
      const alpha = Math.max(0, baseAlpha - 0.07 * mote.age) * smoothstep(0, 0.8, mote.age);
      if (alpha <= 0) continue;
      const gradient = ctx.createRadialGradient(mote.x, mote.y, 0, mote.x, mote.y, radius);
      gradient.addColorStop(0, `rgba(${color},${alpha})`);
      gradient.addColorStop(1, `rgba(${color},0)`);
      ctx.fillStyle = gradient;
      ctx.fillRect(mote.x - radius, mote.y - radius, radius * 2, radius * 2);
    }
  }

  drawGusts(ctx, dt, now) {
    const { x, y, speed } = this.wind;
    const angle = this.screenAngle(x, y);
    const key = angle.toFixed(2);
    if (!this.gustSprite || this.gustKey !== key) {
      this.gustKey = key;
      this.gustSprite = gustSprite(angle, this.scale);
    }
    const gust = clamp((speed - 3) / 4, 0.6, 2);
    const pulse = [0.2, 1, 0.35, 1.7, 0.5, 0.2];
    const phase = (((now - this.started) / 9000) % 1) * (pulse.length - 1);
    const index = Math.floor(phase);
    const rate = (pulse[index] + (pulse[index + 1] - pulse[index]) * (phase - index)) * gust * 2.4;
    this.gustClock += dt * rate;
    const cos = Math.cos(angle), sin = Math.sin(angle);
    while (this.gustClock >= 1) {
      this.gustClock -= 1;
      const along = Math.random() * 2 - 1;
      const reach = Math.hypot(this.width, this.height) / 2 + 80;
      const cx = this.width / 2 - cos * reach - sin * along * reach;
      const cy = this.height / 2 - sin * reach + cos * along * reach;
      this.gusts.push({ x: cx, y: cy, velocity: 420 + (Math.random() * 2 - 1) * 140, age: 0, life: 3.4, scale: 1 + (Math.random() * 2 - 1) * 0.4, alpha: 1 - Math.random() * 0.3 });
    }
    this.gusts = this.gusts.filter((streak) => (streak.age += dt) < streak.life);
    const color = this.dark ? 0.35 : 0.6;
    const sprite = this.gustSprite;
    for (const streak of this.gusts) {
      const distance = streak.velocity * streak.age;
      const size = sprite.size * streak.scale;
      ctx.globalAlpha = Math.max(0, streak.alpha - 0.18 * streak.age) * color;
      ctx.drawImage(sprite.image, streak.x + cos * distance - size / 2, streak.y + sin * distance - size / 2, size, size);
    }
    ctx.globalAlpha = 1;
  }
}

function hash(n) {
  const s = Math.sin(n) * 43758.5453;
  return s - Math.floor(s);
}

function noiseBytes(size) {
  const values = new Float32Array(size * size);
  let weight = 0.5, salt = 1000;
  for (const cells of [8, 16, 32]) {
    const lattice = Array.from({ length: cells * cells }, (_, i) => hash(i * 12.9898 + salt++ * 78.233));
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const fx = (x / size) * cells, fy = (y / size) * cells;
        const x0 = Math.floor(fx) % cells, y0 = Math.floor(fy) % cells;
        const x1 = (x0 + 1) % cells, y1 = (y0 + 1) % cells;
        const tx = fx - Math.floor(fx), ty = fy - Math.floor(fy);
        const sx = tx * tx * (3 - 2 * tx), sy = ty * ty * (3 - 2 * ty);
        const top = lattice[y0 * cells + x0] + (lattice[y0 * cells + x1] - lattice[y0 * cells + x0]) * sx;
        const bottom = lattice[y1 * cells + x0] + (lattice[y1 * cells + x1] - lattice[y1 * cells + x0]) * sx;
        values[y * size + x] += (top + (bottom - top) * sy) * weight;
      }
    }
    weight *= 0.5;
  }
  return Uint8Array.from(values, (value) => Math.round(clamp(value / 0.875, 0, 1) * 255));
}

function gustSprite(angle, scale) {
  const length = 120;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = Math.ceil(length * scale);
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const dx = Math.cos(angle), dy = Math.sin(angle);
  const tail = [length / 2 - dx * length * 0.48, length / 2 - dy * length * 0.48];
  const head = [length / 2 + dx * length * 0.48, length / 2 + dy * length * 0.48];
  const gradient = ctx.createLinearGradient(tail[0], tail[1], head[0], head[1]);
  gradient.addColorStop(0, "rgba(255,255,255,0)");
  gradient.addColorStop(0.8, "rgba(255,255,255,1)");
  gradient.addColorStop(1, "rgba(255,255,255,0)");
  ctx.strokeStyle = gradient;
  ctx.lineWidth = 1.6;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(...tail);
  ctx.lineTo(...head);
  ctx.stroke();
  return { image: canvas, size: length };
}

// Buses: simulated services gliding along their real routes towards the stop.

const BUS_LENGTH = 12;
const APPROACH_METERS = 1500;
const AVERAGE_SPEED = 6;
const TAIL_SVG = `<svg class="tail" viewBox="0 0 16 16" aria-hidden="true"><path d="M4.5 0 L16 11.5 L3.4 15.1 Q0 16.3 0.9 12.7 Z"/></svg>`;

class Route {
  constructor(data) {
    this.service = data.service;
    this.operator = OPERATORS[data.operator] ?? OPERATORS.GAS;
    this.stopAt = data.stopAt;
    this.destination = data.destination;
    this.points = decodePolyline(data.line).map(toLocal);
    this.distances = [0];
    for (let i = 1; i < this.points.length; i++) {
      const [ax, ay] = this.points[i - 1], [bx, by] = this.points[i];
      this.distances.push(this.distances[i - 1] + Math.hypot(bx - ax, by - ay));
    }
    this.length = this.distances[this.distances.length - 1];
  }

  at(distance) {
    const d = clamp(distance, 0, this.length);
    let low = 0, high = this.distances.length - 1;
    while (high - low > 1) {
      const mid = (low + high) >> 1;
      if (this.distances[mid] <= d) low = mid; else high = mid;
    }
    const span = this.distances[high] - this.distances[low] || 1;
    const t = (d - this.distances[low]) / span;
    const [ax, ay] = this.points[low], [bx, by] = this.points[high];
    return [ax + (bx - ax) * t, ay + (by - ay) * t];
  }

  heading(distance) {
    const [ax, ay] = this.at(distance - 8), [bx, by] = this.at(distance + 8);
    return (Math.atan2(bx - ax, -(by - ay)) * 180) / Math.PI;
  }
}

function randomLoad() {
  let roll = Math.random() * LOADS.reduce((sum, load) => sum + load.weight, 0);
  return LOADS.find((load) => (roll -= load.weight) < 0) ?? LOADS[0];
}

class Bus {
  constructor(map, route, lane, start) {
    this.map = map;
    this.route = route;
    this.lane = lane;
    this.cruise = 8 + Math.random() * 3;
    this.phase = Math.random() * Math.PI * 2;
    this.opacity = 0;
    this.sign = { number: route.service, destination: route.destination };
    this.bubbleElement = document.createElement("div");
    this.bubbleElement.className = "bubble-anchor";
    this.bubbleElement.innerHTML = `<div class="bubble">${TAIL_SVG}<span class="plate" style="background:${route.operator}">${route.service}</span><span class="chip"></span></div>`;
    this.bubble = this.bubbleElement.firstElementChild;
    this.chip = this.bubble.querySelector(".chip");
    this.bubbleMarker = new maplibregl.Marker({ element: this.bubbleElement, anchor: "bottom-left" });
    this.spawn(this.entry + start * Math.max(0, this.stopPoint - 80 - this.entry));
  }

  get entry() {
    return Math.max(0, this.route.stopAt - APPROACH_METERS);
  }

  get stopPoint() {
    return this.route.stopAt - this.lane * 18;
  }

  spawn(distance) {
    this.distance = distance;
    this.trailFrom = distance;
    this.speed = this.cruise;
    this.state = "driving";
    this.dwell = 0;
    this.served = false;
    this.load = randomLoad();
    this.kind = Math.random() < 0.45 ? "double" : "single";
    this.chip.style.background = this.load.color;
    this.bubbleVisible = true;
    this.crowded = false;
    this.applyBubbleOpacity();
    this.updateChip();
  }

  add() {
    this.bubbleMarker.setLngLat(toLngLat(this.route.at(this.distance))).addTo(this.map);
  }

  remove() {
    this.bubbleMarker.remove();
  }

  get position() {
    return this.route.at(this.distance);
  }

  step(dt, others) {
    if (this.hero) {
      this.opacity = clamp(this.opacity + dt, 0, 1);
      const goal = rideDistance(rideState.target);
      const moved = (goal - this.distance) * (1 - Math.exp(-dt * 4));
      this.distance += moved;
      this.speed = Math.abs(moved) / Math.max(dt, 0.001);
      this.state = this.stopPoint - this.distance < 1 ? "dwelling" : "driving";
      this.updateChip();
      this.bubbleMarker.setLngLat(toLngLat(this.position));
      return;
    }
    this.opacity = clamp(this.opacity + (this.state === "gone" ? -dt : dt), 0, 1);
    if (this.state === "gone") {
      this.wait -= dt;
      if (this.wait <= 0) this.spawn(this.entry);
      return;
    }
    if (this.state === "dwelling") {
      this.dwell -= dt;
      this.speed = 0;
      if (this.dwell <= 0) {
        this.state = "driving";
        this.served = true;
        this.bubbleVisible = false;
        this.applyBubbleOpacity();
      }
    } else {
      let target = this.cruise;
      const toStop = this.stopPoint - this.distance;
      if (!this.served && toStop > 0) target = Math.min(target, Math.sqrt(2 * 0.9 * toStop) + 0.4);
      const [x, y] = this.position;
      const heading = (this.route.heading(this.distance) * Math.PI) / 180;
      const forward = [Math.sin(heading), -Math.cos(heading)];
      for (const other of others) {
        if (other === this || other.state === "gone" || other.hero) continue;
        const [ox, oy] = other.position;
        const ahead = (ox - x) * forward[0] + (oy - y) * forward[1];
        const aside = Math.abs((ox - x) * forward[1] - (oy - y) * forward[0]);
        if (ahead > 0 && ahead < 26 && aside < 4) target = Math.min(target, Math.max(0, (ahead - 16) * 0.6), other.speed);
      }
      const rate = target > this.speed ? 0.8 : 2.2;
      this.speed += clamp(target - this.speed, -rate * dt, rate * dt);
      this.distance += this.speed * dt;
      if (!this.served && toStop <= 0.6) {
        this.state = "dwelling";
        this.dwell = 3 + Math.random() * 3;
      }
      if (this.distance >= this.route.length - 1) {
        this.state = "gone";
        this.wait = 4 + Math.random() * 16;
        return;
      }
    }

    this.updateChip();
    this.bubbleMarker.setLngLat(toLngLat(this.position));
  }

  updateChip() {
    const remaining = this.stopPoint - this.distance;
    const arriving = this.state === "dwelling" || remaining < 140;
    const text = arriving ? "Arr" : `${Math.max(1, Math.round(remaining / (AVERAGE_SPEED * 60)))}m`;
    if (text !== this.chipText) {
      this.chipText = text;
      this.chip.textContent = text;
      this.chip.classList.toggle("arriving", arriving);
    }
  }

  applyBubbleOpacity() {
    this.bubble.style.opacity = this.bubbleVisible && !this.crowded ? "1" : "0";
  }
}

// Scenery: the app's 3D trees (MapScenery, MapSceneryMesh and SceneryShaders.metal), drawn in
// the map's depth buffer so buildings and trees hide each other.

const SCENERY_RADIUS = 900;
const SCENERY_FADE = 200;
const MAXIMUM_TREES = 12000;
const STOP_CLEARANCE = 6;
const ROAD_HALF_WIDTHS = { motorway: 7, trunk: 8, primary: 8, secondary: 6, tertiary: 6, minor: 4, service: 2.5 };
const LINED_ROADS = new Set(["trunk", "primary", "secondary", "tertiary", "minor"]);
const unit3 = (v) => { const l = Math.hypot(...v); return v.map((x) => x / l); };
const DAY_SUN = unit3([Math.cos(1.42) * 0.9, Math.max(Math.sin(1.42), 0.35), -0.35]);
const NIGHT_SUN = unit3([0.45, 0.8, -0.4]);

function sceneryHash(x, y) {
  let h = Math.imul(Math.round(x / 0.5), 73856093) ^ Math.imul(Math.round(y / 0.5), 19349663);
  h = Math.imul(h ^ (h >>> 16), 0x45d9f3b);
  h = Math.imul(h ^ (h >>> 16), 0x45d9f3b);
  return (h ^ (h >>> 16)) >>> 0;
}

class Grid {
  constructor(cell) { this.cell = cell; this.buckets = new Map(); }
  key(x, y) { return `${Math.floor(x / this.cell)},${Math.floor(y / this.cell)}`; }
  insert(item, lowX, lowY, highX, highY) {
    for (let x = Math.floor(lowX / this.cell); x <= Math.floor(highX / this.cell); x++) {
      for (let y = Math.floor(lowY / this.cell); y <= Math.floor(highY / this.cell); y++) {
        const key = `${x},${y}`;
        if (!this.buckets.has(key)) this.buckets.set(key, []);
        this.buckets.get(key).push(item);
      }
    }
  }
  nearby(x, y) {
    const cx = Math.floor(x / this.cell), cy = Math.floor(y / this.cell), found = [];
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      const bucket = this.buckets.get(`${cx + i},${cy + j}`);
      if (bucket) found.push(...bucket);
    }
    return found;
  }
}

function insideRing(x, y, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function segmentDistance(x, y, segment) {
  const [ax, ay, bx, by] = segment;
  const dx = bx - ax, dy = by - ay, length = dx * dx + dy * dy;
  const t = length ? clamp(((x - ax) * dx + (y - ay) * dy) / length, 0, 1) : 0;
  return Math.hypot(x - ax - dx * t, y - ay - dy * t);
}

// The app's placement: real crowns from the canopy-height index, then street trees every 11 m
// along lined roads, kept clear of carriageways, buildings and other trees.
function generateTrees(frame, roads, buildings, crowns, stops) {
  const coverage = new Set();
  const cover = (lowX, lowY, highX, highY) => {
    for (let x = Math.floor(Math.max(lowX, -SCENERY_RADIUS - 60) / 120); x <= Math.floor(Math.min(highX, SCENERY_RADIUS + 60) / 120); x++) {
      for (let y = Math.floor(Math.max(lowY, -SCENERY_RADIUS - 60) / 120); y <= Math.floor(Math.min(highY, SCENERY_RADIUS + 60) / 120); y++) coverage.add(`${x},${y}`);
    }
  };
  const covered = (x, y) => coverage.has(`${Math.floor(x / 120)},${Math.floor(y / 120)}`);
  const reach = SCENERY_RADIUS + 60;

  const segments = new Grid(30), lined = [];
  for (const road of roads) {
    const points = road.points;
    for (let i = 1; i < points.length; i++) {
      const [ax, ay] = points[i - 1], [bx, by] = points[i];
      if (Math.hypot(ax, ay) > reach && Math.hypot(bx, by) > reach) continue;
      const segment = [ax, ay, bx, by, road.halfWidth];
      segments.insert(segment, Math.min(ax, bx), Math.min(ay, by), Math.max(ax, bx), Math.max(ay, by));
      cover(Math.min(ax, bx), Math.min(ay, by), Math.max(ax, bx), Math.max(ay, by));
      if (road.lined) lined.push(segment);
    }
  }
  const footprints = new Grid(30);
  for (const ring of buildings) {
    if (!ring.some(([x, y]) => Math.hypot(x, y) < reach)) continue;
    const xs = ring.map((p) => p[0]), ys = ring.map((p) => p[1]);
    const low = [Math.min(...xs), Math.min(...ys)], high = [Math.max(...xs), Math.max(...ys)];
    if (Math.hypot(high[0] - low[0], high[1] - low[1]) >= 400) continue;
    footprints.insert(ring, low[0], low[1], high[0], high[1]);
    cover(low[0], low[1], high[0], high[1]);
  }
  const insideBuilding = (x, y) => footprints.nearby(x, y).some((ring) => insideRing(x, y, ring));
  const roadClearance = (x, y) => segments.nearby(x, y).reduce((best, s) => Math.min(best, segmentDistance(x, y, s) - s[4]), Infinity);
  const hash = (x, y) => sceneryHash(x + frame.absolute[0], y + frame.absolute[1]);
  const key = (x, y) => [Math.floor((x + frame.absolute[0]) / 7), Math.floor((y + frame.absolute[1]) / 7)];

  const real = [], realGrid = new Grid(10);
  for (const [x, y, height, radius] of crowns) {
    if (Math.hypot(x, y) > SCENERY_RADIUS || !covered(x, y) || roadClearance(x, y) <= 0.5 || insideBuilding(x, y)) continue;
    const scale = clamp(height / 4 / 8, 0.45, 2.4);
    real.push({ x, y, hash: hash(x, y), scale, width: clamp(radius / 4 / 3.1 / scale, 0.7, 1.8) });
    realGrid.insert([x, y], x, y, x, y);
  }
  const nearReal = (x, y, distance) => realGrid.nearby(x, y).some(([rx, ry]) => Math.hypot(rx - x, ry - y) < distance);

  const candidates = new Map();
  const offer = (x, y, scale) => {
    if (Math.hypot(x, y) >= SCENERY_RADIUS) return;
    const h = hash(x, y), k = key(x, y).join();
    const existing = candidates.get(k);
    if (existing && existing.hash <= h) return;
    candidates.set(k, { x, y, hash: h, scale, width: 1 });
  };
  for (const [ax, ay, bx, by, halfWidth] of lined) {
    const length = Math.hypot(bx - ax, by - ay);
    if (length <= 1) continue;
    const ux = (bx - ax) / length, uy = (by - ay) / length;
    for (let distance = 5.5; distance < length; distance += 11) {
      for (const side of [-1, 1]) {
        const px = ax + ux * distance - uy * side * (halfWidth + 2.2);
        const py = ay + uy * distance + ux * side * (halfWidth + 2.2);
        const jitter = (hash(px, py) % 1000) / 1000;
        const x = px + ux * (jitter - 0.5) * 3, y = py + uy * (jitter - 0.5) * 3;
        if (roadClearance(x, y) > 1.2 && !insideBuilding(x, y) && !nearReal(x, y, 8)) offer(x, y, 0.85 + jitter * 0.4);
      }
    }
  }

  let trees = [...candidates.values()].filter((tree) => {
    const [kx, ky] = key(tree.x, tree.y);
    for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) {
      const other = (i || j) && candidates.get(`${kx + i},${ky + j}`);
      if (other && other.hash < tree.hash && Math.hypot(other.x - tree.x, other.y - tree.y) < 4.5) return false;
    }
    return true;
  }).concat(real).filter((tree) => !stops.some(([sx, sy]) => Math.hypot(sx - tree.x, sy - tree.y) < STOP_CLEARANCE));
  if (trees.length > MAXIMUM_TREES) trees = trees.sort((a, b) => Math.hypot(a.x, a.y) - Math.hypot(b.x, b.y)).slice(0, MAXIMUM_TREES);
  return trees;
}

class MeshBuilder {
  constructor() { this.vertices = []; this.indices = []; }

  quad(corners, normal, material) {
    const base = this.vertices.length / 8;
    for (const c of corners) this.vertices.push(c[0], c[1], c[2], material, normal[0], normal[1], normal[2], 0);
    this.indices.push(base, base + 1, base + 2, base + 2, base + 1, base + 3);
  }

  box(center, size, material) {
    const half = size.map((v) => v / 2);
    const faces = [[[1, 0, 0], [0, 1, 0], [0, 0, 1]], [[-1, 0, 0], [0, 0, 1], [0, 1, 0]], [[0, 1, 0], [0, 0, 1], [1, 0, 0]],
      [[0, -1, 0], [1, 0, 0], [0, 0, 1]], [[0, 0, 1], [1, 0, 0], [0, 1, 0]], [[0, 0, -1], [0, 1, 0], [1, 0, 0]]];
    for (const [normal, u, v] of faces) {
      const corners = [];
      for (const a of [-1, 1]) for (const b of [-1, 1]) corners.push([0, 1, 2].map((i) => center[i] + (normal[i] + u[i] * a + v[i] * b) * half[i]));
      this.quad(corners, normal, material);
    }
  }

  prism(height, bottom, top, sides, material, [x, y, z] = [0, 0, 0]) {
    for (let side = 0; side < sides; side++) {
      const a = side / sides * Math.PI * 2, b = (side + 1) / sides * Math.PI * 2, m = (a + b) / 2;
      this.quad([
        [x + Math.cos(a) * bottom, y, z + Math.sin(a) * bottom], [x + Math.cos(a) * top, y + height, z + Math.sin(a) * top],
        [x + Math.cos(b) * bottom, y, z + Math.sin(b) * bottom], [x + Math.cos(b) * top, y + height, z + Math.sin(b) * top],
      ], unit3([Math.cos(m), (bottom - top) / height, Math.sin(m)]), material);
    }
  }

  blob(center, radius, subdivisions, material) {
    const t = (1 + Math.sqrt(5)) / 2;
    const points = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]].map(unit3);
    let faces = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
      [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
    for (let level = 0; level < subdivisions; level++) {
      const midpoints = new Map();
      const midpoint = (a, b) => {
        const k = `${Math.min(a, b)},${Math.max(a, b)}`;
        if (!midpoints.has(k)) {
          points.push(unit3(points[a].map((v, i) => v + points[b][i])));
          midpoints.set(k, points.length - 1);
        }
        return midpoints.get(k);
      };
      faces = faces.flatMap(([a, b, c]) => {
        const ab = midpoint(a, b), bc = midpoint(b, c), ca = midpoint(c, a);
        return [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]];
      });
    }
    const base = this.vertices.length / 8;
    for (const p of points) {
      const normal = unit3(p.map((v, i) => v / radius[i]));
      this.vertices.push(center[0] + p[0] * radius[0], center[1] + p[1] * radius[1], center[2] + p[2] * radius[2], material, ...normal, 0);
    }
    for (const face of faces) this.indices.push(...face.map((i) => base + i));
  }
}

function treeMesh() {
  const builder = new MeshBuilder();
  builder.prism(4.2, 0.24, 0.14, 6, 0);
  builder.blob([0, 5.6, 0], [3.1, 2.1, 3.1], 1, 1);
  builder.blob([1.2, 6.6, -0.7], [1.9, 1.4, 1.9], 0, 1);
  builder.blob([-1.3, 6.3, 0.9], [1.7, 1.3, 1.7], 0, 1);
  return builder;
}

function stopPoleMesh() {
  const builder = new MeshBuilder();
  builder.prism(1.25, 0.07, 0.07, 8, 2);
  builder.box([0, 2.97, 0], [0.6, 0.12, 0.14], 7);
  builder.box([0, 2.97, 0], [0.2, 0.04, 0.15], 11);
  builder.box([0, 2.795, 0], [0.6, 0.23, 0.14], 8);
  builder.box([0, 2.795, 0], [0.13, 0.11, 0.15], 9);
  builder.box([0, 2.525, 0], [0.6, 0.31, 0.14], 9);
  builder.box([0, 2.355, 0], [0.6, 0.03, 0.14], 7);
  builder.box([0, 1.785, 0], [0.6, 1.11, 0.14], 10);
  for (const x of [-0.32, 0.32]) builder.box([x, 2.13, 0], [0.04, 1.86, 0.16], 2);
  builder.box([0, 3.05, 0], [0.68, 0.04, 0.16], 2);
  builder.box([0, 1.21, 0], [0.68, 0.04, 0.16], 2);
  return builder;
}

function shelterMesh() {
  const builder = new MeshBuilder();
  builder.box([0, 2.75, 0.15], [6.6, 0.16, 2.7], 4);
  builder.box([0, 1.4, 1.2], [6.0, 2.5, 0.06], 5);
  for (const x of [-3.0, 0, 3.0]) builder.box([x, 1.35, 1.12], [0.12, 2.7, 0.12], 2);
  builder.box([0, 0.46, 0.8], [3.6, 0.08, 0.5], 6);
  builder.box([-1.5, 0.23, 0.8], [0.08, 0.46, 0.4], 2);
  builder.box([1.5, 0.23, 0.8], [0.08, 0.46, 0.4], 2);
  builder.box([3.25, 1.3, 0.1], [0.08, 2.0, 1.1], 5);
  return builder;
}

function treeShadowMesh() {
  const builder = new MeshBuilder();
  builder.prism(4.2, 0.24, 0.14, 5, 0);
  builder.blob([0, 5.9, 0], [3.3, 2.2, 3.3], 1, 1);
  return builder;
}

const SCENERY_COMMON = `#version 300 es
precision highp float;
layout(location = 0) in vec4 a_position;
layout(location = 1) in vec4 a_normal;
layout(location = 2) in vec4 a_placement;
layout(location = 3) in vec4 a_extra;
uniform mat4 u_matrix;
uniform vec4 u_light, u_focus, u_options, u_sky, u_wind;
vec2 rotate2(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(v.x * c - v.y * s, v.x * s + v.y * c); }
float sceneryFade(vec2 p) { return (1.0 - smoothstep(u_focus.w, u_options.x, distance(p, u_focus.xz))) * u_options.z; }
float sceneryAppear(vec4 placement) {
  vec2 cell = floor(placement.xz * 0.37);
  float stagger = fract(sin(dot(fract(cell * 0.0137), vec2(12.9898, 78.233))) * 43758.5453);
  float progress = (u_options.w - placement.y) / 0.9;
  return smoothstep(0.0, 1.0, clamp(progress * 1.5 - stagger * 0.5, 0.0, 1.0));
}
vec3 sceneryPlace() {
  float seed = a_extra.y;
  vec3 local = a_position.xyz;
  if (a_position.w == 1.0) {
    float wobble = sin(local.x * 1.7 + seed * 40.0) * sin(local.y * 2.3 + seed * 17.0) * sin(local.z * 1.9 + seed * 29.0);
    local += a_normal.xyz * wobble * 0.45;
    local.xz *= a_extra.z;
  }
  float scale = a_extra.x;
  vec3 world = vec3(a_placement.x, local.y * scale, a_placement.z);
  world.xz += rotate2(local.xz, a_placement.w) * scale;
  float speed = length(u_wind.xy);
  if (a_position.w == 1.0 && speed > 0.5) {
    float time = u_options.w;
    float strength = clamp((speed - 3.0) / 7.0, 0.0, 1.0);
    float gust = 0.55 + 0.45 * sin(time * 0.6 + seed * 6.0);
    float sway = (0.5 + 0.5 * sin(time * 2.1 + seed * 31.0 + local.y * 0.3)) * gust;
    world.xz += u_wind.xy / speed * strength * sway * 1.8 * clamp(local.y / 8.0, 0.0, 1.0) * scale;
  }
  return world;
}
vec4 project(vec3 world) { return u_matrix * vec4(world.x, world.z, world.y, 1.0); }
`;

const SCENERY_VERTEX = SCENERY_COMMON + `
out vec3 v_normal, v_local;
out float v_material, v_seed, v_height, v_visibility;
void main() {
  gl_Position = project(sceneryPlace());
  v_local = a_position.xyz;
  v_normal = vec3(0.0, a_normal.y, 0.0);
  v_normal.xz = rotate2(a_normal.xz, a_placement.w);
  v_material = a_position.w;
  v_seed = a_extra.y;
  v_height = a_position.y;
  v_visibility = sceneryFade(a_placement.xz) * sceneryAppear(a_placement);
}`;

const SCENERY_FRAGMENT = `#version 300 es
precision highp float;
uniform vec4 u_light, u_sky;
in vec3 v_normal, v_local;
in float v_material, v_seed, v_height, v_visibility;
out vec4 fragColor;
vec3 encode(vec3 c) {
  c = clamp(c, 0.0, 1.0);
  return mix(1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, c * 12.92, vec3(lessThanEqual(c, vec3(0.0031308))));
}
${Muffin.SCENERY_KIDS}
void main() {
  float threshold = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
  if (v_visibility < 0.999 && v_visibility <= threshold) discard;
  float night = u_light.w;
  int material = int(v_material + 0.5);
  vec3 color = vec3(0.46, 0.36, 0.26);
  vec3 emissive = vec3(0.0);
  if (material == 0) color = vec3(0.34, 0.26, 0.20);
  else if (material == 1) {
    vec3 low = mix(vec3(0.13, 0.27, 0.11), vec3(0.20, 0.33, 0.12), v_seed);
    vec3 high = mix(vec3(0.27, 0.45, 0.17), vec3(0.36, 0.50, 0.20), fract(v_seed * 7.0));
    color = mix(low, high, smoothstep(3.6, 7.8, v_height));
  }
  else if (material == 2) color = vec3(0.52, 0.55, 0.58);
  else if (material == 3) { color = vec3(0.72, 0.73, 0.74); emissive = vec3(2.4, 1.9, 1.2) * night; }
  else if (material == 4) color = vec3(0.84, 0.85, 0.86);
  else if (material == 5) { color = vec3(0.30, 0.40, 0.46); emissive = vec3(0.55, 0.68, 0.80) * night; }
  else if (material == 7) color = vec3(0.006, 0.045, 0.055);
  else if (material == 8) { color = vec3(0.006, 0.20, 0.26); emissive = vec3(0.0, 0.10, 0.13) * night; }
  else if (material == 9) { color = vec3(0.86, 0.88, 0.88); emissive = vec3(0.45, 0.46, 0.46) * night; }
  else if (material == 10) {
    float row = fract((v_height - 1.23) / 0.13875);
    color = vec3(0.42, 0.68, 0.06) * (row < 0.14 ? 0.72 : 1.0);
    emissive = color * 0.55 * night;
  }
  else if (material == 11) { color = vec3(0.95, 0.36, 0.02); emissive = vec3(0.5, 0.18, 0.0) * night; }
  vec3 kidsColor, kidsGlow;
  bool kids = kidsMaterial(material, v_local, night, kidsColor, kidsGlow);
  if (kids) { color = kidsColor; emissive = kidsGlow; }
  vec3 normal = normalize(v_normal);
  float sun = clamp(dot(normal, u_light.xyz), 0.0, 1.0);
  float sky = 0.55 + 0.45 * clamp(normal.y * 0.5 + 0.5, 0.0, 1.0);
  float daylight = 1.0 - night * 0.7;
  vec3 lit = color * (sky * mix(0.62, 0.16, night) + sun * 0.55 * daylight * u_sky.rgb) + emissive;
  fragColor = vec4(kids ? unfilter(encode(lit)) : encode(lit), 1.0);
}`;

const CAST_VERTEX = SCENERY_COMMON + `
out float v_opacity;
void main() {
  vec3 world = sceneryPlace();
  vec3 sun = u_light.xyz;
  vec2 ground = world.xz - sun.xz / max(sun.y, 0.45) * max(world.y, 0.0);
  gl_Position = project(vec3(ground.x, 0.03, ground.y));
  v_opacity = 0.26 * (1.0 - u_light.w * 0.85) * (1.0 - u_wind.w * 0.65) * sceneryFade(a_placement.xz) * sceneryAppear(a_placement);
}`;

const CAST_FRAGMENT = `#version 300 es
precision highp float;
in float v_opacity;
out vec4 fragColor;
void main() { fragColor = vec4(0.0, 0.0, 0.0, v_opacity); }`;

// The app's bus (RouteBusModel and RouteBusShaders.metal): palette livery, LED signs, a
// raytraced cabin with passengers, a ground shadow and an outline where buildings hide it.

const BUS_VERTEX = `#version 300 es
precision highp float;
layout(location = 0) in vec3 a_position;
layout(location = 1) in vec3 a_normal;
layout(location = 2) in vec2 a_uv;
uniform mat4 u_matrix, u_model;
uniform vec4 u_variant, u_play;
uniform float u_paletteCount;
out vec3 v_normal, v_local, v_localNormal;
out vec2 v_uv;
float trimOffset(int slot) {
  if (slot == 3) return 0.03;
  if (slot == 4) return 0.045;
  if (slot == 5) return 0.012;
  if (slot >= 10 && slot <= 13) return 0.02;
  return 0.0;
}
void main() {
  vec3 p = a_position;
  if (p.y > 2.73 && !(p.z > 6.01 && p.y < 3.0)) p.y += u_variant.x;
  if (p.z < -2.1) p.z -= u_variant.y;
  p.z += u_variant.y / 2.0;
  vec3 normal = dot(a_normal, p - vec3(0, 1.6, 0)) < 0.0 ? -a_normal : a_normal;
  vec3 position = p + normal * trimOffset(int(a_uv.x * u_paletteCount));
  v_local = position;
  v_localNormal = normal;
  float c = cos(u_play.z), s = sin(u_play.z);
  position.yz = vec2(c * position.y - s * position.z, s * position.y + c * position.z);
  normal.yz = vec2(c * normal.y - s * normal.z, s * normal.y + c * normal.z);
  position.y += u_play.y;
  vec4 world = u_model * vec4(position, 1);
  gl_Position = u_matrix * vec4(world.x, world.z, world.y, 1);
  v_normal = normalize((u_model * vec4(normal, 0)).xyz);
  v_uv = a_uv;
}`;

const BUS_FRAGMENT = `#version 300 es
precision highp float;
precision highp int;
uniform sampler2D u_baseColor, u_roughness, u_sign;
uniform vec3 u_light, u_eye;
uniform vec4 u_variant, u_outline;
uniform float u_occupancy, u_night, u_paletteCount, u_opacity, u_occluded;
in vec3 v_normal, v_local, v_localNormal;
in vec2 v_uv;
out vec4 fragColor;

const int bodySlot = 0, skirtSlot = 1, windowSlot = 3, windowHighlightSlot = 4, panelSlot = 5;
const int headlightSlot = 10, signGlyphSlot = 11, tailLightSlot = 12;
const vec3 bandColor = vec3(0.010, 0.011, 0.012);
const vec3 roofColor = vec3(0.56, 0.58, 0.59);
const float signPitch = 0.0175;
const vec3 cabinMinimum = vec3(-1.2, 0.95, -5.8);
const vec3 cabinMaximum = vec3(1.2, 2.8, 5.85);
const vec3 cabinLight = vec3(1.0, 0.92, 0.78);
const float deckCut = 2.73, bendCut = -2.1, panePitch = 1.225;

struct Hit { float distance; vec3 normal; vec3 color; };

float hash1(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
${Muffin.COAT}

void ellipsoid(vec3 origin, vec3 direction, vec3 center, vec3 radii, vec3 color, inout Hit hit) {
  vec3 offset = (origin - center) / radii;
  vec3 ray = direction / radii;
  float a = dot(ray, ray), b = dot(offset, ray);
  float h = b * b - a * (dot(offset, offset) - 1.0);
  if (h < 0.0) return;
  float t = (-b - sqrt(h)) / a;
  if (t <= 0.0 || t >= hit.distance) return;
  hit.distance = t;
  hit.normal = normalize((origin + direction * t - center) / (radii * radii));
  hit.color = color;
}

void capsule(vec3 origin, vec3 direction, vec3 start, vec3 end, float radius, vec3 color, inout Hit hit) {
  vec3 axis = end - start, offset = origin - start;
  float axisLength = dot(axis, axis), axisRay = dot(axis, direction), axisOffset = dot(axis, offset);
  float a = axisLength - axisRay * axisRay;
  float b = axisLength * dot(direction, offset) - axisOffset * axisRay;
  float c = axisLength * dot(offset, offset) - axisOffset * axisOffset - radius * radius * axisLength;
  float h = b * b - a * c;
  if (h < 0.0) return;
  float t = (-b - sqrt(h)) / a;
  float y = axisOffset + t * axisRay;
  if (y <= 0.0 || y >= axisLength) {
    vec3 cap = y <= 0.0 ? offset : origin - end;
    b = dot(direction, cap);
    h = b * b - (dot(cap, cap) - radius * radius);
    if (h < 0.0) return;
    t = -b - sqrt(h);
  }
  if (t <= 0.0 || t >= hit.distance) return;
  vec3 point = origin + direction * t - start;
  float along = clamp(dot(point, axis) / axisLength, 0.0, 1.0);
  hit.distance = t;
  hit.normal = (point - along * axis) / radius;
  hit.color = color;
}

void box(vec3 origin, vec3 direction, vec3 center, vec3 extent, vec3 color, inout Hit hit) {
  vec3 inverse = 1.0 / direction;
  vec3 n = inverse * (origin - center);
  vec3 k = abs(inverse) * extent;
  vec3 near = -n - k, far = -n + k;
  float tNear = max(max(near.x, near.y), near.z);
  float tFar = min(min(far.x, far.y), far.z);
  if (tNear > tFar || tNear <= 0.0 || tNear >= hit.distance) return;
  hit.distance = tNear;
  hit.normal = -sign(direction) * step(near.yzx, near.xyz) * step(near.zxy, near.xyz);
  hit.color = color;
}

bool nearSphere(vec3 origin, vec3 direction, vec3 center, float radius) {
  vec3 offset = origin - center;
  float b = dot(offset, direction);
  return b * b - (dot(offset, offset) - radius * radius) >= 0.0;
}

void person(vec3 origin, vec3 direction, vec3 hips, bool standing, float seed, inout Hit hit) {
  vec3 clothing[7] = vec3[7](vec3(0.10, 0.12, 0.18), vec3(0.55, 0.56, 0.58), vec3(0.42, 0.10, 0.10), vec3(0.12, 0.28, 0.42),
    vec3(0.78, 0.76, 0.70), vec3(0.20, 0.30, 0.18), vec3(0.62, 0.48, 0.30));
  vec3 skins[4] = vec3[4](vec3(0.80, 0.62, 0.48), vec3(0.66, 0.47, 0.34), vec3(0.48, 0.33, 0.22), vec3(0.32, 0.21, 0.14));
  vec3 hairs[3] = vec3[3](vec3(0.04, 0.035, 0.03), vec3(0.16, 0.10, 0.06), vec3(0.42, 0.42, 0.42));
  float scale = 0.92 + hash1(seed + 17.0) * 0.16;
  vec3 chest = hips + vec3(0, 0.36, 0) * scale;
  if (!nearSphere(origin, direction, (chest + vec3(0, 0.15, 0) + vec3(hips.x, cabinMinimum.y, hips.z + (standing ? 0.0 : 0.4))) * 0.5, standing ? 0.95 : 0.75)) return;
  vec3 shirt = clothing[int(hash1(seed + 7.0) * 7.0) % 7];
  vec3 skin = skins[int(hash1(seed + 13.0) * 4.0) % 4];
  vec3 hair = hairs[int(hash1(seed + 11.0) * 3.0) % 3];
  vec3 neck = chest + vec3(0, 0.2, 0) * scale;
  vec3 head = neck + vec3(0, 0.13, 0) * scale;
  float shoulder = 0.19 * scale;
  capsule(origin, direction, hips + vec3(0, 0.08, 0), chest, 0.15 * scale, shirt, hit);
  capsule(origin, direction, chest + vec3(-shoulder + 0.06, 0.05, 0), chest + vec3(shoulder - 0.06, 0.05, 0), 0.1 * scale, shirt, hit);
  capsule(origin, direction, neck - vec3(0, 0.06, 0), neck, 0.045 * scale, skin, hit);
  ellipsoid(origin, direction, head, vec3(0.08, 0.1, 0.09) * scale, skin, hit);
  ellipsoid(origin, direction, head + vec3(0, 0.035, -0.012) * scale, vec3(0.086, 0.08, 0.094) * scale, hair, hit);
  vec3 trousers[4] = vec3[4](vec3(0.08, 0.09, 0.12), vec3(0.20, 0.22, 0.28), vec3(0.30, 0.27, 0.22), vec3(0.12, 0.12, 0.12));
  vec3 trouser = trousers[int(hash1(seed + 19.0) * 4.0) % 4];
  for (int leg = 0; leg < 2; leg++) {
    vec3 hip = hips + vec3(leg == 0 ? -0.09 : 0.09, 0, 0) * scale;
    if (standing) {
      vec3 foot = vec3(hip.x, cabinMinimum.y + 0.06, hip.z + (leg == 0 ? 0.05 : -0.05));
      capsule(origin, direction, hip, foot, 0.07 * scale, trouser, hit);
    } else {
      vec3 knee = hip + vec3(0, 0.02, 0.42) * scale;
      capsule(origin, direction, hip, knee, 0.075 * scale, trouser, hit);
      capsule(origin, direction, knee, vec3(knee.x, cabinMinimum.y + 0.06, knee.z + 0.04), 0.06 * scale, trouser, hit);
    }
  }
  vec3 leftShoulder = chest + vec3(-shoulder, 0.05, 0);
  vec3 rightShoulder = chest + vec3(shoulder, 0.05, 0);
  if (standing) {
    vec3 grip = vec3(rightShoulder.x + 0.05, 2.42, rightShoulder.z + 0.05);
    capsule(origin, direction, rightShoulder, grip, 0.045 * scale, shirt * 0.9 + skin * 0.1, hit);
    capsule(origin, direction, leftShoulder, leftShoulder + vec3(-0.03, -0.42, 0.04) * scale, 0.045 * scale, shirt * 0.9, hit);
  } else {
    capsule(origin, direction, leftShoulder, hips + vec3(-0.12, 0.06, 0.24) * scale, 0.045 * scale, shirt * 0.9, hit);
    capsule(origin, direction, rightShoulder, hips + vec3(0.12, 0.06, 0.24) * scale, 0.045 * scale, shirt * 0.9, hit);
  }
}

vec3 cabin(vec3 origin, vec3 direction) {
  vec3 inverse = 1.0 / direction;
  vec3 near = min((cabinMinimum - origin) * inverse, (cabinMaximum - origin) * inverse);
  vec3 far = max((cabinMinimum - origin) * inverse, (cabinMaximum - origin) * inverse);
  float enter = max(max(max(near.x, near.y), near.z), 0.0);
  float exit = min(min(far.x, far.y), far.z);
  vec3 point = origin + direction * exit;
  float night = u_night;
  vec3 ambient = mix(vec3(0.42, 0.44, 0.46), cabinLight * 1.1, night);
  vec3 color;
  if (exit == far.y && direction.y > 0.0) {
    float panel = step(0.5, fract(point.z * 0.9));
    color = mix(vec3(0.62, 0.62, 0.60), mix(cabinLight * 1.6, vec3(0.80), 0.25 * panel), night);
  } else if (exit == far.y) {
    color = vec3(0.20, 0.19, 0.18) * ambient;
  } else if (exit == far.x && point.y > 1.37 && point.y < 2.66) {
    color = mix(vec3(0.50, 0.55, 0.60), vec3(0.04, 0.05, 0.07), night);
  } else {
    color = vec3(0.42, 0.42, 0.44) * ambient;
  }
  Hit hit = Hit(exit, vec3(0), vec3(0));
  float zEnter = origin.z + direction.z * enter;
  float zLow = min(zEnter, point.z) - 0.6, zHigh = max(zEnter, point.z) + 0.6;
  float seated = clamp(u_occupancy * 2.0, 0.0, 1.0);
  float standingShare = clamp(u_occupancy * 2.0 - 1.0, 0.0, 1.0);
  const vec3 fabric = vec3(0.16, 0.18, 0.42), plastic = vec3(0.55, 0.56, 0.58), pole = vec3(0.95, 0.72, 0.08);
  for (int row = 0; row < 11; row++) {
    float z = -4.6 + float(row) * 0.85;
    if (z < zLow || z > zHigh) continue;
    for (int side = 0; side < 2; side++) {
      float x = side == 0 ? -0.65 : 0.65;
      box(origin, direction, vec3(x, 1.42, z), vec3(0.4, 0.06, 0.22), fabric, hit);
      box(origin, direction, vec3(x, 1.72, z - 0.25), vec3(0.4, 0.3, 0.04), fabric, hit);
      box(origin, direction, vec3(x, 2.03, z - 0.25), vec3(0.4, 0.025, 0.05), plastic, hit);
      for (int seat = 0; seat < 2; seat++) {
        float seed = float(row * 4 + side * 2 + seat);
        if (hash1(seed) >= seated) continue;
        person(origin, direction, vec3(x + (seat == 0 ? -0.2 : 0.2), 1.5, z - 0.08), false, seed, hit);
      }
    }
    if (row % 2 == 0) {
      capsule(origin, direction, vec3(-0.27, 0.95, z + 0.3), vec3(-0.27, 2.45, z + 0.3), 0.02, pole, hit);
      capsule(origin, direction, vec3(0.27, 0.95, z + 0.3), vec3(0.27, 2.45, z + 0.3), 0.02, pole, hit);
    }
  }
  capsule(origin, direction, vec3(-0.3, 2.45, -5.2), vec3(-0.3, 2.45, 5.0), 0.016, pole, hit);
  capsule(origin, direction, vec3(0.3, 2.45, -5.2), vec3(0.3, 2.45, 5.0), 0.016, pole, hit);
  for (int slot = 0; slot < 14; slot++) {
    float z = -4.2 + float(slot) * 0.62;
    if (z < zLow || z > zHigh) continue;
    float seed = 100.0 + float(slot);
    if (hash1(seed) >= standingShare) continue;
    person(origin, direction, vec3((hash1(seed + 3.0) - 0.5) * 0.3, 1.85, z), true, seed, hit);
  }
  if (hit.distance < exit) {
    float light = 0.5 + 0.5 * clamp(hit.normal.y * 0.5 + 0.5, 0.0, 1.0);
    color = hit.color * ambient * light;
  }
  return color;
}

vec3 livery(vec3 albedo, vec3 p, vec3 n) {
  if (n.y > 0.5) return roofColor;
  bool band = abs(n.x) > 0.5 ? p.y > 1.32 && p.y < 2.74
    : n.z > 0.5 ? p.y > 1.2 && p.y < 2.96
    : n.z < -0.5 && p.y > 1.45 && p.y < 2.96;
  return band ? bandColor : albedo;
}

float pillar(float z, float width) { return step(abs(fract((z - bendCut) / panePitch + 0.5) - 0.5) * panePitch, width); }

int insertKind(vec3 local, vec3 p, vec3 n, float lift, float stretch, int slot) {
  if (stretch > 0.0) {
    if (abs(p.z - (bendCut - stretch * 0.5)) < 0.45) return 3;
    if ((slot != bodySlot && slot != panelSlot) || abs(n.x) < 0.5 || p.y < 1.37 || p.y > 2.66) return 0;
    return pillar(p.z, 0.05) > 0.0 ? 2 : 1;
  }
  float y = local.y - deckCut;
  bool pane = y < lift - 0.12;
  if (abs(n.y) > 0.5 || y < 0.22) return 0;
  if (n.z > 0.5) return pane && abs(local.x) < 1.05 ? 1 : 2;
  if (n.z < -0.5) return pane && abs(local.x) < 0.9 ? 1 : 2;
  if (!pane) return 0;
  return abs(n.x) > 0.9 && abs(local.z) < 5.75 && pillar(local.z, 0.07) == 0.0 ? 1 : 2;
}

vec3 operatorColor(int value) {
  if (value == 1) return vec3(0.40, 0.14, 0.50);
  if (value == 2) return vec3(0.78, 0.08, 0.10);
  if (value == 3) return vec3(0.05, 0.40, 0.42);
  return vec3(0.10, 0.35, 0.78);
}

vec3 ledSign(vec2 uv, vec2 grid, int row, float footprint) {
  vec2 cell = clamp(uv, 0.0, 0.9999) * grid;
  float lit = texelFetch(u_sign, ivec2(cell) + ivec2(0, row), 0).r;
  vec2 size = vec2(textureSize(u_sign, 0));
  float glow = texture(u_sign, (clamp(cell, vec2(0.5), grid - 0.5) + vec2(0, row)) / size).r;
  float dotMask = 1.0 - smoothstep(0.3, 0.46, length(fract(cell) - 0.5));
  float far = clamp((footprint - 0.25) / 0.4, 0.0, 1.0);
  float on = mix(lit * dotMask, glow * 0.8, far);
  float off = mix(dotMask, 0.55, far) * 0.05;
  vec3 amber = vec3(1.0, 0.5, 0.04);
  return amber * (on + off * (1.0 - on)) + amber * (0.15 * u_night) * glow + 0.008;
}

vec3 shade() {
  int slot = int(v_uv.x * u_paletteCount);
  float lift = u_variant.x, stretch = u_variant.y;
  vec3 local = v_local;
  vec3 p = vec3(local.x, local.y > deckCut + lift ? local.y - lift : local.y, local.z - stretch * 0.5);
  bool inserted = (local.y > deckCut && local.y < deckCut + lift && !(local.z > 6.01 && local.y < 2.96))
    || (stretch > 0.0 && p.z >= bendCut - stretch && p.z < bendCut);
  if (p.z < bendCut - stretch) p.z += stretch;
  vec3 n = normalize(v_localNormal);
  float footprint = length(fwidth(p)) / signPitch;
  bool signFace = slot == panelSlot || slot == signGlyphSlot;
  bool glass = slot == windowSlot || slot == windowHighlightSlot;
  if (signFace && p.z > 5.9 && abs(p.x) < 1.0 && p.y > 2.66 && p.y < 2.94) {
    return ledSign(vec2((1.0 - p.x) / 2.0, (2.94 - p.y) / 0.28), vec2(112, 16), 0, footprint);
  }
  int insert = inserted ? insertKind(local, p, n, lift, stretch, slot) : 0;
  vec3 cabinPoint = insert != 1 ? p : stretch > 0.0 ? vec3(local.x, local.y, p.z + stretch * 0.5) : local - vec3(0, lift, 0);
  if ((glass || slot == panelSlot) && n.z < -0.5 && p.z < -5.9 && abs(p.x) < 0.56 && p.y > 2.1 && p.y < 2.38) {
    return ledSign(vec2((p.x + 0.56) / 1.12, (2.38 - p.y) / 0.28), vec2(64, 16), 16, footprint);
  }
  if (glass && n.x < -0.5 && p.x < -1.2 && p.z > 3.04 && p.z < 3.88 && p.y > 2.3 && p.y < 2.58) {
    return ledSign(vec2((3.88 - p.z) / 0.84, (2.58 - p.y) / 0.28), vec2(48, 16), 32, footprint);
  }
  vec3 albedo = texture(u_baseColor, v_uv).rgb;
  float gloss = 1.0 - texture(u_roughness, v_uv).r;
  if (slot == bodySlot) albedo = livery(albedo, p, n);
  bool coated = false;
  vec3 coat = albedo;
  if (u_kids > 0.5) {
    if ((slot == bodySlot || slot == skirtSlot) && !all(equal(albedo, bandColor))) {
      coat = kidsCoat(p, n, smoothstep(0.03, 0.12, length(fwidth(p))));
      coated = true;
    } else if (slot == 2) {
      coat = u_cream;
      coated = true;
    } else if (slot == 13) {
      coat = u_patch;
      coated = true;
    }
  }
  if (u_variant.z > 0.5 && (slot == bodySlot || slot == skirtSlot) && !inserted && abs(n.x) > 0.5) {
    vec2 edge = abs(vec2(p.z - 2.25, p.y - 0.8)) - vec2(0.48, 0.12);
    if (length(max(edge, 0.0)) + min(max(edge.x, edge.y), 0.0) < 0.06) {
      albedo = abs(p.y - 0.74) < 0.022 ? vec3(0.92) : operatorColor(int(u_variant.z + 0.5));
      coated = false;
    }
  }
  if (coated && insert == 0) return kidsLit(coat, normalize(v_normal));
  if (insert == 1) glass = true;
  else if (insert == 2) albedo = bandColor;
  else if (insert == 3) { albedo = vec3(0.035) * (0.7 + 0.6 * step(0.5, fract(p.z * 7.0))); gloss = 0.1; }
  if (all(equal(albedo, bandColor))) gloss *= 0.5;
  vec3 normal = normalize(v_normal);
  float daylight = 1.0 - u_night * 0.65;
  float diffuse = max(dot(normal, u_light), 0.0) * daylight;
  float sky = 0.5 + 0.5 * normal.y;
  vec3 ambient = mix(vec3(0.32, 0.31, 0.30), vec3(0.62, 0.66, 0.72), sky) * daylight;
  vec3 color = albedo * (ambient + diffuse * vec3(0.78, 0.75, 0.70));
  color += gloss * gloss * sky * vec3(0.10, 0.12, 0.15) * daylight;
  if (glass) {
    vec3 direction = normalize(v_local - u_eye);
    vec3 interior = cabin(cabinPoint, direction);
    float facing = abs(dot(n, direction));
    float fresnel = 0.04 + 0.96 * pow(1.0 - facing, 5.0);
    vec3 reflection = mix(vec3(0.58, 0.63, 0.70), vec3(0.05, 0.06, 0.08), u_night);
    float tint = mix(0.75, 1.0, u_night);
    float reflectance = mix(0.08 + fresnel * 0.45, fresnel * 0.4, u_night);
    color = mix(interior * tint, reflection, reflectance);
  } else if (slot == headlightSlot) {
    color = mix(color, vec3(1.6, 1.55, 1.4), u_night);
  } else if (slot == tailLightSlot) {
    color = mix(color, vec3(1.4, 0.08, 0.05), u_night);
  }
  return color;
}

vec3 encode(vec3 c) {
  c = clamp(c, 0.0, 1.0);
  return mix(1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, c * 12.92, vec3(lessThanEqual(c, vec3(0.0031308))));
}

void main() {
  if (u_occluded > 0.5) {
    vec3 view = normalize(u_eye - v_local);
    float rim = 1.0 - abs(dot(normalize(v_localNormal), view));
    float alpha = u_outline.a * (0.18 + 0.82 * rim * rim);
    fragColor = vec4(encode(u_outline.rgb) * alpha, alpha);
    return;
  }
  vec3 color = encode(shade());
  if (u_kids > 0.5) color = unfilter(color);
  fragColor = vec4(color * u_opacity, u_opacity);
}`;

const BUS_SHADOW_VERTEX = `#version 300 es
precision highp float;
uniform mat4 u_matrix, u_model;
uniform vec4 u_variant;
uniform vec3 u_light;
out vec2 v_local;
void main() {
  vec2 corners[4] = vec2[4](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(1, 1));
  vec2 corner = corners[gl_VertexID];
  vec2 extent = vec2(2.3, 7.4 + u_variant.y * 0.5);
  float scale = length(u_model[0].xyz);
  vec4 world = u_model * vec4(corner.x * extent.x, 0.02, corner.y * extent.y, 1);
  world.xz -= u_light.xz * (0.9 + u_variant.x * 0.3) * scale;
  gl_Position = u_matrix * vec4(world.x, world.z, world.y, 1);
  v_local = corner * extent;
}`;

const BUS_SHADOW_FRAGMENT = `#version 300 es
precision highp float;
uniform vec4 u_variant;
uniform float u_shadowOpacity, u_night;
in vec2 v_local;
out vec4 fragColor;
void main() {
  vec2 body = vec2(1.25, 6.0 + u_variant.y * 0.5);
  vec2 q = abs(v_local) - body;
  float distance = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
  float alpha = u_shadowOpacity * (1.0 - u_night * 0.6) * (1.0 - smoothstep(-0.6, 1.0, distance));
  fragColor = vec4(0, 0, 0, alpha);
}`;

const BUS_KINDS = { single: { lift: 0, stretch: 0 }, double: { lift: 1.1, stretch: 0 } };
const BUS_LIVERIES = { SBST: 1, SMRT: 2, TTS: 3, GAS: 4 };
const BUS_OCCUPANCY = { "#00ab35": 0.3, "#ff9300": 0.68, "#de2121": 0.97 };
const BUS_OUTLINE = [0.45, 0.82, 1.0, 0.6];

const busScale = (zoom) => clamp(30 / (BUS_LENGTH * pixelsPerMeter(zoom)), 1, 4);

// RouteBusSign.render: the front sign's destination and number, then the rear and side numbers,
// as a 112 × 48 one-bit mask the shader reads as LED dots.
function renderSign({ number, destination }) {
  const canvas = document.createElement("canvas");
  canvas.width = 112;
  canvas.height = 48;
  const context = canvas.getContext("2d");
  context.fillStyle = "#000";
  context.fillRect(0, 0, 112, 48);
  context.fillStyle = "#fff";
  context.textBaseline = "middle";
  const draw = (text, font, x, y, width, alignment) => {
    context.font = font;
    const measured = context.measureText(text).width;
    const scale = Math.min(1, width / Math.max(measured, 1));
    context.save();
    context.translate(x + (width - measured * scale) * alignment, y + 8.5);
    context.scale(scale, 1);
    context.fillText(text, 0, 0);
    context.restore();
    return measured * scale;
  };
  const heavy = "800 20px -apple-system, BlinkMacSystemFont, system-ui, sans-serif";
  const condensed = (size) => `700 ${size}px "SF Compact Text", "Arial Narrow", -apple-system, system-ui, sans-serif`;
  context.font = heavy;
  const numberWidth = draw(number, heavy, 72, 0, 39, 1);
  const space = 112 - numberWidth - 6;
  const text = (destination || "").toUpperCase();
  const words = text.split(" ");
  context.font = condensed(12.5);
  if (context.measureText(text).width * 0.85 <= space || words.length < 2) {
    draw(text, condensed(12.5), 1, 0, space, 0);
  } else {
    let best = 1;
    for (let i = 1; i < words.length; i++) {
      if (Math.abs(words.slice(0, i).join(" ").length - words.slice(i).join(" ").length) < Math.abs(words.slice(0, best).join(" ").length - words.slice(best).join(" ").length)) best = i;
    }
    draw(words.slice(0, best).join(" "), condensed(8.5), 1, -4, space, 0);
    draw(words.slice(best).join(" "), condensed(8.5), 1, 4, space, 0);
  }
  draw(number, heavy, 2, 16, 60, 0.5);
  draw(number, heavy, 2, 32, 44, 0.5);
  const pixels = context.getImageData(0, 0, 112, 48).data;
  const mask = new Uint8Array(112 * 48);
  for (let i = 0; i < mask.length; i++) mask[i] = pixels[i * 4] > 110 ? 255 : 0;
  return mask;
}

function invert(m) {
  const inv = new Float64Array(16);
  inv[0] = m[5] * m[10] * m[15] - m[5] * m[11] * m[14] - m[9] * m[6] * m[15] + m[9] * m[7] * m[14] + m[13] * m[6] * m[11] - m[13] * m[7] * m[10];
  inv[4] = -m[4] * m[10] * m[15] + m[4] * m[11] * m[14] + m[8] * m[6] * m[15] - m[8] * m[7] * m[14] - m[12] * m[6] * m[11] + m[12] * m[7] * m[10];
  inv[8] = m[4] * m[9] * m[15] - m[4] * m[11] * m[13] - m[8] * m[5] * m[15] + m[8] * m[7] * m[13] + m[12] * m[5] * m[11] - m[12] * m[7] * m[9];
  inv[12] = -m[4] * m[9] * m[14] + m[4] * m[10] * m[13] + m[8] * m[5] * m[14] - m[8] * m[6] * m[13] - m[12] * m[5] * m[10] + m[12] * m[6] * m[9];
  inv[1] = -m[1] * m[10] * m[15] + m[1] * m[11] * m[14] + m[9] * m[2] * m[15] - m[9] * m[3] * m[14] - m[13] * m[2] * m[11] + m[13] * m[3] * m[10];
  inv[5] = m[0] * m[10] * m[15] - m[0] * m[11] * m[14] - m[8] * m[2] * m[15] + m[8] * m[3] * m[14] + m[12] * m[2] * m[11] - m[12] * m[3] * m[10];
  inv[9] = -m[0] * m[9] * m[15] + m[0] * m[11] * m[13] + m[8] * m[1] * m[15] - m[8] * m[3] * m[13] - m[12] * m[1] * m[11] + m[12] * m[3] * m[9];
  inv[13] = m[0] * m[9] * m[14] - m[0] * m[10] * m[13] - m[8] * m[1] * m[14] + m[8] * m[2] * m[13] + m[12] * m[1] * m[10] - m[12] * m[2] * m[9];
  inv[2] = m[1] * m[6] * m[15] - m[1] * m[7] * m[14] - m[5] * m[2] * m[15] + m[5] * m[3] * m[14] + m[13] * m[2] * m[7] - m[13] * m[3] * m[6];
  inv[6] = -m[0] * m[6] * m[15] + m[0] * m[7] * m[14] + m[4] * m[2] * m[15] - m[4] * m[3] * m[14] - m[12] * m[2] * m[7] + m[12] * m[3] * m[6];
  inv[10] = m[0] * m[5] * m[15] - m[0] * m[7] * m[13] - m[4] * m[1] * m[15] + m[4] * m[3] * m[13] + m[12] * m[1] * m[7] - m[12] * m[3] * m[5];
  inv[14] = -m[0] * m[5] * m[14] + m[0] * m[6] * m[13] + m[4] * m[1] * m[14] - m[4] * m[2] * m[13] - m[12] * m[1] * m[6] + m[12] * m[2] * m[5];
  inv[3] = -m[1] * m[6] * m[11] + m[1] * m[7] * m[10] + m[5] * m[2] * m[11] - m[5] * m[3] * m[10] - m[9] * m[2] * m[7] + m[9] * m[3] * m[6];
  inv[7] = m[0] * m[6] * m[11] - m[0] * m[7] * m[10] - m[4] * m[2] * m[11] + m[4] * m[3] * m[10] + m[8] * m[2] * m[7] - m[8] * m[3] * m[6];
  inv[11] = -m[0] * m[5] * m[11] + m[0] * m[7] * m[9] + m[4] * m[1] * m[11] - m[4] * m[3] * m[9] - m[8] * m[1] * m[7] + m[8] * m[3] * m[5];
  inv[15] = m[0] * m[5] * m[10] - m[0] * m[6] * m[9] - m[4] * m[1] * m[10] + m[4] * m[2] * m[9] + m[8] * m[1] * m[6] - m[8] * m[2] * m[5];
  const det = m[0] * inv[0] + m[1] * inv[4] + m[2] * inv[8] + m[3] * inv[12];
  return inv.map((v) => v / det);
}

function glProgram(gl, vertex, fragment) {
  const result = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(result, shader);
  }
  gl.linkProgram(result);
  if (!gl.getProgramParameter(result, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(result));
  const uniforms = {};
  for (let i = 0; i < gl.getProgramParameter(result, gl.ACTIVE_UNIFORMS); i++) {
    const name = gl.getActiveUniform(result, i).name;
    uniforms[name] = gl.getUniformLocation(result, name);
  }
  return { program: result, uniforms };
}

const POLE_HEIGHT = 3.07;
const CURB_OFFSET = 4;

class SceneryLayer {
  constructor() {
    this.id = "scenery";
    this.type = "custom";
    this.renderingMode = "3d";
    this.count = 0;
    this.anchor = null;
    this.epoch = performance.now();
    this.wind = [0, 0];
    this.overcast = 0;
    this.dark = false;
    this.stops = [];
    this.buses = [];
    this.signs = new Map();
  }

  get now() { return (performance.now() - this.epoch) / 1000; }

  onAdd(map, gl) {
    this.map = map;
    this.gl = gl;
    const program = (vertex, fragment) => glProgram(gl, vertex, fragment);
    this.scenery = program(SCENERY_VERTEX, SCENERY_FRAGMENT);
    this.cast = program(CAST_VERTEX, CAST_FRAGMENT);
    this.busProgram = program(BUS_VERTEX, BUS_FRAGMENT);
    this.busShadow = program(BUS_SHADOW_VERTEX, BUS_SHADOW_FRAGMENT);
    const mesh = (builder, instances) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(builder.vertices), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 32, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 32, 16);
      gl.bindBuffer(gl.ARRAY_BUFFER, instances);
      for (const [location, offset] of [[2, 0], [3, 16]]) {
        gl.enableVertexAttribArray(location);
        gl.vertexAttribPointer(location, 4, gl.FLOAT, false, 32, offset);
        gl.vertexAttribDivisor(location, 1);
      }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(builder.indices), gl.STATIC_DRAW);
      gl.bindVertexArray(null);
      return { vao, count: builder.indices.length };
    };
    this.instanceBuffer = gl.createBuffer();
    this.poleBuffer = gl.createBuffer();
    this.shelterBuffer = gl.createBuffer();
    this.tree = mesh(treeMesh(), this.instanceBuffer);
    this.shadow = mesh(treeShadowMesh(), this.instanceBuffer);
    this.pole = mesh(stopPoleMesh(), this.poleBuffer);
    this.shelter = mesh(shelterMesh(), this.shelterBuffer);
    // Muffin: the app's four kids shelters, one per stop by its code, and the kids stop pole.
    this.kidsShelterBuffers = [0, 1, 2, 3].map(() => gl.createBuffer());
    this.kidsShelters = Muffin.shelterBuilders(MeshBuilder).map((builder, i) => mesh(builder, this.kidsShelterBuffers[i]));
    this.kidsPole = mesh(Muffin.poleBuilder(MeshBuilder), this.poleBuffer);
    this.empty = gl.createVertexArray();
    this.loadBus();
    if (this.pending) this.upload(this.pending);
  }

  async loadBus() {
    const gl = this.gl;
    const image = (url) => new Promise((resolve, reject) => {
      const element = new Image();
      element.onload = () => resolve(element);
      element.onerror = reject;
      element.src = url;
    });
    const [buffer, color, roughness] = await Promise.all([
      fetch("data/bus.bin").then((response) => response.arrayBuffer()), image("images/bus-color.png"), image("images/bus-roughness.png"),
    ]);
    const header = new Uint32Array(buffer, 4, 2);
    const [vertexCount, indexCount] = header;
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(buffer, 12, vertexCount * 8), gl.STATIC_DRAW);
    for (const [location, size, offset] of [[0, 3, 0], [1, 3, 12], [2, 2, 24]]) {
      gl.enableVertexAttribArray(location);
      gl.vertexAttribPointer(location, size, gl.FLOAT, false, 32, offset);
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(buffer, 12 + vertexCount * 32, indexCount), gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    const texture = (source, format) => {
      const result = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, result);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, format, gl.RGBA, gl.UNSIGNED_BYTE, source);
      for (const [key, value] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, key, value);
      return result;
    };
    this.bus = { vao, count: indexCount, baseColor: texture(color, gl.SRGB8_ALPHA8), roughness: texture(roughness, gl.RGBA8), paletteCount: Math.max(1, color.width / 32) };
    this.map.triggerRepaint();
  }

  signTexture(sign) {
    const key = `${sign.number}|${sign.destination}`;
    if (!this.signs.has(key)) {
      const gl = this.gl;
      const texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 112, 48, 0, gl.RED, gl.UNSIGNED_BYTE, renderSign(sign));
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
      for (const [k, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, value);
      this.signs.set(key, texture);
    }
    return this.signs.get(key);
  }

  setTrees(anchor, trees, births) {
    this.treeAnchor = anchor;
    const now = this.now;
    const data = new Float32Array(trees.length * 8);
    trees.forEach((tree, i) => {
      const seed = (tree.hash % 10000) / 10000;
      const k = `${Math.round(tree.x)},${Math.round(tree.y)}`;
      if (!births.has(k)) births.set(k, now);
      data.set([tree.x, births.get(k), tree.y, seed * Math.PI * 2, tree.scale, seed, tree.width, 0], i * 8);
    });
    if (this.gl) this.upload(data); else this.pending = data;
  }

  upload(data) {
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.instanceBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    this.count = data.length / 8;
    this.pending = null;
    this.map.triggerRepaint();
  }

  local(lngLat) {
    const point = maplibregl.MercatorCoordinate.fromLngLat(lngLat);
    const scale = this.anchor.meterInMercatorCoordinateUnits();
    return [(point.x - this.anchor.x) / scale, (point.y - this.anchor.y) / scale];
  }

  // RouteStopLayer: each stop's pole sits on the kerb to the left of the traffic, scaled up
  // when zoomed out, with its shelter set back behind it.
  stopInstances(zoom) {
    const ppm = pixelsPerMeter(zoom);
    const scale = Math.max(1, 14 / (POLE_HEIGHT * ppm));
    const across = Math.max(CURB_OFFSET, Math.min(CURB_OFFSET * scale, 7 / ppm));
    const poles = new Float32Array(this.stops.length * 8), shelters = new Float32Array(this.stops.length * 8);
    const variants = [[], [], [], []];
    this.stops.forEach((stop, i) => {
      const [x, z] = this.local(stop.lngLat);
      const h = (stop.heading * Math.PI) / 180;
      const forward = [Math.sin(h), -Math.cos(h)], left = [-Math.cos(h), -Math.sin(h)];
      poles.set([x + left[0] * across, -10, z + left[1] * across, h, 1, 1, POLE_HEIGHT, 0.28], i * 8);
      const back = across + 2.4;
      const shelter = [x + left[0] * back - forward[0] * 4, -10, z + left[1] * back - forward[1] * 4, h + Math.PI / 2, 1, 0, 1, 0];
      shelters.set(shelter, i * 8);
      variants[Muffin.shelterVariant(stop.code ?? "0")].push(...shelter);
    });
    return { poles, shelters, variants: variants.map((list) => new Float32Array(list)), scale };
  }

  render(gl, options) {
    const zoom = this.map.getZoom();
    const grow = clamp((zoom - 14.6) / (15.2 - 14.6), 0, 1);
    if (!this.anchor || grow <= 0) return;
    const frame = (anchor) => {
      const scale = anchor.meterInMercatorCoordinateUnits();
      return multiply(options.defaultProjectionData.mainMatrix, [scale, 0, 0, 0, 0, scale, 0, 0, 0, 0, scale, 0, anchor.x, anchor.y, 0, 1]);
    };
    const matrix = frame(this.anchor);
    const treeMatrix = this.treeAnchor ? frame(this.treeAnchor) : matrix;
    const now = this.now;
    const sun = this.dark ? NIGHT_SUN : DAY_SUN;
    const night = this.dark ? 1 : 0;
    const setUniforms = ({ program, uniforms }, visibility, fadeStart, fadeEnd, target = matrix) => {
      gl.useProgram(program);
      gl.uniformMatrix4fv(uniforms.u_matrix, false, target);
      gl.uniform4f(uniforms.u_light, sun[0], sun[1], sun[2], night);
      gl.uniform4f(uniforms.u_focus, 0, 0, 0, fadeStart);
      gl.uniform4f(uniforms.u_options, fadeEnd, 1, visibility, now);
      gl.uniform4f(uniforms.u_sky, 1, 1, 1, 0);
      gl.uniform4f(uniforms.u_wind, this.wind[0], this.wind[1], 0, this.overcast);
    };
    const instanced = (target, count) => {
      gl.bindVertexArray(target.vao);
      gl.drawElementsInstanced(gl.TRIANGLES, target.count, gl.UNSIGNED_SHORT, 0, count);
    };
    const { poles, shelters, variants } = this.stopInstances(zoom);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.poleBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, poles, gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.shelterBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, shelters, gl.DYNAMIC_DRAW);
    const stops = this.stops.length;
    const muffin = muffinStyle();
    const pole = muffin ? this.kidsPole : this.pole;
    if (muffin) {
      variants.forEach((list, i) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, this.kidsShelterBuffers[i]);
        gl.bufferData(gl.ARRAY_BUFFER, list, gl.DYNAMIC_DRAW);
      });
    }
    const drawShelters = () => {
      if (!muffin) {
        if (stops) instanced(this.shelter, stops);
        return;
      }
      variants.forEach((list, i) => { if (list.length) instanced(this.kidsShelters[i], list.length / 8); });
    };

    gl.disable(gl.CULL_FACE);
    gl.disable(gl.STENCIL_TEST);
    gl.enable(gl.DEPTH_TEST);

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LESS);
    gl.depthMask(true);
    setUniforms(this.cast, grow, SCENERY_RADIUS - SCENERY_FADE, SCENERY_RADIUS, treeMatrix);
    if (this.count) instanced(this.shadow, this.count);
    setUniforms(this.cast, 1, 1e9, 2e9);
    if (stops) instanced(pole, stops);
    setUniforms(this.cast, grow, 1e9, 2e9);
    drawShelters();

    gl.disable(gl.BLEND);
    gl.depthFunc(gl.LEQUAL);
    setUniforms(this.scenery, grow, SCENERY_RADIUS - SCENERY_FADE, SCENERY_RADIUS, treeMatrix);
    if (this.count) instanced(this.tree, this.count);
    setUniforms(this.scenery, 1, 1e9, 2e9);
    if (stops) instanced(pole, stops);
    setUniforms(this.scenery, grow, 1e9, 2e9);
    drawShelters();

    if (this.bus) this.renderBuses(gl, matrix, sun, night, zoom);
    gl.bindVertexArray(null);
    gl.depthMask(true);
    gl.disable(gl.BLEND);

    if (now - this.latestBirth < 1.5 || Math.hypot(...this.wind) > 3) this.map.triggerRepaint();
  }

  renderBuses(gl, matrix, sun, night, zoom) {
    const size = busScale(zoom);
    const swizzle = [1, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 1];
    const kids = muffinStyle() ? Muffin.setup(gl) : null;
    const time = reduceMotion ? 0 : this.now % 3600;
    const world = invert(multiply(matrix, swizzle));
    const camera = [world[8], world[9], world[10]].map((v) => v / (world[11] || 1));
    for (const bus of this.buses) {
      const opacity = bus.opacity * clamp((zoom - 14) / 0.5, 0, 1);
      if (opacity < 0.01 || bus.state === "gone" && bus.opacity <= 0) continue;
      const heading = bus.route.heading(bus.distance);
      const h = (heading * Math.PI) / 180;
      const [px, py] = bus.position;
      const [x, z] = this.local(toLngLat([px - Math.cos(h) * 1.6, py - Math.sin(h) * 1.6]));
      const angle = Math.PI - h;
      const c = Math.cos(angle) * size, s = Math.sin(angle) * size;
      const model = [-c, 0, s, 0, 0, size, 0, 0, s, 0, c, 0, x, 0, z, 1];
      const eyeMatrix = invert(multiply(multiply(matrix, swizzle), model));
      const eyePoint = [0, 1, 2, 3].map((row) => eyeMatrix[8 + row]);
      const eye = Math.abs(eyePoint[3]) > 1e-12 ? eyePoint.slice(0, 3).map((v) => v / eyePoint[3]) : [0, 1000, 0];
      const kind = BUS_KINDS[bus.kind];
      const livery = BUS_LIVERIES[Object.keys(OPERATORS).find((key) => OPERATORS[key] === bus.route.operator)] ?? 0;

      const shadow = this.busShadow;
      gl.useProgram(shadow.program);
      gl.uniformMatrix4fv(shadow.uniforms.u_matrix, false, matrix);
      gl.uniformMatrix4fv(shadow.uniforms.u_model, false, model);
      gl.uniform4f(shadow.uniforms.u_variant, kind.lift, kind.stretch, livery, 0);
      gl.uniform3f(shadow.uniforms.u_light, sun[0], sun[1], sun[2]);
      gl.uniform1f(shadow.uniforms.u_shadowOpacity, 0.32 * opacity);
      gl.uniform1f(shadow.uniforms.u_night, night);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(false);
      gl.bindVertexArray(this.empty);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // Muffin: the RouteBusLayer bob and pitch, and the trail's ground marks under the bus.
      const animal = kids ? Muffin.animal(bus.route.service) : 0;
      const palette = kids ? Muffin.colours(animal) : null;
      const play = [0, 0, 0, 0];
      let trail = null;
      if (kids) {
        if (!reduceMotion && bus.speed > 0.25) {
          const movement = Math.min((bus.speed - 0.25) / 2, 1);
          const phase = (time * 5.2 + bus.phase) % (Math.PI * 2);
          play[1] = (1 - Math.cos(phase)) * 0.045 * movement;
          play[2] = Math.sin(phase) * 0.012 * movement;
        }
        trail = Muffin.trail(bus, size, (at) => {
          const a = (bus.route.heading(at) * Math.PI) / 180;
          const [rx, ry] = bus.route.at(at);
          return [this.local(toLngLat([rx - Math.cos(a) * 1.6, ry - Math.sin(a) * 1.6])), [Math.sin(a), -Math.cos(a)]];
        });
        this.drawKidsMarks(gl, kids, trail.ground, matrix, sun, night, opacity, size, time, animal, palette);
      }

      const program = this.busProgram, u = program.uniforms;
      gl.useProgram(program.program);
      gl.uniformMatrix4fv(u.u_matrix, false, matrix);
      gl.uniformMatrix4fv(u.u_model, false, model);
      gl.uniform4f(u.u_variant, kind.lift, kind.stretch, livery, 0);
      gl.uniform1f(u.u_paletteCount, this.bus.paletteCount);
      gl.uniform3f(u.u_light, sun[0], sun[1], sun[2]);
      gl.uniform3f(u.u_eye, eye[0], eye[1], eye[2]);
      gl.uniform4f(u.u_outline, BUS_OUTLINE[0], BUS_OUTLINE[1], BUS_OUTLINE[2], BUS_OUTLINE[3] * opacity);
      gl.uniform1f(u.u_occupancy, BUS_OCCUPANCY[bus.load.color] ?? 0.5);
      gl.uniform1f(u.u_night, night);
      gl.uniform1f(u.u_opacity, opacity);
      gl.uniform4f(u.u_play, ...play);
      gl.uniform1f(u.u_kids, kids ? 1 : 0);
      gl.uniform1f(u.u_animal, animal);
      if (palette) {
        gl.uniform3f(u.u_fur, ...palette.fur);
        gl.uniform3f(u.u_cream, ...palette.cream);
        gl.uniform3f(u.u_patch, ...palette.patch);
      }
      for (const [unit, texture, name] of [[0, this.bus.baseColor, "u_baseColor"], [1, this.bus.roughness, "u_roughness"], [2, this.signTexture(bus.sign), "u_sign"]]) {
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.uniform1i(u[name], unit);
      }
      gl.bindVertexArray(this.bus.vao);
      gl.uniform1f(u.u_occluded, 1);
      gl.depthFunc(gl.GREATER);
      gl.drawElements(gl.TRIANGLES, this.bus.count, gl.UNSIGNED_SHORT, 0);
      gl.uniform1f(u.u_occluded, 0);
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(true);
      if (opacity >= 1) gl.disable(gl.BLEND);
      gl.drawElements(gl.TRIANGLES, this.bus.count, gl.UNSIGNED_SHORT, 0);

      if (kids) {
        const decoration = kids.decorationFor(animal, kind.lift), d = kids.decoration.uniforms;
        gl.useProgram(kids.decoration.program);
        gl.uniformMatrix4fv(d.u_matrix, false, matrix);
        gl.uniformMatrix4fv(d.u_model, false, model);
        gl.uniform4f(d.u_play, ...play);
        gl.uniform1f(d.u_wag, reduceMotion ? 0 : Math.sin(time * 5.5 + bus.phase * 3) * 0.2);
        gl.uniform3f(d.u_light, sun[0], sun[1], sun[2]);
        gl.uniform1f(d.u_night, night);
        gl.uniform1f(d.u_opacity, opacity);
        for (const name of ["fur", "cream", "pink", "tailTip", "patch"]) gl.uniform3f(d[`u_${name}`], ...palette[name]);
        gl.bindVertexArray(decoration.vao);
        gl.drawElements(gl.TRIANGLES, decoration.count, gl.UNSIGNED_INT, 0);
        this.drawKidsSprouts(gl, kids, trail, matrix, sun, night, opacity, size, time, palette);
        if (!reduceMotion) {
          const forward = [Math.sin(h), -Math.cos(h)], side = [Math.cos(h), Math.sin(h)];
          const reach = (BUS_LENGTH / 2 + 0.2) * size;
          const tailpipe = [x + side[0] * 0.75 * size - forward[0] * reach, z + side[1] * 0.75 * size - forward[1] * reach];
          this.drawKidsTreats(gl, kids, Muffin.exhaust(bus, this.now, size, tailpipe, forward), matrix, sun, night, opacity, size, camera);
        }
      }
    }
    gl.activeTexture(gl.TEXTURE0);
  }

  // RouteKidsMark.draw: soft flower shadows and paw prints, blended onto the ground.
  drawKidsMarks(gl, kids, marks, matrix, sun, night, opacity, size, time, animal, palette) {
    if (!marks.length) return;
    const m = kids.mark.uniforms;
    gl.useProgram(kids.mark.program);
    gl.uniformMatrix4fv(m.u_matrix, false, matrix);
    gl.uniform3f(m.u_light, sun[0], sun[1], sun[2]);
    gl.uniform1f(m.u_night, night);
    gl.uniform1f(m.u_time, time);
    gl.uniform1f(m.u_moving, reduceMotion ? 0 : 1);
    gl.uniform1f(m.u_size, size);
    gl.uniform1f(m.u_opacity, opacity);
    gl.uniform1f(m.u_animal, animal);
    gl.uniform3f(m.u_patch, ...palette.patch);
    gl.bindBuffer(gl.ARRAY_BUFFER, kids.instances);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(marks.flat()), gl.DYNAMIC_DRAW);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(false);
    gl.bindVertexArray(kids.marks);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, marks.length);
  }

  // RouteExhaustCloud: the treats a bus puffs out as it pulls away.
  drawKidsTreats(gl, kids, puffs, matrix, sun, night, opacity, size, camera) {
    if (!puffs.length) return;
    const t = kids.treat.uniforms;
    gl.useProgram(kids.treat.program);
    gl.uniformMatrix4fv(t.u_matrix, false, matrix);
    gl.uniform3f(t.u_light, sun[0], sun[1], sun[2]);
    gl.uniform3f(t.u_eye, camera[0], camera[1], camera[2]);
    gl.uniform1f(t.u_night, night);
    gl.uniform1f(t.u_size, size);
    gl.uniform1f(t.u_opacity, opacity);
    gl.bindBuffer(gl.ARRAY_BUFFER, kids.instances);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(puffs.flat()), gl.DYNAMIC_DRAW);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(false);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.BACK);
    gl.frontFace(gl.CCW);
    gl.bindVertexArray(kids.treats.vao);
    gl.drawElementsInstanced(gl.TRIANGLES, kids.treats.count, gl.UNSIGNED_INT, 0, puffs.length);
    gl.disable(gl.CULL_FACE);
    gl.depthMask(true);
  }

  // RouteKidsBusDecorations.drawSprouts: the flowers and grass themselves.
  drawKidsSprouts(gl, kids, trail, matrix, sun, night, opacity, size, time, palette) {
    const s = kids.sprout.uniforms;
    gl.useProgram(kids.sprout.program);
    gl.uniformMatrix4fv(s.u_matrix, false, matrix);
    gl.uniform3f(s.u_light, sun[0], sun[1], sun[2]);
    gl.uniform1f(s.u_night, night);
    gl.uniform1f(s.u_time, time);
    gl.uniform1f(s.u_moving, reduceMotion ? 0 : 1);
    gl.uniform1f(s.u_size, size);
    gl.uniform1f(s.u_opacity, opacity);
    gl.uniform3f(s.u_pink, ...palette.pink);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    for (const [mesh, marks] of [[kids.flower, trail.flowers], [kids.grass, trail.grass]]) {
      if (!marks.length) continue;
      gl.bindBuffer(gl.ARRAY_BUFFER, kids.instances);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(marks.flat()), gl.DYNAMIC_DRAW);
      gl.bindVertexArray(mesh.vao);
      gl.drawElementsInstanced(gl.TRIANGLES, mesh.count, gl.UNSIGNED_INT, 0, marks.length);
    }
  }
}

function multiply(a, b) {
  const out = new Float32Array(16);
  for (let column = 0; column < 4; column++) {
    for (let row = 0; row < 4; row++) {
      let sum = 0;
      for (let k = 0; k < 4; k++) sum += a[k * 4 + row] * b[column * 4 + k];
      out[column * 4 + row] = sum;
    }
  }
  return out;
}

function collectScenery(map, anchor) {
  const scale = anchor.meterInMercatorCoordinateUnits();
  const local = ([lng, lat]) => {
    const point = maplibregl.MercatorCoordinate.fromLngLat([lng, lat]);
    return [(point.x - anchor.x) / scale, (point.y - anchor.y) / scale];
  };
  const roads = [];
  for (const feature of map.querySourceFeatures("openmaptiles", { sourceLayer: "transportation" })) {
    const halfWidth = ROAD_HALF_WIDTHS[feature.properties.class];
    if (!halfWidth) continue;
    const { type, coordinates } = feature.geometry;
    const lines = type === "LineString" ? [coordinates] : type === "MultiLineString" ? coordinates : [];
    for (const line of lines) roads.push({ points: line.map(local), halfWidth, lined: LINED_ROADS.has(feature.properties.class) });
  }
  const buildings = [];
  for (const feature of map.querySourceFeatures("openmaptiles", { sourceLayer: "building" })) {
    const { type, coordinates } = feature.geometry;
    const polygons = type === "Polygon" ? [coordinates] : type === "MultiPolygon" ? coordinates : [];
    for (const polygon of polygons) buildings.push(polygon[0].map(local));
  }
  return { roads, buildings, local };
}

function updateScenery() {
  const { map, scenery } = state;
  if (!scenery || !map.getLayer("building-3d")) return;
  const anchor = maplibregl.MercatorCoordinate.fromLngLat(state.stop.lngLat);
  const { roads, buildings, local } = collectScenery(map, anchor);
  if (!roads.length) return;
  const scale = anchor.meterInMercatorCoordinateUnits();
  const frame = { absolute: [anchor.x / scale, anchor.y / scale] };
  const runs = state.crowns?.areas[state.area.key] ?? [];
  const [originLng, originLat] = state.crowns?.origin ?? [0, 0];
  const crowns = [];
  for (let i = 0; i < runs.length; i += 4) {
    const [x, y] = local([originLng + runs[i] / 1e6, originLat + runs[i + 1] / 1e6]);
    crowns.push([x, y, runs[i + 2], runs[i + 3]]);
  }
  const stops = state.area.stops.map((stop) => local(stop.lngLat));
  const trees = generateTrees(frame, roads, buildings, crowns, stops);
  if (state.sceneryKey !== state.stop.code) state.births = new Map();
  state.sceneryKey = state.stop.code;
  const before = state.births.size;
  scenery.setTrees(anchor, trees, state.births);
  if (state.births.size > before) scenery.latestBirth = scenery.now;
}

function syncScenery() {
  const layer = state.scenery;
  if (!layer || !state.stop) return;
  layer.anchor = maplibregl.MercatorCoordinate.fromLngLat(state.stop.lngLat);
  layer.buses = state.buses;
  layer.stops = state.area.stops.map((stop) => {
    const entry = stop.services.find((service) => service.line);
    return { code: stop.code, lngLat: stop.lngLat, heading: entry ? new Route(entry).heading(entry.stopAt) : 0 };
  });
  state.map.triggerRepaint();
}

function addScenery() {
  state.scenery = new SceneryLayer();
  state.scenery.dark = state.dark;
  state.scenery.latestBirth = -Infinity;
  applySkyToScenery();
  const layers = state.map.getStyle().layers;
  const above = layers.findIndex((layer) => layer.id === "building-3d");
  state.map.addLayer(state.scenery, layers[above + 1]?.id);
  state.sceneryKey = null;
  state.sceneryDirty = true;
  syncScenery();
}

function applySkyToScenery() {
  if (!state.scenery || !state.sky) return;
  state.scenery.wind = state.sky.wind;
  state.scenery.overcast = Math.min(1, state.sky.cloud * 0.7 + state.sky.rain);
  if (state.weatherLayer) state.weatherLayer.sky = state.sky;
  state.map.triggerRepaint();
}

// Weather in the map: the app's MapWeatherLayer and WeatherShaders.metal. World-anchored drops
// and ground splashes in the map's depth buffer, a noise-textured cloud layer seen when zoomed
// out, and the clouds' shadows on the ground.

const MAXIMUM_DROPS = 2600;
const MAXIMUM_SPLASHES = 700;
const MAXIMUM_CLOUDS = 200;
const CLOUD_SPAN = 30000;
const LOWEST_CLOUD = 900;
const REANCHOR_METERS = 4000;

const WEATHER_VERTEX = `#version 300 es
precision highp float;
uniform mat4 u_matrix;
uniform vec4 u_volume, u_options, u_viewport, u_wind, u_cloud, u_shadow, u_origin;
out vec2 v_local;
out float v_alpha, v_seed;
const float cloudSpan = ${CLOUD_SPAN}.0;
const vec2 corners[4] = vec2[4](vec2(-1, -1), vec2(1, -1), vec2(-1, 1), vec2(1, 1));
float weatherHash(float n) { return fract(sin(n) * 43758.5453); }
vec2 weatherWrap(vec2 p, vec2 center, float size) { return center + (fract((p - center) / size + 0.5) - 0.5) * size; }
vec4 project(vec2 ground, float height) { return u_matrix * vec4(ground, height, 1.0); }
vec2 weatherGust(vec2 ground) {
  float gust = 1.0 + 0.25 * sin(u_options.x * 0.9 + ground.x * 0.013) * sin(u_options.x * 0.37 + ground.y * 0.011);
  return u_wind.xy * gust;
}
void cloud(out vec2 center, out float altitude, out float radius) {
  float n = float(gl_InstanceID) + 0.5;
  vec2 seed = vec2(weatherHash(n * 4.13 + 0.3), weatherHash(n * 6.71 + 0.9)) * cloudSpan;
  center = weatherWrap(seed - u_origin.xy, u_volume.xy, cloudSpan);
  altitude = mix(900.0, 1400.0, weatherHash(n * 9.1));
  radius = mix(900.0, 2400.0, weatherHash(n * 3.3 + 1.7));
  v_seed = weatherHash(n * 7.7);
}
`;

const DROP_VERTEX = WEATHER_VERTEX + `
void main() {
  float n = float(gl_InstanceID);
  float size = u_volume.z;
  vec2 ground = weatherWrap(vec2(weatherHash(n * 1.37 + 0.11), weatherHash(n * 2.71 + 0.53)) * size, u_volume.xy, size);
  float speed = mix(0.85, 1.15, weatherHash(n * 3.17 + 0.7));
  float fall = fract(u_options.x * speed / u_options.y + weatherHash(n * 5.3 + 0.2));
  float height = u_volume.w * (1.0 - fall);
  float span = u_viewport.w * speed;
  vec2 slant = weatherGust(ground);
  vec4 tail = project(ground + slant * (height + span), height + span);
  vec4 head = project(ground + slant * height, height);
  v_seed = 0.0;
  if (tail.w <= 0.0 || head.w <= 0.0) {
    gl_Position = vec4(2, 2, 2, 1);
    v_local = vec2(0);
    v_alpha = 0.0;
    return;
  }
  vec2 halfViewport = u_viewport.xy * 0.5;
  vec2 direction = (head.xy / head.w - tail.xy / tail.w) * halfViewport;
  float reach = length(direction);
  vec2 along = reach > 0.001 ? direction / reach : vec2(0, 1);
  vec2 across = vec2(-along.y, along.x);
  float width = u_viewport.z;
  float stretch = max(0.0, width * 2.0 - reach) * 0.5;
  bool front = gl_VertexID >= 2;
  float side = (gl_VertexID & 1) == 1 ? 1.0 : -1.0;
  vec4 position = front ? head : tail;
  position.xy += (across * side * width * 0.5 + along * (front ? stretch : -stretch)) / halfViewport * position.w;
  gl_Position = position;
  v_local = vec2(side, front ? 1.0 : 0.0);
  v_alpha = smoothstep(0.0, 0.12, fall) * (1.0 - smoothstep(0.92, 1.0, fall));
}`;

const SPLASH_VERTEX = WEATHER_VERTEX + `
void main() {
  float n = float(gl_InstanceID) + 7919.0;
  float t = u_options.x / (u_options.y * 0.6) + weatherHash(n * 1.91);
  float cycle = floor(t);
  float age = fract(t);
  float size = u_volume.z;
  vec2 seed = vec2(weatherHash(n * 0.73 + cycle * 17.13), weatherHash(n * 1.29 + cycle * 31.7));
  vec2 ground = weatherWrap(seed * size, u_volume.xy, size);
  float largest = mix(0.35, 0.7, weatherHash(n * 2.3));
  float radius = largest * (0.2 + 0.8 * sqrt(age));
  vec2 corner = corners[gl_VertexID];
  gl_Position = project(ground + corner * radius, 0.05);
  v_local = corner;
  v_seed = 0.0;
  v_alpha = (1.0 - age) * (1.0 - age) * smoothstep(1.5, 4.0, largest * u_options.z);
}`;

const CLOUD_VERTEX = WEATHER_VERTEX + `
void main() {
  vec2 center;
  float altitude, radius;
  cloud(center, altitude, radius);
  vec2 corner = corners[gl_VertexID];
  gl_Position = project(center + corner * radius, altitude);
  v_local = corner;
  v_alpha = u_cloud.x * smoothstep(1.3, 2.4, u_cloud.z / altitude);
}`;

const CLOUD_SHADOW_VERTEX = WEATHER_VERTEX + `
void main() {
  vec2 center;
  float altitude, radius;
  cloud(center, altitude, radius);
  vec2 corner = corners[gl_VertexID];
  gl_Position = project(center + u_shadow.xy * altitude + corner * radius, 0.1);
  v_local = corner;
  v_alpha = u_shadow.z;
}`;

const WEATHER_FRAGMENT = `#version 300 es
precision highp float;
uniform vec4 u_color, u_cloud;
uniform sampler2D u_noise;
in vec2 v_local;
in float v_alpha, v_seed;
out vec4 fragColor;
vec4 weatherColor(vec3 c, float alpha) {
  c = clamp(c, 0.0, 1.0);
  vec3 encoded = mix(1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, c * 12.92, vec3(lessThanEqual(c, vec3(0.0031308))));
  float a = clamp(alpha, 0.0, 1.0);
  return vec4(encoded * a, a);
}
float cloudShape() {
  vec2 uv = v_local * 0.22 + v_seed * 7.0;
  float detail = texture(u_noise, uv).r * 0.7 + texture(u_noise, uv * 2.3 + 0.37).r * 0.3;
  float body = 1.0 - smoothstep(0.2, 1.0, length(v_local * vec2(1.0, 1.2)));
  return smoothstep(0.0, 1.0, clamp((body * 1.25 + detail * 0.7 - 0.75) * 1.5, 0.0, 1.0)) * body;
}
`;

const DROP_FRAGMENT = WEATHER_FRAGMENT + `
void main() {
  float alpha = v_alpha * v_local.y * v_local.y * (1.0 - abs(v_local.x));
  fragColor = weatherColor(u_color.rgb, alpha * u_color.a);
}`;

const SPLASH_FRAGMENT = WEATHER_FRAGMENT + `
void main() {
  float d = length(v_local);
  float ring = smoothstep(0.5, 0.8, d) * (1.0 - smoothstep(0.84, 1.0, d));
  fragColor = weatherColor(u_color.rgb, v_alpha * ring * u_color.a);
}`;

const CLOUD_FRAGMENT = WEATHER_FRAGMENT + `
void main() {
  float shape = cloudShape();
  vec3 lit = u_cloud.w > 0.5 ? vec3(0.16, 0.17, 0.2) : vec3(0.97, 0.98, 1.0);
  float underside = smoothstep(-0.9, 0.6, v_local.y);
  fragColor = weatherColor(lit * mix(1.0, 0.82, underside * (1.0 - shape * 0.5)), shape * v_alpha);
}`;

const CLOUD_SHADOW_FRAGMENT = WEATHER_FRAGMENT + `
void main() { fragColor = vec4(0.0, 0.0, 0.0, clamp(cloudShape() * v_alpha, 0.0, 1.0)); }`;

class WeatherLayer {
  constructor() {
    this.id = "weather";
    this.type = "custom";
    this.renderingMode = "3d";
    this.sky = SKIES.clear;
    this.dark = false;
    this.rain = 0;
    this.cloud = 0;
    this.drift = [0, 0];
    this.anchor = null;
    this.epoch = performance.now();
    this.last = null;
  }

  onAdd(map, gl) {
    this.map = map;
    this.drop = glProgram(gl, DROP_VERTEX, DROP_FRAGMENT);
    this.splash = glProgram(gl, SPLASH_VERTEX, SPLASH_FRAGMENT);
    this.cloudProgram = glProgram(gl, CLOUD_VERTEX, CLOUD_FRAGMENT);
    this.shadow = glProgram(gl, CLOUD_SHADOW_VERTEX, CLOUD_SHADOW_FRAGMENT);
    this.empty = gl.createVertexArray();
    this.noise = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.noise);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 128, 128, 0, gl.RED, gl.UNSIGNED_BYTE, noiseBytes(128));
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    for (const [key, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.REPEAT], [gl.TEXTURE_WRAP_T, gl.REPEAT]]) gl.texParameteri(gl.TEXTURE_2D, key, value);
  }

  render(gl, options) {
    const map = this.map;
    const now = performance.now();
    const dt = this.last === null ? 0 : Math.min((now - this.last) / 1000, 0.1);
    this.last = now;
    const ease = Math.min(1, dt / 1.2);
    this.rain += ((reduceMotion ? 0 : this.sky.rain) - this.rain) * ease;
    this.cloud += (this.sky.cloud - this.cloud) * ease;
    if (this.rain < 0.01 && this.cloud < 0.01) return;

    const [windX, windY] = this.sky.wind;
    const speed = Math.hypot(windX, windY);
    const toward = speed > 0.01 ? [windX / speed, windY / speed] : [0.8, 0.6];
    const lean = clamp(speed / 8, 0.12, 1.2);
    const driftSpeed = Math.max(speed, 1) * 6;
    if (!reduceMotion) this.drift = this.drift.map((value, axis) => (value + toward[axis] * driftSpeed * dt) % CLOUD_SPAN);

    const centre = maplibregl.MercatorCoordinate.fromLngLat(map.getCenter());
    if (!this.anchor || Math.hypot(centre.x - this.anchor.x, centre.y - this.anchor.y) / this.anchor.meterInMercatorCoordinateUnits() > REANCHOR_METERS) this.anchor = centre;
    const anchor = this.anchor;
    const scale = anchor.meterInMercatorCoordinateUnits();
    const matrix = multiply(options.defaultProjectionData.mainMatrix, [scale, 0, 0, 0, 0, scale, 0, 0, 0, 0, scale, 0, anchor.x, anchor.y, 0, 1]);
    const local = [(centre.x - anchor.x) / scale, (centre.y - anchor.y) / scale];
    const wrap = (value) => ((value % CLOUD_SPAN) + CLOUD_SPAN) % CLOUD_SPAN;
    const origin = [wrap(anchor.x / scale - this.drift[0]), wrap(anchor.y / scale - this.drift[1])];
    const metersPerPoint = 1 / pixelsPerMeter(map.getZoom());
    const pixelRatio = gl.drawingBufferWidth / Math.max(map.getCanvas().clientWidth, 1);
    const altitude = map.transform.getCameraAltitude();
    const time = reduceMotion ? 0 : ((now - this.epoch) / 1000) % 3600;
    const dark = this.dark;
    const rainColor = dark ? [0.75, 0.8, 0.88] : [0.16, 0.22, 0.3];
    const shadowAlpha = dark ? 0 : this.cloud * 0.28;

    const use = ({ program, uniforms }) => {
      gl.useProgram(program);
      gl.uniformMatrix4fv(uniforms.u_matrix, false, matrix);
      gl.uniform4f(uniforms.u_volume, local[0], local[1], 1100 * metersPerPoint, 340 * metersPerPoint);
      gl.uniform4f(uniforms.u_options, time, 0.75, pixelRatio / metersPerPoint, 0);
      gl.uniform4f(uniforms.u_viewport, gl.drawingBufferWidth, gl.drawingBufferHeight, 1.4 * pixelRatio, 30 * metersPerPoint);
      gl.uniform4f(uniforms.u_color, ...rainColor, (dark ? 0.5 : 0.42) * (0.6 + 0.4 * this.rain));
      gl.uniform4f(uniforms.u_wind, -toward[0] * lean, -toward[1] * lean, 0, 0);
      gl.uniform4f(uniforms.u_cloud, this.cloud * (dark ? 0.55 : 0.8), 0, altitude, dark ? 1 : 0);
      gl.uniform4f(uniforms.u_shadow, -DAY_SUN[0] / DAY_SUN[1], -DAY_SUN[2] / DAY_SUN[1], shadowAlpha, 0);
      gl.uniform4f(uniforms.u_origin, origin[0], origin[1], 0, 0);
      gl.uniform1i(uniforms.u_noise, 0);
    };
    const draw = (count) => { if (count > 0) gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count); };

    gl.bindVertexArray(this.empty);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.noise);
    gl.disable(gl.CULL_FACE);
    gl.disable(gl.STENCIL_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    const clouds = Math.round(MAXIMUM_CLOUDS * Math.min(this.cloud, 1));
    if (shadowAlpha > 0.01) {
      gl.disable(gl.DEPTH_TEST);
      use(this.shadow);
      draw(clouds);
    }
    if (this.rain > 0.01) {
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      use(this.splash);
      draw(Math.round(MAXIMUM_SPLASHES * this.rain));
      use(this.drop);
      draw(Math.round(MAXIMUM_DROPS * this.rain));
    }
    if (altitude > LOWEST_CLOUD * 1.3) {
      gl.disable(gl.DEPTH_TEST);
      use(this.cloudProgram);
      draw(clouds);
    }
    gl.bindVertexArray(null);
    gl.enable(gl.DEPTH_TEST);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
}

function addWeather() {
  state.weatherLayer = new WeatherLayer();
  state.weatherLayer.dark = state.dark;
  if (state.sky) state.weatherLayer.sky = state.sky;
  state.map.addLayer(state.weatherLayer);
}

// The scene: one random stop in one area, its buses and its arrivals panel, plus the weather.

const MAX_BUSES = 7;
const state = { map: null, weather: null, style: null, areas: [], area: null, stop: null, buses: [], rows: [], pins: [], youMarker: null, here: null, dark: false, sky: null, crowns: null, scenery: null, weatherLayer: null, sceneryKey: null, sceneryDirty: true, births: new Map() };

function chooseArea(except) {
  const requested = state.areas.find((area) => area.key === params.get("area") || area.stops.some((stop) => stop.code === params.get("stop")));
  if (requested && !except) return requested;
  return pick(state.areas.filter((area) => area !== except));
}

function chooseStop(area, initial) {
  const requested = area.stops.find((stop) => stop.code === params.get("stop"));
  return requested && initial ? requested : pick(area.stops);
}

// Live weather from data.gov.sg, read the same way as the app: the nearest two-hour forecast area,
// rain gauges within 5 km and the nearest wind station.

const WEATHER_API = "https://api-open.data.gov.sg/v2/real-time/api/";
const GAUGE_REACH = 5000;
const FEED_TTL = 5 * 60_000;
const WEATHER_FEEDS = ["two-hr-forecast", "rainfall", "wind-direction", "wind-speed"];
const feeds = new Map();

const distance = (a, b) => {
  const [ax, ay] = toLocal(a);
  const [bx, by] = toLocal(b);
  return Math.hypot(ax - bx, ay - by);
};
const lngLatOf = (location) => [location.longitude, location.latitude];

function feed(path) {
  const cached = feeds.get(path);
  if (cached && Date.now() - cached.at < FEED_TTL) return cached.data;
  const data = fetch(WEATHER_API + path)
    .then((response) => (response.ok ? response.json() : Promise.reject(response.status)))
    .then((body) => body.data)
    .catch(() => {
      feeds.delete(path);
      return null;
    });
  feeds.set(path, { at: Date.now(), data });
  return data;
}

function nearestReading(readings, lngLat) {
  const values = new Map((readings?.readings?.[0]?.data ?? []).map((value) => [value.stationId, value.value]));
  const stations = (readings?.stations ?? []).filter((station) => values.has(station.id));
  if (!stations.length) return null;
  const station = stations.reduce((best, next) => (distance(lngLat, lngLatOf(next.location)) < distance(lngLat, lngLatOf(best.location)) ? next : best));
  return values.get(station.id);
}

function skyFromForecast(forecast, rainfall) {
  const text = forecast.toLowerCase();
  const wet = ["rain", "shower", "drizzle", "thunder"].some((word) => text.includes(word));
  const sky = { title: forecast || "Fair", cloud: 0, rain: 0, haze: 0, wind: [0, 0] };
  if (text.includes("partly cloudy")) sky.cloud = 0.4;
  else if (text.includes("cloudy") || text.includes("overcast")) sky.cloud = 0.75;
  if (text.includes("haz")) sky.haze = 0.7;
  else if (text.includes("mist") || text.includes("fog")) sky.haze = 0.5;

  let rain = 0;
  if (rainfall != null) rain = rainfall > 0 ? Math.min(1, 0.3 + rainfall * 0.6) : 0;
  else if (wet) rain = text.includes("light") ? 0.35 : text.includes("heavy") ? 1 : 0.65;

  if (wet) sky.cloud = Math.max(sky.cloud, 0.85);
  if (rain > 0) {
    sky.cloud = 1;
    sky.rain = rain;
  }
  return sky;
}

async function liveSky(lngLat) {
  const [forecast, rainfall, direction, speed] = await Promise.all(WEATHER_FEEDS.map(feed));
  if (!forecast?.area_metadata?.length) return null;
  const area = forecast.area_metadata.reduce((best, next) => (distance(lngLat, lngLatOf(next.label_location)) < distance(lngLat, lngLatOf(best.label_location)) ? next : best));
  const text = forecast.items?.[0]?.forecasts?.find((entry) => entry.area === area.name)?.forecast ?? "";

  let gauge = null;
  const reading = rainfall?.readings?.[0];
  if (reading) {
    const nearby = new Set(rainfall.stations.filter((station) => distance(lngLat, lngLatOf(station.location)) < GAUGE_REACH).map((station) => station.id));
    if (nearby.size) gauge = Math.max(0, ...reading.data.filter((value) => nearby.has(value.stationId)).map((value) => value.value));
  }

  const sky = skyFromForecast(text, gauge);
  const from = nearestReading(direction, lngLat);
  const knots = nearestReading(speed, lngLat);
  if (from != null && knots != null) {
    const toward = ((from + 180) * Math.PI) / 180;
    const metersPerSecond = knots * 0.514;
    sky.wind = [Math.sin(toward) * metersPerSecond, -Math.cos(toward) * metersPerSecond];
  }
  return sky;
}

async function updateSky(stop) {
  const requested = SKIES[params.get("weather")];
  if (requested) return setSky(requested);
  const sky = await liveSky(stop.lngLat);
  if (sky && state.stop === stop && state.weather.ready) setSky(sky);
}

// The visitor's location: the locate button opens the nearest stop when they are in Singapore,
// and a visit that already has permission opens there straight away.

const HERE_REACH = 1200;

function locate(button) {
  if (!navigator.geolocation) return;
  const initial = state.stop;
  button?.classList.add("busy");
  navigator.geolocation.getCurrentPosition(({ coords }) => {
    button?.classList.remove("busy");
    const here = [coords.longitude, coords.latitude];
    const inside = here[0] >= SINGAPORE[0][0] && here[0] <= SINGAPORE[1][0] && here[1] >= SINGAPORE[0][1] && here[1] <= SINGAPORE[1][1];
    if (!inside) return;
    state.here = here;
    if (!button && state.stop !== initial) return;
    const [area, stop] = state.areas
      .flatMap((area) => area.stops.map((stop) => [area, stop]))
      .reduce((best, next) => (distance(here, next[1].lngLat) < distance(here, best[1].lngLat) ? next : best));
    showStop(area, stop, true);
  }, () => button?.classList.remove("busy"), { timeout: 15_000, maximumAge: 10 * 60_000 });
}

function locateIfAllowed() {
  if (params.has("area") || params.has("stop") || !navigator.permissions) return;
  navigator.permissions.query({ name: "geolocation" }).then((status) => {
    if (status.state === "granted") locate();
  }, () => {});
}


// Search: every bus stop in Singapore, loaded on first use. Picking one loads the stops and route lines
// of its 2 km tile (data/stops/<tile>.json, from tools/export_stops.py) and shows it like any other stop.

const NEARBY_PINS = 400;
const MAX_RESULTS = 8;
const WORDS = { station: "stn", block: "blk", opposite: "opp", after: "aft", before: "bef", interchange: "int", road: "rd", avenue: "ave", street: "st", terminal: "ter", primary: "pr", secondary: "sec", school: "sch", community: "c", centre: "ctr", center: "ctr" };
const search = { index: null, loading: null, cell: 0.02, tiles: new Map() };
const normalise = (text) => text.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, " ").trim();

function stopIndex() {
  search.loading ??= fetch("data/stops.json")
    .then((response) => {
      if (!response.ok) throw new Error(`stops ${response.status}`);
      return response.json();
    })
    .then((data) => {
      search.cell = data.cell;
      search.index = data.stops.map(([code, name, road, lng, lat]) => ({ code, name, road, lngLat: [lng, lat], name_: normalise(name), words: normalise(`${name} ${road}`).split(" ") }));
      return search.index;
    })
    .catch((error) => {
      search.loading = null;
      throw error;
    });
  return search.loading;
}

function matchStops(query) {
  const text = normalise(query);
  if (!text) return [];
  const tokens = text.split(" ").map((token) => WORDS[token] ?? token);
  const scored = [];
  for (const stop of search.index) {
    let score;
    if (stop.code === text) score = 0;
    else if (/^\d+$/.test(text) && stop.code.startsWith(text)) score = 1;
    else if (tokens.every((token) => stop.words.some((word) => word.startsWith(token)))) score = stop.name_.startsWith(tokens[0]) ? 2 : 3;
    else continue;
    scored.push([score, stop]);
  }
  scored.sort((a, b) => a[0] - b[0] || a[1].name.length - b[1].name.length || a[1].code.localeCompare(b[1].code));
  return scored.slice(0, MAX_RESULTS).map(([, stop]) => stop);
}

async function loadStop(code) {
  const curated = state.areas.find((area) => area.stops.some((stop) => stop.code === code));
  if (curated) return [curated, curated.stops.find((stop) => stop.code === code)];
  const entry = (await stopIndex()).find((stop) => stop.code === code);
  if (!entry) return null;
  const [lng, lat] = entry.lngLat;
  const tile = `${Math.floor(lat / search.cell)}_${Math.floor(lng / search.cell)}`;
  if (!search.tiles.has(tile)) {
    search.tiles.set(tile, fetch(`data/stops/${tile}.json`).then((response) => {
      if (!response.ok) throw new Error(`tile ${response.status}`);
      return response.json();
    }).then((data) => data.stops));
  }
  let stops;
  try {
    stops = await search.tiles.get(tile);
  } catch (error) {
    search.tiles.delete(tile);
    throw error;
  }
  const stop = stops.find((other) => other.code === code);
  if (!stop) return null;
  const nearby = stops
    .filter((other) => distance(other.lngLat, stop.lngLat) < NEARBY_PINS)
    .sort((a, b) => distance(a.lngLat, stop.lngLat) - distance(b.lngLat, stop.lngLat))
    .slice(0, 8);
  return [{ key: `stop-${code}`, name: stop.name, stops: nearby }, stop];
}

function setupSearch() {
  const tray = document.querySelector(".tray");
  const button = document.getElementById("find");
  const panel = document.getElementById("search");
  const input = document.getElementById("search-input");
  const list = document.getElementById("search-results");
  let results = [], active = -1, query = 0;

  const note = (text) => {
    const item = document.createElement("li");
    item.className = "empty";
    item.textContent = text;
    list.replaceChildren(item);
  };
  const highlight = (index) => {
    active = index;
    [...list.querySelectorAll("button")].forEach((item, i) => item.classList.toggle("active", i === active));
    list.querySelectorAll("button")[active]?.scrollIntoView({ block: "nearest" });
  };
  const render = (found) => {
    results = found;
    active = -1;
    if (!found.length) return normalise(input.value) ? note("No bus stops match") : list.replaceChildren();
    list.replaceChildren(...found.map((stop) => {
      const item = document.createElement("li");
      const choice = document.createElement("button");
      choice.type = "button";
      const name = document.createElement("b");
      name.textContent = stop.name;
      const detail = document.createElement("span");
      const code = document.createElement("code");
      code.textContent = stop.code;
      detail.append(code, ` · ${stop.road}`);
      choice.append(name, detail);
      choice.addEventListener("click", () => choose(stop));
      item.append(choice);
      return item;
    }));
  };
  const open = (opened) => {
    panel.hidden = !opened;
    tray.classList.toggle("searching", opened);
    button.setAttribute("aria-expanded", String(opened));
    if (!opened) return;
    input.value = "";
    render([]);
    input.focus();
    stopIndex().catch(() => {});
  };
  async function choose(stop) {
    if (!stop) return;
    try {
      const found = await loadStop(stop.code);
      if (!found) return note("That stop has no buses to show");
      open(false);
      showStop(found[0], found[1], true);
    } catch {
      note("Couldn't load that stop. Try again.");
    }
  }

  button.addEventListener("click", () => open(panel.hidden));
  input.addEventListener("input", async () => {
    const mine = ++query;
    if (!normalise(input.value)) return render([]);
    try {
      await stopIndex();
    } catch {
      return note("Couldn't load bus stops. Try again.");
    }
    if (mine === query) render(matchStops(input.value));
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      open(false);
      button.focus();
    } else if (event.key === "ArrowDown" && results.length) {
      event.preventDefault();
      highlight((active + 1) % results.length);
    } else if (event.key === "ArrowUp" && results.length) {
      event.preventDefault();
      highlight((active - 1 + results.length) % results.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(results[Math.max(active, 0)]);
    }
  });
}


function pinElement(stop) {
  const element = document.createElement("button");
  element.type = "button";
  element.className = "pin";
  element.setAttribute("aria-label", stop.name);
  element.innerHTML = `<img class="square" src="images/stop-compact.png" alt="" width="37" height="37"><span class="label"><span class="dot"></span><span class="name"></span></span>`;
  element.querySelector(".name").textContent = stop.name;
  element.addEventListener("click", () => {
    if (stop !== state.stop) showStop(state.area, stop, true);
  });
  return element;
}

function youElement() {
  const element = document.createElement("div");
  element.className = "you";
  element.innerHTML = `<span class="hint">You're here</span><span class="dot"></span>`;
  return element;
}

function trayInsets() {
  const tray = document.querySelector(".tray").getBoundingClientRect();
  return innerWidth >= 768
    ? { top: 60, bottom: 60, left: tray.right + 20, right: 60 }
    : { top: 70, bottom: innerHeight - tray.top + 30, left: 30, right: 30 };
}

function showStop(area, stop, fly) {
  const sameArea = state.area === area;
  state.area = area;
  state.stop = stop;
  for (const bus of state.buses) bus.remove();

  const approaching = stop.services.filter((entry) => entry.line);
  const simulated = approaching.length > MAX_BUSES ? [...approaching].sort(() => Math.random() - 0.5).slice(0, MAX_BUSES) : approaching;
  const corridors = new Map();
  state.buses = simulated.map((entry, index) => {
    const route = new Route(entry);
    const key = route.at(route.stopAt).map((v) => Math.round(v / 30)).join();
    const lane = corridors.get(key) ?? 0;
    corridors.set(key, lane + 1);
    return new Bus(state.map, route, lane % 3, (index + 0.2 + Math.random() * 0.6) / simulated.length);
  });
  if (ride) {
    const wanted = params.get("service");
    const hero = state.buses.find((bus) => bus.route.service === wanted) ?? [...state.buses].sort((a, b) => (b.stopPoint - b.entry) - (a.stopPoint - a.entry))[0];
    if (hero) {
      hero.hero = true;
      hero.lane = 0;
      hero.kind = "double";
      rideState.bus = hero;
      hero.distance = rideDistance(rideState.target);
      hero.bubbleVisible = true;
      hero.crowded = false;
      hero.applyBubbleOpacity();
      rideState.bearing = hero.route.heading(hero.distance);
    }
  }
  state.buses.forEach((bus) => bus.add());
  syncScenery();
  buildPanel(stop);

  state.sceneryDirty = true;
  if (!sameArea || !state.pins.length) {
    state.pins.forEach((pin) => pin.marker.remove());
    state.pins = area.stops.map((other) => {
      const marker = new maplibregl.Marker({ element: pinElement(other), anchor: "center" }).setLngLat(other.lngLat).addTo(state.map);
      return { stop: other, marker };
    });
  }
  const near = state.here && distance(state.here, stop.lngLat) < HERE_REACH;
  if (!sameArea || !state.youMarker || near) {
    state.youMarker?.remove();
    const [sx, sy] = toLocal(stop.lngLat);
    state.youMarker = new maplibregl.Marker({ element: youElement(), anchor: "bottom", offset: [0, 11] }).setLngLat(near ? state.here : toLngLat([sx - 95, sy + 45])).addTo(state.map);
  }
  for (const pin of state.pins) pin.marker.getElement().classList.toggle("selected", pin.stop === stop);

  const camera = {
    center: stop.lngLat,
    zoom: mini ? +(params.get("zoom") ?? 16.9) : innerWidth < 768 ? 17.5 : 18,
    pitch: innerWidth < 768 ? 50 : 55,
    bearing: params.has("bearing") ? +params.get("bearing") : sameArea ? state.map.getBearing() : Math.round(Math.random() * 40 - 20),
    padding: trayInsets(),
  };
  if (state.weather.ready && !sameArea) updateSky(stop);
  if (fly && !reduceMotion) state.map.flyTo({ ...camera, duration: sameArea ? 1200 : 2600, essential: false });
  else state.map.jumpTo(camera);
  updateBusSize();
}

// The tray: the app's sheet at its smallest size, the stop and a timeline of the next buses.

const TIMELINE_MINUTES = 20;
const LANE_GAP = 6;
const MAX_LANES = 2;

const timelineX = (minutes) => Math.sqrt(clamp(minutes, 0, TIMELINE_MINUTES) / TIMELINE_MINUTES);

function buildPanel(stop) {
  const card = document.getElementById("stop");
  card.querySelector("b").textContent = stop.name;
  card.querySelector("code").textContent = stop.code;
  card.querySelector("i").textContent = stop.road;

  const plates = document.getElementById("plates");
  plates.replaceChildren();
  const now = performance.now() / 1000;
  state.rows = stop.services.map((entry) => {
    return {
      entry,
      plate: timelinePlate(entry),
      bus: state.buses.find((bus) => bus.route.service === entry.service),
      headway: 420 + Math.random() * 480,
      offset: now + Math.random() * 1100,
      lane: -1,
    };
  });
  updatePanel();
}

function timelinePlate(entry) {
  const plate = document.createElement("b");
  plate.className = "plate-time";
  plate.textContent = entry.service;
  plate.style.background = OPERATORS[entry.operator] ?? OPERATORS.GAS;
  document.getElementById("plates").append(plate);
  return plate;
}

// A bus that has arrived leaves the timeline at Now, and the service's next bus joins as a new plate.
function retirePlate(row) {
  const leaving = row.plate;
  leaving.classList.remove("shown");
  setTimeout(() => leaving.remove(), 500);
  row.plate = timelinePlate(row.entry);
  row.width = 0;
  row.lane = -1;
}

function firstArrival(row, now) {
  const bus = row.bus;
  if (bus) {
    if (bus.state === "dwelling") return 0;
    if (bus.state !== "gone" && !bus.served) {
      const remaining = bus.stopPoint - bus.distance;
      return remaining < 140 ? 0 : Math.max(60, remaining / AVERAGE_SPEED);
    }
    const wait = bus.state === "gone" ? Math.max(0, bus.wait) : (bus.route.length - bus.distance) / Math.max(bus.cruise, 1) + 5;
    return wait + (bus.stopPoint - bus.entry) / AVERAGE_SPEED;
  }
  return ((((row.offset - now) % row.headway) + row.headway) % row.headway) + 180;
}

function updatePanel() {
  const now = performance.now() / 1000;
  const track = document.getElementById("plates").clientWidth;
  const lanes = [];
  const placed = state.rows
    .map((row) => {
      const minutes = firstArrival(row, now) / 60;
      if (row.minutes !== undefined && minutes > row.minutes + 1 && row.lane !== -1) retirePlate(row);
      row.minutes = minutes;
      return { row, minutes };
    })
    .filter((item) => item.minutes <= TIMELINE_MINUTES)
    .sort((a, b) => a.minutes - b.minutes);
  const shown = new Set();
  for (const { row, minutes } of placed) {
    row.width ||= row.plate.offsetWidth || 44;
    const half = row.width / 2;
    const centre = clamp(timelineX(minutes) * track, half + 16, track - half);
    const lane = lanes.findIndex((right) => right + LANE_GAP <= centre - half);
    const index = lane === -1 ? lanes.length : lane;
    if (index >= MAX_LANES) continue;
    lanes[index] = centre + half;
    shown.add(row);
    row.plate.style.transform = `translate(${(centre - half).toFixed(1)}px, ${index * 100}%) translateY(${index * 4}px)`;
    if (row.lane === -1) row.plate.getBoundingClientRect();
    row.lane = index;
  }
  for (const row of state.rows) {
    row.plate.classList.toggle("shown", shown.has(row));
    if (!shown.has(row)) row.lane = -1;
  }
}

function setSky(sky) {
  state.sky = sky;
  state.weather.set(sky, state.dark);
  applySkyToScenery();
}

const muffinStyle = () => document.documentElement.dataset.mapStyle === "muffin";

function updateBusSize() {
  const zoom = state.map.getZoom();
  document.documentElement.classList.toggle("far", zoom < 14.5);
  const pixels = pixelsPerMeter(zoom) * busScale(zoom);
  const rise = (muffinStyle() ? 6.2 : 4) * pixels * Math.sin((state.map.getPitch() * Math.PI) / 180);
  for (const bus of state.buses) bus.bubbleMarker.setOffset([4, -rise - 8]);
}

function updateCrowding() {
  const rects = [];
  const ordered = [...state.buses].filter((bus) => bus.state !== "gone" && bus.bubbleVisible)
    .sort((a, b) => (a.stopPoint - a.distance) - (b.stopPoint - b.distance));
  for (const bus of ordered) {
    const rect = bus.bubble.getBoundingClientRect();
    const crowded = rects.some((other) => rect.left < other.right + 2 && rect.right > other.left - 2 && rect.top < other.bottom + 2 && rect.bottom > other.top - 2);
    if (!crowded) rects.push(rect);
    if (crowded !== bus.crowded) {
      bus.crowded = crowded;
      bus.applyBubbleOpacity();
    }
  }
  for (const bus of state.buses) {
    if (!ordered.includes(bus) && bus.crowded) {
      bus.crowded = false;
      bus.applyBubbleOpacity();
    }
  }
}

function applyTheme(dark) {
  state.dark = dark;
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  state.weather.ready = false;
  state.map.setStyle(themedStyle(state.style, dark), { diff: false });
  state.map.once("style.load", () => {
    addRideLine();
    addScenery();
    addWeather();
    state.weather.ready = true;
    state.weather.set(state.sky, dark);
  });
}

// ?ride: the landing page's background. The page's scroll position drives one bus along its route
// to the stop, the camera follows it, and the page's sections are marked along the route.

const RIDE_METERS = +(params.get("span") ?? 1100);

function rideDistance(fraction) {
  const bus = rideState.bus;
  const from = Math.max(bus.entry, bus.stopPoint - RIDE_METERS);
  return from + clamp(fraction, 0, 1) * (bus.stopPoint - from);
}

function addRideLine() {
  const bus = rideState.bus;
  if (!ride || !bus) return;
  const points = [];
  for (let d = rideDistance(0) - 60; d < bus.route.length; d += 6) points.push(toLngLat(bus.route.at(d)));
  points.push(toLngLat(bus.route.at(bus.route.length)));
  state.map.addSource("ride", { type: "geojson", data: { type: "Feature", geometry: { type: "LineString", coordinates: points } } });
  const layers = state.map.getStyle().layers;
  const before = layers.find((layer) => layer.id === "building-3d" || layer.type === "fill-extrusion")?.id;
  state.map.addLayer({
    id: "ride",
    type: "line",
    source: "ride",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": bus.route.operator, "line-opacity": 0.85, "line-width": ["interpolate", ["exponential", 2], ["zoom"], 14, 3, 18, 12, 20, 40] },
  }, before);
}

function placeRideStops() {
  const bus = rideState.bus;
  rideState.markers.forEach((entry) => entry.marker.remove());
  rideState.markers = [];
  if (!bus) return;
  rideState.markers = rideState.stops.map((stop, index) => {
    const element = document.createElement("div");
    element.className = "ride-stop";
    const number = document.createElement("i");
    number.textContent = String(index + 1);
    const label = document.createElement("span");
    label.textContent = stop.label;
    element.append(number, label);
    const marker = new maplibregl.Marker({ element, anchor: "bottom" }).setLngLat(toLngLat(bus.route.at(rideDistance(stop.at)))).addTo(state.map);
    return { stop, element, marker };
  });
}

function followRide(dt) {
  const bus = rideState.bus;
  if (!bus) return;
  const heading = bus.route.heading(bus.distance);
  const turn = ((heading - rideState.bearing + 540) % 360) - 180;
  rideState.bearing += turn * (1 - Math.exp(-dt * 1.6));
  const narrow = innerWidth < 768;
  const wanted = rideState.padding ?? { top: 0, bottom: 0, left: 0, right: 0 };
  rideState.eased ??= { ...wanted };
  for (const side of ["top", "bottom", "left", "right"]) rideState.eased[side] += (wanted[side] - rideState.eased[side]) * (1 - Math.exp(-dt * 2.5));
  state.map.jumpTo({
    center: toLngLat(bus.position),
    bearing: rideState.bearing + (narrow ? 0 : -18),
    zoom: +(params.get("zoom") ?? (narrow ? 18 : 18.5)),
    pitch: narrow ? 52 : 58,
    padding: rideState.eased,
  });
  const fraction = (bus.distance - rideDistance(0)) / Math.max(1, bus.stopPoint - rideDistance(0));
  for (const entry of rideState.markers) entry.element.classList.toggle("passed", fraction > entry.stop.at + 0.01);
}

function setupRide() {
  addEventListener("message", (event) => {
    if (event.origin !== location.origin || event.data?.type !== "ride") return;
    const message = event.data;
    if (typeof message.progress === "number") rideState.target = message.progress;
    if (message.padding) rideState.padding = message.padding;
    if (typeof message.paused === "boolean") rideState.paused = message.paused;
    if (Array.isArray(message.stops)) {
      rideState.stops = message.stops;
      placeRideStops();
    }
    if (message.theme && (message.theme === "dark") !== state.dark) applyTheme(message.theme === "dark");
  });
  const ready = () => parent !== window && parent.postMessage({ type: "ride-ready" }, location.origin);
  if (state.map.loaded()) ready(); else state.map.once("load", ready);
}

async function start() {
  if (!params.has("weather")) WEATHER_FEEDS.forEach(feed);
  const [style, data] = await Promise.all([
    fetch(STYLE_URL).then((response) => response.json()),
    fetch("data/areas.json").then((response) => response.json()),
  ]);
  state.style = style;
  state.areas = data.areas.filter((area) => area.stops.length);
  fetch("data/crowns.json").then((response) => response.json()).then((crowns) => {
    state.crowns = crowns;
    state.sceneryDirty = true;
    state.map?.triggerRepaint();
  });
  const theme = params.get("theme");
  state.dark = theme ? theme === "dark" : darkQuery.matches;
  document.documentElement.dataset.theme = state.dark ? "dark" : "light";

  let area, stop;
  const wanted = params.get("stop");
  if (wanted && !state.areas.some((candidate) => candidate.stops.some((other) => other.code === wanted))) {
    [area, stop] = (await loadStop(wanted).catch(() => null)) ?? [];
  }
  if (!area) {
    area = chooseArea();
    stop = chooseStop(area, true);
  }
  const map = new maplibregl.Map({
    container: "map",
    style: themedStyle(style, state.dark),
    center: stop.lngLat,
    zoom: 16,
    pitch: 55,
    maxBounds: [[SINGAPORE[0][0] - 0.1, SINGAPORE[0][1] - 0.1], [SINGAPORE[1][0] + 0.1, SINGAPORE[1][1] + 0.1]],
    maxZoom: 19.5,
    minZoom: 11,
    attributionControl: false,
    maplibreLogo: false,
    fadeDuration: 0,
  });
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: '<a href="https://registry.opendata.aws/dataforgood-fb-forests/">Canopy height © Meta &amp; WRI, CC BY 4.0</a>' }), "bottom-right");
  state.map = map;
  if (mini) map.once("load", () => document.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show"));
  state.weather = new Weather(map, document.getElementById("weather"));

  showStop(area, stop, false);
  map.on("zoom", updateBusSize);
  map.on("pitch", updateBusSize);
  map.on("sourcedata", (event) => {
    if (event.sourceId === "openmaptiles" && event.isSourceLoaded) state.sceneryDirty = true;
  });
  map.on("idle", () => {
    if (!state.sceneryDirty || !state.scenery) return;
    state.sceneryDirty = false;
    updateScenery();
  });
  map.once("style.load", () => {
    addRideLine();
    addScenery();
    addWeather();
    state.weather.ready = true;
    setSky(SKIES[params.get("weather")] ?? SKIES.clear);
    updateSky(state.stop);
  });

  const locateButton = document.getElementById("locate");
  locateButton.addEventListener("click", () => locate(locateButton));
  document.getElementById("shuffle").addEventListener("click", () => {
    const stops = state.areas.flatMap((area) => area.stops.map((stop) => [area, stop])).filter(([, stop]) => stop !== state.stop);
    const [next, stop] = pick(stops);
    showStop(next, stop, true);
  });
  setupSearch();
  document.addEventListener("mapstylechange", updateBusSize);
  if (!theme) darkQuery.addEventListener("change", (event) => applyTheme(event.matches));
  addEventListener("resize", () => {
    state.weather.resize();
    if (!ride) map.setPadding(trayInsets());
  });

  let last = performance.now(), frame = 0, running = true;
  const tick = (now) => {
    if (!running) return;
    requestAnimationFrame(tick);
    if (now - last < FRAME_MS - 2) return;
    const dt = Math.min((now - last) / 1000, 0.1) * PLAYBACK;
    last = now;
    if (mini) window.simTime = (window.simTime ?? 0) + dt;
    if (rideState.paused) return;
    for (const bus of state.buses) bus.step(dt, state.buses);
    if (ride) followRide(dt);
    state.map.triggerRepaint();
    if (++frame % 6 === 0) updateCrowding();
    if (frame % 30 === 0) updatePanel();
    state.weather.step(now, dt);
  };
  requestAnimationFrame(tick);
  if (ride) setupRide();
  if (!mini) locateIfAllowed();
  setInterval(() => updateSky(state.stop), FEED_TTL * 2);
  document.addEventListener("visibilitychange", () => {
    running = !document.hidden;
    if (running) {
      last = performance.now();
      requestAnimationFrame(tick);
    }
  });
}

start().catch((error) => console.error(error));
