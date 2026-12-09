// Joulney web app: the Python engine runs in the browser (Pyodide); every data source is fetched directly
// from the user's browser, so there is no backend and nothing about the trip leaves the device except the
// requests to the public data services themselves.

const PYODIDE_VERSION = "314.0.8";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const STORAGE_KEY = "joulney.form.v1";
const CACHE_NAME = "joulney-data-v1";

const T = {
  pl: {
    tagline: "Kalkulator podróży: auto elektryczne vs spalinowe",
    trip: "Podróż", origin: "Skąd", originPh: "np. Poznań, ul. Główna 1", destination: "Dokąd",
    destinationPh: "np. hotel, adres, miasto", depart: "Wyjazd", returnDepart: "Powrót (opcjonalnie)",
    routes: "Warianty trasy", fastest: "Najszybsza", noTolls: "Bez płatnych odcinków", maxSpeed: "Maks. prędkość (km/h)",
    currency: "Waluta", vehicles: "Pojazdy", addVehicle: "+ Dodaj pojazd", stay: "Nocleg u celu",
    parking: "Parking", outdoor: "Pod chmurką", garage: "Garaż podziemny", sentry: "Tryb Wartownika (Sentry) w nocy",
    hasCharger: "Przy celu jest ładowarka AC (słupek / hotel)", chargerName: "Nazwa", chargerNamePh: "np. słupek przy hotelu",
    power: "Moc (kW)", pricePerKwh: "Cena za kWh", chargerCurrency: "Waluta ładowarki",
    idleHint: "Opłata postojowa (blokowanie gniazda) – jeśli ładowarka ją nalicza:",
    idleTrigger: "Liczona od", sessionStart: "startu sesji", chargeComplete: "końca ładowania",
    idleGrace: "Darmowe minuty", idlePrice: "Opłata za minutę", idleFree: "Godziny bez opłaty",
    plan: "Policz podróż", planning: "Liczę…", share: "Udostępnij link", shared: "Link skopiowany",
    privacy: "Wszystko liczy się w Twojej przeglądarce. Dane pobieramy z publicznych serwisów (OpenStreetMap, Valhalla, Open-Meteo, NBP, PSE, biuletyn paliwowy UE).",
    emptyTitle: "Które auto się bardziej opłaca na tej trasie?",
    emptyText: "Wpisz trasę i pojazdy. Joulney porówna koszty, czas, postoje na ładowanie i pułapki opłat.",
    f1: "Koszt całkowity: prąd/paliwo w domu, w trasie i u celu + opłaty drogowe",
    f2: "Pogoda i mróz: zużycie, ładowanie zimnej baterii, ubytek w nocy z Sentry i bez",
    f3: "Gdzie i do ilu procent ładować, żeby nie przepłacać",
    f4: "Wykrywanie opłat postojowych i najlepsze godziny podłączenia",
    comparison: "Porównanie", mapHint: "Trasa i postoje dla wybranego wariantu – kliknij kartę pojazdu poniżej.",
    copyText: "Kopiuj jako tekst", downloadJson: "Pobierz JSON", copied: "Skopiowano",
    footer: "Joulney – darmowy i open source.",
    name: "Nazwa", startLevel: "Start (%)", homePrice: "Prąd w domu za kWh", arrivalBuffer: "Bufor na przyjazd (%)",
    cheapPrice: "Tańsza strefa za kWh", cheapHours: "Godziny tańszej strefy", pse: "Cena dynamiczna (PSE RCE + opłaty)",
    fuelPrice: "Cena paliwa w domu za litr", fuelPricePh: "puste = średnia krajowa", consumptionScale: "Mnożnik zużycia",
    engineLoading: "Ładuję silnik…", engineReady: "Gotowe", engineError: "Błąd silnika",
    stages: { geocoding: "Szukam adresów", routing: "Wyznaczam trasy", countries: "Sprawdzam kraje na trasie",
      weather: "Pobieram pogodę, kursy i ceny paliw", chargers: "Szukam ładowarek przy trasie (OpenStreetMap bywa wolne – do minuty)",
      simulation: "Symuluję jazdę, ładowanie i noc" },
    colVehicle: "Pojazd [trasa]", colCost: "Koszt", colTolls: "w tym drogi", colTime: "Czas", colStops: "Postoje",
    strategy: "Strategia", checklist: "Checklista", infeasible: "nie dojedzie",
    routeNames: { fastest: "najszybsza", no_tolls: "bez bramek" },
    needVehicle: "Dodaj co najmniej jeden pojazd.", needRoute: "Wybierz wariant trasy.",
    errorPrefix: "Nie udało się policzyć: ",
  },
  en: {
    tagline: "Trip calculator: electric vs combustion car",
    trip: "Trip", origin: "From", originPh: "e.g. Poznań, Main St 1", destination: "To",
    destinationPh: "e.g. hotel, address, city", depart: "Departure", returnDepart: "Return (optional)",
    routes: "Route variants", fastest: "Fastest", noTolls: "Avoid toll roads", maxSpeed: "Max speed (km/h)",
    currency: "Currency", vehicles: "Vehicles", addVehicle: "+ Add vehicle", stay: "Stay at destination",
    parking: "Parking", outdoor: "Outdoors", garage: "Underground garage", sentry: "Sentry Mode overnight",
    hasCharger: "There is an AC charger at the destination", chargerName: "Name", chargerNamePh: "e.g. post by the hotel",
    power: "Power (kW)", pricePerKwh: "Price per kWh", chargerCurrency: "Charger currency",
    idleHint: "Idle / blocking fee – if the charger bills one:",
    idleTrigger: "Billed from", sessionStart: "session start", chargeComplete: "charging complete",
    idleGrace: "Free minutes", idlePrice: "Fee per minute", idleFree: "Hours without fee",
    plan: "Plan the trip", planning: "Planning…", share: "Share link", shared: "Link copied",
    privacy: "Everything is computed in your browser. Data comes from public services (OpenStreetMap, Valhalla, Open-Meteo, NBP, PSE, EU Oil Bulletin).",
    emptyTitle: "Which car is the better deal for this trip?",
    emptyText: "Enter the trip and vehicles. Joulney compares cost, time, charging stops and fee traps.",
    f1: "Total cost: energy/fuel at home, en route and at the destination + tolls",
    f2: "Weather and frost: consumption, cold-battery charging, overnight drain with and without Sentry",
    f3: "Where and to what percentage to charge so you don't overpay",
    f4: "Idle-fee trap detection and the best plug-in times",
    comparison: "Comparison", mapHint: "Route and stops of the selected plan – click a vehicle card below.",
    copyText: "Copy as text", downloadJson: "Download JSON", copied: "Copied",
    footer: "Joulney – free and open source.",
    name: "Name", startLevel: "Start (%)", homePrice: "Home electricity per kWh", arrivalBuffer: "Arrival buffer (%)",
    cheapPrice: "Off-peak per kWh", cheapHours: "Off-peak hours", pse: "Dynamic price (PSE RCE + fees)",
    fuelPrice: "Home fuel price per litre", fuelPricePh: "empty = national average", consumptionScale: "Consumption multiplier",
    engineLoading: "Loading engine…", engineReady: "Ready", engineError: "Engine error",
    stages: { geocoding: "Finding addresses", routing: "Routing", countries: "Checking countries on the route",
      weather: "Fetching weather, exchange rates and fuel prices", chargers: "Finding chargers along the route (OpenStreetMap can take up to a minute)",
      simulation: "Simulating driving, charging and the night" },
    colVehicle: "Vehicle [route]", colCost: "Cost", colTolls: "incl. tolls", colTime: "Time", colStops: "Stops",
    strategy: "Strategy", checklist: "Checklist", infeasible: "can't make it",
    routeNames: { fastest: "fastest", no_tolls: "no tolls" },
    needVehicle: "Add at least one vehicle.", needRoute: "Pick a route variant.",
    errorPrefix: "Could not plan the trip: ",
  },
};

