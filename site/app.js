const $ = (id) => document.getElementById(id);
const node = (tag, text) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
};
const fmt = (n) =>
  n === null
    ? "Unavailable"
    : n === "masked"
      ? "Count withheld"
      : n.toLocaleString("en-CA");
const date = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Halifax",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  timeZoneName: "short",
});
const hour = 3600000;
let data,
  selected,
  request,
  last = 0,
  loading = false,
  home = "",
  zoom = 1;
try {
  home = localStorage.getItem("home");
} catch {}
let mode = "map";
const now = () => (data.demo_at ? Date.parse(data.demo_at) : Date.now());
const finite = (x) => x === null || Number.isFinite(x);
const count = (x) =>
  x === null || x === "masked" || (Number.isSafeInteger(x) && x >= 0);
const valid = (t) => typeof t === "string" && Number.isFinite(Date.parse(t));
function check(ok) {
  if (!ok) throw Error("Invalid data");
}
async function get(path, signal) {
  const response = await fetch("./data/v1/" + path + ".json", {
    cache: "no-cache",
    signal,
  });
  check(response.ok);
  const obj = await response.json();
  check(obj.v === 1);
  return obj;
}
function age(t, threshold) {
  if (!t) return "Unavailable";
  if (data.demo_at) return date.format(Date.parse(t)) + " · Simulated";
  const minutes = Math.floor((now() - Date.parse(t)) / 60000);
  return (
    date.format(Date.parse(t)) +
    " · " +
    (minutes < -5
      ? "Check clock"
      : (minutes > threshold ? "Stale · " : "") +
        Math.max(0, minutes) +
        " min ago")
  );
}
const colors = ["#188269", "#f47b36", "#cd4004", "#792207", "#726c82"];
function color(n) {
  return colors[
    typeof n !== "number" ? 4 : n >= 3000 ? 3 : n >= 1000 ? 2 : n ? 1 : 0
  ];
}
function showArea(a, view = "now") {
  const hash = "#" + a.id + "/" + view;
  if (location.hash === hash) route(true);
  else location.hash = hash;
}
function row(a, max) {
  const b = node("button");
  b.className = "row";
  b.append(node("span", a.label), node("span", fmt(a.customers)));
  const bar = node("i"),
    fill = node("b");
  fill.style.width = ((Number(a.customers) || 0) * 100) / max + "%";
  bar.append(fill);
  b.append(bar);
  b.onclick = () => showArea(a);
  return b;
}
function matches() {
  const q = $("search").value.trim().toLowerCase();
  return data.areas.filter((a) => a.label.toLowerCase().includes(q));
}
let expanded = false;
function browse() {
  const list = mode === "list";
  $("geo").hidden = $("legend").hidden = list;
  $("list").hidden = !list;
  for (const b of $("modes").children)
    b.setAttribute("aria-pressed", b.dataset.mode === mode);
  const areas = data.areas;
  $("list").replaceChildren(
    ...areas
      .slice(0, expanded ? areas.length : 5)
      .map((a) => row(a, Math.max(1, data.areas[0].customers || 0))),
  );
  if (areas.length > 5) {
    const b = node(
      "button",
      expanded ? "Show fewer areas" : "Show all " + areas.length + " areas",
    );
    b.className = "more";
    b.onclick = () => {
      expanded = !expanded;
      browse();
      $("list").querySelector("button").focus();
    };
    $("list").append(b);
  }
}
let place, renderedHour;
const zone = "America/Halifax";
const localDay = new Intl.DateTimeFormat("sv-SE", { timeZone: zone });
const dayLabel = new Intl.DateTimeFormat("en-CA", {
  weekday: "short",
  timeZone: zone,
});
const clockLabel = new Intl.DateTimeFormat("en-CA", {
  hour: "numeric",
  timeZone: zone,
});
const speed = (n) =>
  Number.isFinite(n) ? Math.round(n) + " km/h" : "Unavailable";