let lang = (localStorage.getItem("joulney.lang") || (navigator.language || "pl").slice(0, 2)) === "pl" ? "pl" : "en";
let presets = {};
let enginePromise = null;
const buildInfo = fetch("py/build.json", { cache: "no-cache" }).then((r) => r.json());
let lastResult = null;
let map = null;
let mapLayers = null;
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const t = (k) => T[lang][k] ?? k;

// ---------------------------------------------------------------- bridge for Python (joulney.web.BrowserHttp)
globalThis.joulneyFetch = async (method, url, body, contentType, timeoutMs = 45000) => {
  // Every request has a deadline (Overpass mirrors get longer) so a hung server can't stall the plan.
  const opts = { method, referrerPolicy: "strict-origin-when-cross-origin", signal: AbortSignal.timeout(timeoutMs) };
  if (body !== null && body !== undefined) {
    opts.body = body;
    opts.headers = { "Content-Type": contentType };
  }
  const res = await fetch(url, opts);
  return { status: res.status, bytes: new Uint8Array(await res.arrayBuffer()) };
};
globalThis.joulneyCache = {
  async get(key, ttlSeconds) {
    if (!("caches" in globalThis)) return null;
    const cache = await caches.open(CACHE_NAME);
    const hit = await cache.match(`./__data/${key}`);
    if (!hit) return null;
    if (Date.now() - Number(hit.headers.get("x-stored")) > ttlSeconds * 1000) return null;
    return new Uint8Array(await hit.arrayBuffer());
  },
  async put(key, bytes) {
    if (!("caches" in globalThis)) return;
    const cache = await caches.open(CACHE_NAME);
    await cache.put(`./__data/${key}`, new Response(bytes, { headers: { "x-stored": String(Date.now()) } }));
  },
};