let risk;
function prediction(a) {
  const county = risk?.communities[a.id];
  const options = (risk?.windows || []).filter(
    (w) =>
      Date.parse(w.start) + 6 * hour > now() &&
      Number.isFinite(w.probabilities[county]),
  );
  const current =
    options.find((w) => Date.parse(w.start) >= now()) || options[0];
  function display(w) {
    const t = Date.parse(w?.start);
    const range = w
      ? dayLabel.format(t) +
        " " +
        localDay.format(t).slice(-2) +
        ", " +
        clockLabel.format(t) +
        " to " +
        clockLabel.format(t + 6 * hour)
      : "Awaiting GFS data";
    $("peak").textContent = w
      ? (100 * w.probabilities[county]).toFixed(1).replace(/\.0$/, "") + "%"
      : "—";
    $("when").textContent = range;
    $("definition").textContent = w
      ? "Chance of a new outage affecting 100+ customers in " +
        county +
        " County."
      : "No county estimate available.";
    $("model").textContent = w
      ? "Experimental · " +
        (w.received[county]
          ? "GFS captured " + date.format(Date.parse(w.received[county]))
          : "GFS study forecast · Dec 25, 2026")
      : "";
    const [gust, snow, captured] = w?.weather[a.id] || [];
    $("weatherTitle").textContent = "Weather near " + a.label;
    const left = node("div"),
      right = node("div");
    left.append(
      "Peak wind gust",
      node("strong", speed(gust)),
      node("p", range),
    );
    right.append(
      "Snowfall",
      node("strong", Number.isFinite(snow) ? fmt(snow) + " cm" : "Unavailable"),
      node(
        "p",
        captured
          ? "Forecast · " + age(captured, 480)
          : "No matching weather window",
      ),
    );
    if (!w) {
      left.replaceChildren(
        "Current gust",
        node("strong", speed(a.current?.gust_kmh)),
        timestamp("", a.current?.valid_at, 120),
      );
      right.replaceChildren(
        "Temperature",
        node(
          "strong",
          Number.isFinite(a.current?.temp_c)
            ? fmt(a.current.temp_c) + " °C"
            : "Unavailable",
        ),
        node("p", "See the hourly forecast for snow."),
      );
    }
    $("conditions").replaceChildren(left, right);
    for (const [i, b] of [...$("blocks").children].entries())
      b.setAttribute("aria-pressed", options[i] === w);
  }
  $("blocks").replaceChildren(
    ...options.map((w) => {
      const b = node("button", clockLabel.format(Date.parse(w.start)));
      b.onclick = () => display(w);
      return b;
    }),
  );
  $("blocks").hidden = options.length < 2;
  display(current);
}

function outlook() {
  renderedHour = Math.floor(now() / hour);
  const a = place;
  $("status").textContent =
    a.customers === 0
      ? "No customers affected"
      : a.customers === "masked"
        ? "Count withheld"
        : a.customers === null
          ? "Count unavailable"
          : fmt(a.customers) + " customers affected";
  $("status").style.setProperty("--dot", color(a.customers));
  prediction(a);
  $("place").textContent = (a.id === home ? "⌂ Home, " : "⌖ ") + a.label;
  $("saveHome").textContent = a.id === home ? "Remove home" : "Save home";
  const start = Math.floor(Date.parse(a.forecast_fetched_at) / hour) * hour;
  const days = new Map();
  // Use the beginning of each gust interval so midnight ends the previous day.
  for (let i = 0; i < 192; i++) {
    const t = start + i * hour;
    if (!Number.isFinite(t) || t + hour <= now()) continue;
    const key = localDay.format(t);
    if (!days.has(key) && days.size === 7) break;
    if (!days.has(key)) days.set(key, { t, gust: null, missing: false });
    const d = days.get(key),
      v = a.wind?.[i];
    if (!Number.isFinite(v)) d.missing = true;
    else if (d.gust === null || v > d.gust) {
      d.gust = v;
      d.t = t;
    }
  }
  const series = [...days.values()];
  const best = series
    .filter((d) => !d.missing)
    .sort((a, b) => b.gust - a.gust)[0];
  const label = (t) =>
    localDay.format(t) === localDay.format(now())
      ? "Today"
      : dayLabel.format(t);
  function show(d) {
    $("explain").textContent =
      d && !d.missing
        ? label(d.t) +
          "’s strongest gusts are forecast for " +
          clockLabel.format(d.t) +
          " to " +
          clockLabel.format(d.t + hour)
        : "Wind forecast unavailable.";
    for (const [i, b] of [...$("week").children].entries())
      b.setAttribute("aria-pressed", series[i] === d);
  }
  $("week").replaceChildren(
    ...series.map((d, i) => {
      const b = node("button"),
        bar = node("i");
      const shade = d.missing
        ? "#dedce6"
        : d.gust >= 80
          ? "#40297b"
          : d.gust >= 60
            ? "#7045dc"
            : d.gust >= 40
              ? "#af94fa"
              : "#e0d6fa";
      bar.style.setProperty("--shade", shade);
      if (i > 2) bar.className = "later";
      b.append(
        bar,
        node("span", label(d.t)),
        node("b", d.missing ? "—" : Math.round(d.gust)),
      );
      b.setAttribute(
        "aria-label",
        date.format(d.t) + ", " + (d.missing ? "Unavailable" : speed(d.gust)),
      );
      b.onclick = () => show(d);
      return b;
    }),
  );
  show(best);
  $("capture").textContent =
    "Striped days are less certain. Updated " + age(a.forecast_fetched_at, 480);
}
$("saveHome").onclick = () => {
  try {
    home = home === place.id ? "" : place.id;
    localStorage.setItem("home", home);
    outlook();
  } catch {
    $("notice").textContent = "Browser storage unavailable";
  }
};
$("hourly").onclick = () => showArea(place, "forecast");
$("history").onclick = () => showArea(place, "past");
const searchBox = document.querySelector(".search");
$("change").onclick = () => {
  searchBox.hidden = !searchBox.hidden;
  $("matches").hidden = searchBox.hidden;
  if (!searchBox.hidden) {
    $("search").value = "";
    suggest();
    $("search").focus();
  }
};
function suggest() {
  const areas = matches();
  $("matches").replaceChildren(
    ...areas.map((a) => {
      const b = node("button", a.label);
      b.onclick = () => showArea(a, "overview");
      return b;
    }),
  );
  if (!areas.length) $("matches").textContent = "No matching service area.";
}
$("search").oninput = suggest;
$("search").onkeydown = (e) => {
  if (e.key === "Enter") $("find").click();
};
$("find").onclick = () => {
  const a = matches()[0];
  if (a) showArea(a, "overview");
};
for (const b of $("modes").children)
  b.onclick = () => {
    mode = b.dataset.mode;
    $("search").value = "";
    browse();
  };
const anchors = {
  halifax: [32, 37],
  sydney: [-4, 38],
  amherst: [-22, -36],
  yarmouth: [18, 36],
  truro: [0, 36],
  stellarton: [-6, -36],
  antigonish: [12, -36],
  bridgewater: [27, 36],
  coldbrook: [-27, -36],
  cheticamp: [-44, -32],
};
// Reference labels use the same projection as the provincial boundary file.
const municipalities = [
  ["Argyle", 14.267, 81.994, false],
  ["Clare", 11.334, 74.632, false],
  ["Yarmouth", 10.335, 81.883, false],
  ["Barrington", 16.523, 87.15, false],
  ["Shelburne", 20.914, 82.725, false],
  ["Halifax", 48.595, 59.539, false],
  ["Lunenburg", 29.256, 69.549, false],
  ["Chester", 32.577, 63.567, false],
  ["Queens", 24.353, 75.228, false],
  ["Digby", 14.285, 69.635, false],
  ["Annapolis", 21.536, 63.432, false],
  ["Cumberland", 38.583, 40.467, false],
  ["Pictou", 58.685, 43.173, false],
  ["Colchester", 49.021, 46.539, false],
  ["East Hants", 42.174, 54.621, false],
  ["Kings", 28.737, 57.541, false],
  ["Guysborough", 68.322, 46.874, false],
  ["St. Mary's", 62.192, 51.944, false],
  ["Antigonish", 63.374, 40.894, false],
  ["Inverness", 77.152, 24.243, false],
  ["Richmond", 83.624, 39.748, false],
  ["West Hants", 34.622, 56.108, false],
  ["Victoria", 83.376, 19.988, false],
  ["Cape Breton", 84.255, 31.676, false],
  ["Clark's Harbour", 15.651, 93.105, true],
  ["Lockeport", 22.474, 86.972, true],
  ["Shelburne", 19.906, 85.4, true],
  ["Yarmouth", 9.315, 83.735, true],
  ["Mahone Bay", 32.42, 69.241, true],
  ["Bridgewater", 30.775, 70.799, true],
  ["Digby", 13.912, 64.951, true],
  ["Middleton", 23.169, 57.424, true],
  ["Annapolis Royal", 17.294, 62.178, true],
  ["Westville", 54.895, 42.882, true],
  ["Stellarton", 55.424, 42.675, true],
  ["Trenton", 55.975, 41.442, true],
  ["Oxford", 39.443, 38.468, true],
  ["Wolfville", 32.763, 53.913, true],
  ["Stewiacke", 46.201, 52.853, true],
  ["Antigonish", 64.505, 41.177, true],
  ["New Glasgow", 55.829, 42.073, true],
  ["Amherst", 34.832, 36.376, true],
  ["Berwick", 27.699, 54.916, true],
  ["Mulgrave", 72.331, 41.705, true],
  ["Port Hawkesbury", 73.032, 41.103, true],
  ["Lunenburg", 33.186, 70.931, true],
  ["Kentville", 30.614, 54.32, true],
  ["Pictou", 54.731, 39.869, true],
  ["Truro", 47.487, 47.756, true],
];
function map() {
  const labels = municipalities.map(([name, x, y, town]) => {
    const label = node("span", name);
    label.className = town ? "boundary town" : "boundary";
    label.setAttribute("aria-hidden", "true");
    label.style.left = x + "%";
    label.style.top = y + "%";
    return label;
  });

  const pins = data.areas.map((a) => {
    const b = node("button"),
      [x, y] = a.point;
    b.className = "pin";
    b.dataset.id = a.id;
    b.style.left = ((x + 66.8) * 110) / 8.2 + "%";
    b.style.top = ((47.35 - y) * 155) / 6.5 + "%";
    b.style.setProperty("--color", color(a.customers));
    b.setAttribute(
      "aria-label",
      a.label + ", customers affected: " + fmt(a.customers),
    );
    const label = node("span", a.label);
    label.append(node("b", fmt(a.customers)));
    const [dx, dy] = anchors[a.id] || [0, -34];
    label.style.transform = "translate(" + dx + "px," + dy + "px)";
    label.classList.toggle("minor", !anchors[a.id]);
    b.append(label);
    b.onclick = () => showArea(a, "overview");
    return b;
  });
  $("map").replaceChildren(...labels, ...pins);
  layoutLabels();
  highlight();
}
function highlight() {
  for (const p of surface.querySelectorAll(".pin"))
    p.classList.toggle("selected", p.dataset.id === selected?.id);
}
const viewport = $("viewport"),
  surface = $("map");