// ---------------------------------------------------------------- engine
async function loadEngine() {
  const { loadPyodide } = await import(`${PYODIDE_URL}pyodide.mjs`);
  const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  await pyodide.loadPackage(["micropip", "tzdata"]);
  const build = await buildInfo;
  const micropip = pyodide.pyimport("micropip");
  // Fetch the wheel ourselves with revalidation, so a new deploy is never shadowed by a cached old wheel.
  const wheel = new Uint8Array(await (await fetch(`py/${build.wheel}`, { cache: "no-cache" })).arrayBuffer());
  pyodide.FS.writeFile(`/tmp/${build.wheel}`, wheel);
  await micropip.install.callKwargs(`emfs:/tmp/${build.wheel}`, { deps: false });
  const web = pyodide.pyimport("joulney.web");
  return { pyodide, web, build };
}

function setEngine(state) {
  const el = $("#engine");
  el.dataset.state = state;
  el.textContent = t({ loading: "engineLoading", ready: "engineReady", error: "engineError" }[state]);
  $("#planBtn").disabled = state !== "ready";
}

// ---------------------------------------------------------------- i18n
function applyLang() {
  document.documentElement.lang = lang;
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  setEngine($("#engine").dataset.state);
  if (lastResult) renderResult(lastResult);
}

// ---------------------------------------------------------------- vehicles UI
function presetOptions(select, value) {
  select.innerHTML = "";
  for (const [key, p] of Object.entries(presets)) {
    const o = document.createElement("option");
    o.value = key;
    o.textContent = `${p.name} · ${p.type === "ev" ? `${p.battery_kwh} kWh` : `${p.fuel.toUpperCase()} ${p.tank_l} l`}`;
    select.append(o);
  }
  select.value = value in presets ? value : Object.keys(presets)[0];
}