// Hide labels that collide with the service counts or another municipality.
function layoutLabels() {
  const occupied = [...surface.querySelectorAll(".pin,.pin span")]
    .map((el) => el.getBoundingClientRect())
    .filter((r) => r.width);
  for (const label of surface.querySelectorAll(".boundary")) {
    const r = label.getBoundingClientRect();
    if (!r.width) continue;
    const overlaps = occupied.some(
      (b) =>
        b.left < r.right + 3 &&
        b.right > r.left - 3 &&
        b.top < r.bottom + 3 &&
        b.bottom > r.top - 3,
    );
    label.style.visibility = overlaps ? "hidden" : "visible";
    if (!overlaps) occupied.push(r);
  }
}
new ResizeObserver(layoutLabels).observe(surface);
const pointers = new Map();
let dragged = false;
function scale(
  level,
  x = viewport.clientWidth / 2,
  y = viewport.clientHeight / 2,
) {
  const next = Math.min(24, Math.max(1, level));
  const ratio = next / zoom;
  const left = (viewport.scrollLeft + x) * ratio - x,
    top = (viewport.scrollTop + y) * ratio - y;
  zoom = next;
  surface.style.width = zoom * 100 + "%";
  viewport.scrollTo(left, top);
  surface.classList.toggle("expanded", zoom >= 2);
  surface.classList.toggle("detailed", surface.offsetWidth >= 2600);
  viewport.style.touchAction = zoom > 1 ? "none" : "pan-y";
}
for (const [i, b] of [...$("zoom").children].entries())
  b.onclick = () => scale(i === 2 ? 1 : zoom * (i ? 1 / 1.6 : 1.6));
viewport.onkeydown = (e) => {
  if (["+", "=", "-", "0"].includes(e.key)) {
    e.preventDefault();
    scale(e.key === "0" ? 1 : zoom * (e.key === "-" ? 1 / 1.6 : 1.6));
  }
};
viewport.addEventListener(
  "wheel",
  (e) => {
    if (!e.ctrlKey && zoom === 1 && e.deltaY > 0) return;
    e.preventDefault();
    const r = viewport.getBoundingClientRect();
    scale(
      zoom * Math.exp(-e.deltaY * (e.ctrlKey ? 0.012 : 0.002)),
      e.clientX - r.left,
      e.clientY - r.top,
    );
  },
  { passive: false },
);
viewport.onpointerdown = (e) => {
  if (!pointers.size) dragged = false;
  pointers.set(e.pointerId, e);
};
viewport.onpointermove = (e) => {
  const prev = pointers.get(e.pointerId);
  if (!prev) return;
  const dx = e.clientX - prev.clientX,
    dy = e.clientY - prev.clientY;
  if (!dragged && Math.hypot(dx, dy) < 4) return;
  dragged = true;
  viewport.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, e);
  if (pointers.size === 2) {
    const other = [...pointers.values()].find(
      (p) => p.pointerId !== e.pointerId,
    );
    const dist = (p) =>
      Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY);
    const r = viewport.getBoundingClientRect();
    scale(
      (zoom * dist(e)) / Math.max(1, dist(prev)),
      (e.clientX + other.clientX) / 2 - r.left,
      (e.clientY + other.clientY) / 2 - r.top,
    );
  } else viewport.scrollBy(-dx, -dy);
};
viewport.onpointerup = viewport.onpointercancel = (e) =>
  pointers.delete(e.pointerId);