function syncVehicleKind(card) {
  const p = presets[$(".preset", card).value];
  const ev = p?.type === "ev";
  card.dataset.kind = ev ? "ev" : "ice";
}

function addVehicle(v = {}) {
  const card = $("#vehicleTpl").content.firstElementChild.cloneNode(true);
  $$("[data-i18n]", card).forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]", card).forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  const sel = $(".preset", card);
  presetOptions(sel, v.preset || "tesla-model-y-lr");
  $(".v-name", card).value = v.name || "";
  $(".v-level", card).value = v.level ?? 100;
  $(".v-home", card).value = v.home ?? 1.1;
  $(".v-arrival", card).value = v.arrival ?? 15;
  $(".v-cheap", card).value = v.cheap ?? "";
  $(".v-cheap-hours", card).value = v.cheapHours ?? "";
  $(".v-pse", card).checked = Boolean(v.pse);
  $(".v-fuel", card).value = v.fuel ?? "";
  $(".v-scale", card).value = v.scale ?? 1;
  sel.addEventListener("change", () => { syncVehicleKind(card); save(); });
  $(".remove", card).addEventListener("click", () => { card.remove(); save(); });
  card.addEventListener("input", save);
  syncVehicleKind(card);
  $("#vehicles").append(card);
}

function readVehicles() {
  return $$("#vehicles .vehicle").map((c) => ({
    preset: $(".preset", c).value, name: $(".v-name", c).value.trim(), level: num($(".v-level", c).value),
    home: num($(".v-home", c).value), arrival: num($(".v-arrival", c).value), cheap: num($(".v-cheap", c).value),
    cheapHours: $(".v-cheap-hours", c).value.trim(), pse: $(".v-pse", c).checked, fuel: num($(".v-fuel", c).value),
    scale: num($(".v-scale", c).value),
  }));
}

const num = (s) => (s === "" || s === null || s === undefined || Number.isNaN(Number(s)) ? null : Number(s));

// ---------------------------------------------------------------- form state
function readForm() {
  const f = $("#form");
  const d = Object.fromEntries(new FormData(f).entries());
  d.route_fastest = f.route_fastest.checked;
  d.route_no_tolls = f.route_no_tolls.checked;
  d.sentry = f.sentry.checked;
  d.has_charger = f.has_charger.checked;
  d.vehicles = readVehicles();
  return d;
}

function writeForm(d) {
  const f = $("#form");
  for (const [k, v] of Object.entries(d)) {
    const el = f.elements[k];
    if (!el || k === "vehicles") continue;
    if (el.type === "checkbox") el.checked = Boolean(v);
    else el.value = v;
  }
  $("#chargerFields").hidden = !f.has_charger.checked;
  $("#vehicles").innerHTML = "";
  (d.vehicles?.length ? d.vehicles : defaultVehicles()).forEach(addVehicle);
}

function defaultVehicles() {
  return [{ preset: "tesla-model-y-lr", cheap: 0.65, cheapHours: "22:00-06:00" }, { preset: "generic-petrol" }];
}

function defaultForm() {
  const d = new Date();
  d.setDate(d.getDate() + 3);
  d.setHours(8, 0, 0, 0);
  const r = new Date(d);
  r.setDate(r.getDate() + 1);
  r.setHours(10, 0, 0, 0);
  return { origin: "", destination: "", depart: localIso(d), return_depart: localIso(r), route_fastest: true,
    route_no_tolls: true, max_speed: 130, currency: lang === "pl" ? "PLN" : "EUR", parking: "outdoor",
    sentry: false, has_charger: false, vehicles: defaultVehicles() };
}

function localIso(d) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(readForm())); }

function load() {
  const hash = new URLSearchParams(location.hash.slice(1)).get("trip");
  if (hash) {
    try { return JSON.parse(decodeURIComponent(escape(atob(hash)))); } catch { /* ignore broken link */ }
  }
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) || defaultForm(); } catch { return defaultForm(); }
}

// ---------------------------------------------------------------- config for the engine
function toConfig(d) {
  const routes = [d.route_fastest && "fastest", d.route_no_tolls && "no_tolls"].filter(Boolean);
  const cfg = {
    lang, currency: d.currency, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    trip: { origin: d.origin, destination: d.destination, depart: d.depart, routes,
      max_speed_kmh: Number(d.max_speed) || 130 },
    stay: { parking: d.parking, sentry: d.sentry },
    vehicles: d.vehicles.map((v) => {
      const p = presets[v.preset];
      const out = { preset: v.preset };
      if (v.name) out.name = v.name;
      if (v.scale && v.scale !== 1) out.consumption_scale = v.scale;
      if (p?.type === "ev") {
        out.start_soc_pct = v.level ?? 100;
        out.arrival_soc_pct = v.arrival ?? 15;
        if (v.pse) out.home_tariff = { source: "pse", adder: 0.45, vat: 0.23 };
        else if (v.cheap !== null && v.cheapHours) {
          out.home_tariff = { price_per_kwh: v.home ?? 1, currency: d.currency,
            windows: v.cheapHours.split(",").map((h) => ({ hours: h.trim(), price: v.cheap })) };
        } else out.home_tariff = { price_per_kwh: v.home ?? 1, currency: d.currency };
      } else {
        out.start_fuel_pct = v.level ?? 100;
        if (v.fuel !== null) out.home_fuel_price = v.fuel;
      }
      return out;
    }),
  };
  if (d.return_depart) cfg.trip.return_depart = d.return_depart;
  if (d.has_charger) {
    const ch = { name: d.ch_name || (lang === "pl" ? "Ładowarka u celu" : "Destination charger"), kind: "AC",
      power_kw: Number(d.ch_power) || 11, price_per_kwh: Number(d.ch_price) || 0, currency: (d.ch_currency || d.currency).toUpperCase() };
    if (d.idle_trigger && Number(d.idle_price) > 0) {
      ch.idle_fees = [{ trigger: d.idle_trigger, grace_minutes: Number(d.idle_grace) || 0,
        price_per_minute: Number(d.idle_price), free_windows: (d.idle_free || "").split(",").map((s) => s.trim()).filter(Boolean) }];
    }
    cfg.stay.chargers = [ch];
  }
  return cfg;
}

// ---------------------------------------------------------------- run
async function plan(ev) {
  ev.preventDefault();
  const d = readForm();
  save();
  const cfg = toConfig(d);
  $("#error").hidden = true;
  if (!cfg.vehicles.length) return showError(t("needVehicle"));
  if (!cfg.trip.routes.length) return showError(t("needRoute"));
  $("#empty").hidden = true;
  $("#output").hidden = true;
  const prog = $("#progress");
  prog.innerHTML = "";
  prog.hidden = false;
  const btn = $("#planBtn");
  btn.disabled = true;
  btn.textContent = t("planning");
  try {
    const { web } = await enginePromise;
    const onStage = (stage) => {
      if (prog.lastElementChild?.dataset.stage === stage) return;
      $$("li", prog).forEach((li) => li.classList.add("done"));
      const li = document.createElement("li");
      li.textContent = T[lang].stages[stage] || stage;
      li.dataset.stage = stage;
      prog.append(li);
    };
    const json = await web.plan_json(JSON.stringify(cfg), onStage, new URL("data/fuel.json", location.href).href);
    lastResult = JSON.parse(json);
    prog.hidden = true;
    renderResult(lastResult);
  } catch (err) {
    prog.hidden = true;
    const msg = String(err.message || err).split("\n").filter(Boolean);
    showError(t("errorPrefix") + (msg.at(-1) || err));
    console.error(err);
  } finally {
    btn.disabled = false;
    btn.textContent = t("plan");
  }
}