viewport.addEventListener(
  "click",
  (e) => {
    if (dragged && e.detail) e.stopPropagation();
  },
  true,
);
[...$("legend").children].forEach((s, i) =>
  s.style.setProperty("--color", colors[i]),
);
function times() {
  $("fresh").textContent =
    (!data.demo_at &&
    data.generated_at &&
    Math.abs(now() - Date.parse(data.generated_at)) <= 30 * 60000
      ? "Live · "
      : "") +
    fmt(data.customers) +
    " customers · " +
    fmt(data.outages) +
    " outages · " +
    age(data.generated_at, 30);
  document
    .querySelectorAll("[data-time]")
    .forEach(
      (p) =>
        (p.textContent =
          p.dataset.prefix + age(p.dataset.time, +p.dataset.minutes)),
    );
}
function timestamp(prefix, t, minutes) {
  const p = node("p", prefix + age(t, minutes));
  if (t) Object.assign(p.dataset, { time: t, prefix, minutes });
  return p;
}
function table(headers, rows) {
  const wrap = node("div"),
    el = node("table"),
    tr = node("tr");
  wrap.className = "scroll";
  wrap.tabIndex = 0;
  for (const h of headers) tr.append(node("th", h));
  el.createTHead().append(tr);
  const body = el.createTBody();
  for (const [t, ...values] of rows) {
    const r = body.insertRow();
    r.insertCell().textContent = date.format(t);
    for (const x of values) r.insertCell().textContent = fmt(x);
  }
  wrap.append(el);
  return wrap;
}
function chart(rows, start, end, index, gap, label) {
  const max = Math.max(1, ...rows.map((r) => Number(r[index]) || 0));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 600 104");
  svg.setAttribute("aria-hidden", true);
  let prev = -Infinity,
    d = "";
  for (const r of rows) {
    const v = r[index];
    if (!Number.isFinite(v)) {
      prev = -Infinity;
      continue;
    }
    d +=
      (r[0] - prev > gap ? "M" : "L") +
      (600 * (r[0] - start)) / (end - start) +
      " " +
      (98 - (91 * v) / max);
    if (r[0] - prev > gap) d += "l0.01 0";
    prev = r[0];
  }
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", d);
  path.setAttribute("stroke", "var(--violet)");
  path.setAttribute("stroke-width", 3);
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("fill", "none");
  svg.append(path);
  const title = node(
    "strong",
    label +
      " · " +
      (d
        ? "peak " + fmt(Math.max(...rows.map((r) => Number(r[index]) || 0)))
        : "No exact readings"),
  );
  return [title, svg];
}
async function past(a, signal, hours) {
  const end = now(),
    start = end - hours * hour;
  const days = [];
  for (
    let t = Math.floor(start / (24 * hour)) * 24 * hour;
    t <= end;
    t += 24 * hour
  )
    days.push(new Date(t).toISOString().slice(0, 10));
  const files = await Promise.all(
    days.map(async (day) => {
      const f = await get("history/" + day + "/" + a.id, signal);
      check(f.day === day && f.area === a.id);
      return f;
    }),
  );
  function series(key, size, validate) {
    return files
      .flatMap((f) =>
        f[key].map((r) => {
          check(
            r.length === size &&
              Number.isInteger(r[0]) &&
              r[0] >= 0 &&
              r[0] < 86400 &&
              r.slice(1).every(validate),
          );
          return [Date.parse(f.day) + r[0] * 1000, ...r.slice(1)];
        }),
      )
      .filter((r) => r[0] >= start && r[0] <= end);
  }
  const counts = series("counts", 4, count),
    weather = series("weather", 3, finite);
  const details = node("details");
  details.append(
    node("summary", "View readings and weather"),
    table(["Time", "Area", "Province", "Outages"], counts),
    node("h3", "Modelled weather"),
    table(["Time", "°C", "Gust km/h"], weather),
  );
  const toggle = node("button", hours === 24 ? "Show 7 days" : "Show 24 hours");
  toggle.className = "link";
  toggle.onclick = () => detail("past", hours === 24 ? 168 : 24);
  return [
    toggle,
    node(
      "p",
      date.format(start) +
        " to " +
        date.format(end) +
        " · Gaps indicate missing or withheld readings.",
    ),
    ...chart(counts, start, end, 1, hour / 3, "Area customers"),
    ...chart(counts, start, end, 2, hour / 3, "Provincial customers"),
    details,
  ];
}
async function forecast(a, signal, retry) {
  if (!a.forecast_fetched_at) return [node("p", "Forecast unavailable")];
  const f = await get("forecast/" + a.id, signal);
  check(
    f.area === a.id &&
      f.catalog === data.catalog &&
      valid(f.start) &&
      valid(f.fetched_at),
  );
  const keys = ["temp_c", "gust_kmh", "rain_mm", "snow_cm"];
  check(
    keys.every(
      (k) =>
        Array.isArray(f[k]) &&
        f[k].length === 72 &&
        f[k].every((v) => finite(v) && (k === "temp_c" || v >= 0)),
    ),
  );
  if (f.fetched_at !== a.forecast_fetched_at) {
    if (!loading && retry) {
      await refresh(false);
      signal.throwIfAborted();
    }
    check(false);
  }
  check(
    Date.parse(f.start) ===
      (Math.floor(Date.parse(f.fetched_at) / hour) + 1) * hour,
  );
  const rows = f.temp_c
    .map((_, i) => [
      Date.parse(f.start) + i * hour,
      ...keys.map((k) => f[k][i]),
    ])
    .filter((r) => r[0] > now());
  return [
    timestamp("Forecast captured · ", f.fetched_at, 480),
    node(
      "p",
      rows.length +
        " hours remaining. Gusts, rain and snow cover the preceding hour.",
    ),
    table(["Time", "°C", "Gust km/h", "Rain mm", "Snow cm"], rows),
  ];
}
async function detail(view, hours = 24, retry = true) {
  request?.abort();
  request = new AbortController();
  const { signal } = request,
    a = selected,
    box = $("detail");
  box.replaceChildren(node("p", "Loading…"));
  try {
    if (view === "now") {
      const stats = node("div"),
        left = node("div"),
        right = node("div"),
        w = a.current;
      stats.className = "stats";
      left.append(
        "Customers affected",
        node("strong", fmt(a.customers)),
        timestamp("", data.generated_at, 30),
      );
      right.append(
        "Modelled weather",
        node("strong", w ? fmt(w.temp_c) + " °C" : "Unavailable"),
      );
      if (w)
        right.append(
          node("p", "Gusts " + fmt(w.gust_kmh) + " km/h"),
          timestamp("", w.valid_at, 120),
        );
      stats.append(left, right);
      box.replaceChildren(stats);
    } else {
      const nodes = await (view === "past"
        ? past(a, signal, hours)
        : forecast(a, signal, retry));
      if (!signal.aborted) box.replaceChildren(...nodes);
    }
  } catch {
    if (!signal.aborted) {
      const retry = node("button", "Retry");
      retry.onclick = () => detail(view, hours);
      box.replaceChildren("Could not load these readings.", retry);
    }
  }
}
function route(focus = false, retry = true) {
  if (!data) return;
  const [id, tab] = location.hash.slice(1).split("/");
  place =
    data.areas.find((a) => a.id === (id || home)) ||
    data.areas.find((a) => a.id === "halifax") ||
    data.areas[0];
  selected = place;
  searchBox.hidden = $("matches").hidden = true;
  outlook();
  $("local").hidden = !id || tab === "overview";
  highlight();
  request?.abort();
  if ($("local").hidden) {
    if (focus) {
      $("change").focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
    return;
  }
  const view = ["forecast", "past"].includes(tab) ? tab : "now";
  $("area").textContent = selected.label;
  for (const b of $("views").children)
    b.setAttribute("aria-pressed", b.dataset.view === view);
  detail(view, 24, retry);
  if (focus) {
    $("area").focus({ preventScroll: true });
    $("local").scrollIntoView({ block: "start" });
  }
}
for (const b of $("views").children)
  b.onclick = () => showArea(selected, b.dataset.view);
$("close").onclick = () => {
  showArea(place, "overview");
};
addEventListener("hashchange", () => route(true));
async function refresh(retry = true) {
  if (loading) return;
  loading = true;
  try {
    const [next, estimate] = await Promise.all([
      get("current"),
      get("outlook").catch(() => null),
    ]);
    if (
      estimate?.threshold === 100 &&
      estimate.communities &&
      Array.isArray(estimate.windows) &&
      estimate.windows.every(
        (w) =>
          valid(w.start) &&
          w.received &&
          w.weather &&
          w.probabilities &&
          Object.values(w.probabilities).every(
            (p) => Number.isFinite(p) && p >= 0 && p <= 1,
          ) &&
          Object.values(w.weather).every(
            (v) =>
              Array.isArray(v) && finite(v[0]) && finite(v[1]) && valid(v[2]),
          ),
      )
    )
      risk = estimate;
    check(
      count(next.customers) &&
        count(next.outages) &&
        typeof next.catalog === "string" &&
        (next.generated_at === null || valid(next.generated_at)) &&
        (!next.demo_at || valid(next.demo_at)) &&
        Array.isArray(next.areas) &&
        next.areas.length &&
        new Set(next.areas.map((a) => a.id)).size === next.areas.length &&
        (!data ||
          next.catalog !== data.catalog ||
          data.areas.every((old) => next.areas.some((a) => a.id === old.id))) &&
        next.areas.every(
          (a) =>
            (!a.wind ||
              (Array.isArray(a.wind) &&
                a.wind.length === 192 &&
                a.wind.every((x) => finite(x) && x >= 0))) &&
            typeof a.id === "string" &&
            /^[a-z-]+$/.test(a.id) &&
            (a.forecast_fetched_at === null || valid(a.forecast_fetched_at)) &&
            (a.current === null ||
              (a.current.area === a.id && valid(a.current.fetched_at))) &&
            typeof a.label === "string" &&
            count(a.customers) &&
            a.point.length === 2 &&
            a.point.every(Number.isFinite) &&
            (!a.current ||
              (valid(a.current.valid_at) &&
                finite(a.current.temp_c) &&
                finite(a.current.gust_kmh))),
        ),
    );
    check(!data?.generated_at || next.generated_at >= data.generated_at);
    next.areas.sort(
      (a, b) =>
        (Number.isInteger(b.customers) ? b.customers : -1) -
        (Number.isInteger(a.customers) ? a.customers : -1),
    );
    data = next;
    $("notice").textContent = data.demo_at
      ? "Local test · Simulated readings"
      : "";
    $("content").hidden = false;
    $("retry").hidden = true;
    last = Date.now();
    times();
    browse();
    map();
    route(false, retry);
  } catch {
    $("notice").textContent = data
      ? (data.demo_at ? "Local test · " : "") +
        "Refresh failed. Showing saved readings."
      : "Unable to load outage data.";
    $("retry").hidden = false;
  } finally {
    loading = false;
  }
}
$("retry").onclick = $("refresh").onclick = refresh;
function tick() {
  if (data) {
    times();
    $("capture").textContent =
      "Striped days are less certain. Updated " +
      age(place.forecast_fetched_at, 480);
    if (!renderedHour || renderedHour !== Math.floor(now() / hour)) outlook();
  }
  if (!document.hidden && Date.now() - last >= 300000) refresh();
}
setInterval(tick, 60000);
document.addEventListener("visibilitychange", tick);
refresh();