function showError(msg) {
  const el = $("#error");
  el.textContent = msg;
  el.hidden = false;
}

// ---------------------------------------------------------------- render
const money = (x, cur) => new Intl.NumberFormat(lang === "pl" ? "pl-PL" : "en-GB", { style: "currency", currency: cur }).format(x);
const dur = (m) => { m = Math.round(m); const h = Math.floor(m / 60); return h ? `${h} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`; };

function renderResult(r) {
  $("#output").hidden = false;
  $("#empty").hidden = true;
  $("#verdict").textContent = r.verdict;
  $("#routeVerdicts").innerHTML = r.route_verdicts.map((v) => `<li>${esc(v)}</li>`).join("");
  const rows = [...r.plans].map((p, i) => ({ p, i })).sort((a, b) => a.p.cost.total - b.p.cost.total);
  const cheapest = rows[0]?.p;
  $("#table").innerHTML = `<thead><tr><th>${t("colVehicle")}</th><th>${t("colCost")}</th><th>${t("colTolls")}</th>
    <th>${t("colTime")}</th><th>${t("colStops")}</th></tr></thead><tbody>${rows.map(({ p, i }) => `
    <tr data-plan="${i}" class="${p === cheapest ? "best" : ""} ${p.feasible ? "" : "bad"}">
      <td><span class="kind ${p.kind}">${p.kind === "ev" ? "⚡" : "⛽"}</span> ${esc(p.vehicle)}
        <small>${esc(t("routeNames")[p.route] || p.route)}</small>${p.feasible ? "" : ` <em>${t("infeasible")}</em>`}</td>
      <td class="num">${money(p.cost.total, r.currency)}</td><td class="num">${money(p.cost.tolls, r.currency)}</td>
      <td class="num">${dur(p.time_min.total)}</td><td class="num">${dur(p.time_min.stops)}</td></tr>`).join("")}</tbody>`;
  $$("#table tbody tr").forEach((tr) => tr.addEventListener("click", () => selectPlan(Number(tr.dataset.plan))));

  $("#plans").innerHTML = rows.map(({ p, i }) => `
    <details class="card plan" data-plan="${i}" ${p === cheapest ? "open" : ""}>
      <summary><span class="kind ${p.kind}">${p.kind === "ev" ? "⚡" : "⛽"}</span>
        <strong>${esc(p.vehicle)}</strong> <small>${esc(t("routeNames")[p.route] || p.route)}</small>
        <span class="sum">${money(p.cost.total, r.currency)} · ${dur(p.time_min.total)}</span></summary>
      <h3>${t("strategy")}</h3>
      <ul class="steps">${p.strategy.map((s) => `<li class="${s.trim().startsWith("↳") ? "sub" : ""} ${s.includes("⚠") ? "trap" : ""}">${esc(s.trim())}</li>`).join("")}</ul>
      <h3>${t("checklist")}</h3>
      ${Object.entries(p.checklist).map(([sec, items]) => `<h4>${esc(sec)}</h4><ul class="checks">${items.map((it) =>
        `<li><label><input type="checkbox"> ${esc(it)}</label></li>`).join("")}</ul>`).join("")}
    </details>`).join("");
  $$("#plans details").forEach((d) => d.addEventListener("toggle", () => { if (d.open) selectPlan(Number(d.dataset.plan), false); }));

  const w = $("#warnings");
  w.hidden = !r.warnings.length;
  w.innerHTML = r.warnings.map((x) => `<p>${esc(x)}</p>`).join("");
  $("#sources").textContent = Object.entries(r.sources).map(([k, v]) => `${k}: ${v}`).join(" · ");
  selectPlan(rows[0]?.i ?? 0, false);
}

function selectPlan(i, scroll = true) {
  const r = lastResult;
  const p = r.plans[i];
  $$("#table tbody tr").forEach((tr) => tr.classList.toggle("sel", Number(tr.dataset.plan) === i));
  drawMap(r, p);
  if (scroll) {
    const d = $(`#plans details[data-plan="${i}"]`);
    if (d) { d.open = true; d.scrollIntoView({ behavior: "smooth", block: "start" }); }
  }
}

function drawMap(r, p) {
  if (!globalThis.L) return;
  if (!map) {
    map = L.map("map", { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
  }
  if (mapLayers) mapLayers.remove();
  mapLayers = L.layerGroup().addTo(map);
  const route = r.routes[p.route];
  const color = p.kind === "ev" ? "#0b7a6e" : "#c26a00";
  const line = L.polyline(route.geometry, { color, weight: 5, opacity: 0.85 }).addTo(mapLayers);
  if (route.geometry_back) L.polyline(route.geometry_back, { color, weight: 3, opacity: 0.45, dashArray: "6 6" }).addTo(mapLayers);
  const g = route.geometry;
  L.circleMarker(g[0], { radius: 7, color: "#222", fillColor: "#fff", fillOpacity: 1 }).addTo(mapLayers);
  L.circleMarker(g[g.length - 1], { radius: 7, color: "#222", fillColor: color, fillOpacity: 1 }).addTo(mapLayers);
  for (const leg of [p.outbound, p.return].filter(Boolean)) {
    for (const s of leg.stops) {
      if (s.lat == null) continue;
      const label = s.kind === "charge"
        ? `${esc(s.name)}<br>${Math.round(s.level_in_pct)}% → ${Math.round(s.level_out_pct)}% · ${s.power_kw ?? ""} kW<br>${money(s.cost, r.currency)}`
        : `⛽ ${money(s.cost, r.currency)}`;
      L.marker([s.lat, s.lon], { title: s.name }).bindPopup(label).addTo(mapLayers);
    }
  }
  map.fitBounds(line.getBounds(), { padding: [24, 24] });
  setTimeout(() => map.invalidateSize(), 50);
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------------------------------------------------------------- misc actions
function share() {
  const data = btoa(unescape(encodeURIComponent(JSON.stringify(readForm()))));
  const url = `${location.origin}${location.pathname}#trip=${data}`;
  navigator.clipboard?.writeText(url);
  flash($("#shareBtn"), t("shared"));
}

function flash(btn, text) {
  const old = btn.textContent;
  btn.textContent = text;
  setTimeout(() => { btn.textContent = old; }, 1600);
}

// ---------------------------------------------------------------- boot
async function boot() {
  applyLang();
  setEngine("loading");
  enginePromise = loadEngine();
  enginePromise.catch(() => {});
  try {
    presets = (await buildInfo).presets;
    writeForm(load());
  } catch (err) {
    showError(String(err));
  }
  $$(".lang button").forEach((b) => b.addEventListener("click", () => {
    lang = b.dataset.lang;
    localStorage.setItem("joulney.lang", lang);
    applyLang();
    $$("#vehicles .vehicle [data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  }));
  $("#form").addEventListener("submit", plan);
  $("#form").addEventListener("input", save);
  $("#hasCharger").addEventListener("change", (e) => { $("#chargerFields").hidden = !e.target.checked; });
  $("#addVehicle").addEventListener("click", () => { addVehicle({ preset: "generic-diesel" }); save(); });
  $("#shareBtn").addEventListener("click", share);
  $("#copyText").addEventListener("click", (e) => { navigator.clipboard?.writeText(lastResult?.text || ""); flash(e.target, t("copied")); });
  $("#downloadJson").addEventListener("click", () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(lastResult, null, 2)], { type: "application/json" }));
    a.download = "joulney-plan.json";
    a.click();
  });
  try {
    await enginePromise;
    setEngine("ready");
  } catch (err) {
    console.error(err);
    setEngine("error");
    showError(String(err));
  }
  if ("serviceWorker" in navigator && location.protocol === "https:") {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }
}

boot();
