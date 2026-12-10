// Joulney web app: the Python engine runs in the browser (Pyodide); every data source is fetched directly
// from the user's browser, so there is no backend and nothing about the trip leaves the device except the
// requests to the public data services themselves.

const PYODIDE_VERSION = "314.0.8";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const STORAGE_KEY = "joulney.form.v1";
const CACHE_NAME = "joulney-data-v1";

const T = {
  pl: {
    tagline: "Kalkulator podróży: auto elektryczne czy spalinowe",
    skip: "Przejdź do wyników", resultsTitle: "Wyniki",
    trip: "Podróż", origin: "Skąd", originPh: "np. Poznań, ul. Główna 1…", destination: "Dokąd",
    destinationPh: "np. hotel, adres albo miasto…", depart: "Start podróży", returnDepart: "Start powrotu (opcjonalnie)",
    routes: "Warianty trasy", fastest: "Najszybsza", noTolls: "Bez płatnych odcinków", maxSpeed: "Maks. prędkość (km/h)",
    minKw: "Ładowarki w trasie od (kW)",
    prices: "Ceny w krajach na trasie", night: "Nocleg po drodze?", stayHotels: "Noclegi z ładowarką na miejscu", wind: "Wiatr na trasie",
    dest: "Ładowanie u celu", useCharger: "Użyj tej ładowarki", phev: "Hybryda plug-in", phevSoc: "Bateria na starcie (%)", phevCharging: "Gdzie ładujesz", phevChHome: "W domu przed wyjazdem", phevChDestAc: "AC na postoju z noclegiem (u celu, w hotelu)", phevChDestDc: "DC u celu (szybko przed wyjazdem)", phevChRouteDc: "DC w trasie, jeśli się opłaci", phevHint: "Joulney porówna też inne sposoby ładowania i jazdę bez ładowania.", kindPhev: "hybryda plug-in", export: "Nawigacja i udostępnianie", exportPlan: "Plan:", exShare: "Wyślij plan pasażerom", exGpx: "Pobierz GPX",
    exIcs: "Dodaj do kalendarza (.ics)", exShared: "Skopiowano – wklej w czacie", withNight: "z noclegiem",
    exportHint: "Postoje jako punkty pośrednie. Google Maps otworzy cały odcinek naraz; Apple Mapy i Waze nie przyjmują punktów pośrednich w linku, więc mają link do każdego kolejnego postoju. GPX wgrasz do OsmAnd, Organic Maps, Garmina albo nawigacji w aucie.",
    apple: "Apple Mapy", waze: "Waze", google: "Google Maps",
    nights: "Proponuj nocleg po drodze", nightsHint: "Gdy jeden dzień jazdy trwa ponad 9 h albo kończy się po 22:00. Joulney poszuka hotelu z ładowarką w połowie odcinka i przeliczy podróż z noclegiem obok zwykłego planu.",
    breaks: "Przerwy co 2 h jazdy (15 min)", breaksHint: "Tyle i tak zatrzymasz się na kawę czy toaletę. Postój na ładowanie lub tankowanie liczy się jako przerwa, więc porównanie czasu jest uczciwe.",
    minKwHint: "Wolniejsze planer wybierze tylko wtedy, gdy wyraźnie się opłaca. Wpisz 0, żeby traktować wszystkie tak samo.",
    addStop: "+ Dodaj przystanek po drodze", stop: "Przystanek", stopPlace: "Przystanek po drodze",
    stopPh: "np. Poznań, hotel…", stopDepart: "Start z przystanku", stopCharger: "Jest tam ładowarka AC (11 kW)",
    stopPrice: "Cena za kWh", removeStop: "Usuń przystanek", needStop: "Przystanek potrzebuje miejsca i godziny wyjazdu.",
    stopOrder: "Godziny wyjazdu muszą iść po kolei: start, kolejne przystanki, powrót.", stopCharger_name: "Ładowarka – {p}",
    outbound: "Tam", returnLeg: "Powrót", legStops: "postoje i przerwy {m}", legCost: "płacisz w trasie {c}", legSpeed: "tempomat maks. {v} km/h", legEco: "najtaniej przy {v} km/h (−{c}, +{m})",
    maxSpeedHint: "Tyle jedziesz autostradą i ekspresówką, jeśli przepisy pozwalają. Dla elektryka podpowiemy, czy przy danej temperaturze warto zwolnić.", noPay: "nic nie płacisz w trasie", noStops: "bez postojów",
    currency: "Waluta", vehicles: "Pojazdy", addVehicle: "Dodaj pojazd", stay: "Nocleg u celu",
    vehicle: "Pojazd", model: "Model", removeVehicle: "Usuń pojazd", namePh: "np. moja Tesla…",
    parking: "Parking", outdoor: "Pod chmurką", garage: "Garaż podziemny", sentry: "Tryb Wartownika (Sentry) w nocy",
    hasCharger: "Przy celu jest ładowarka AC (słupek albo hotel)", chargerName: "Nazwa", chargerNamePh: "np. słupek przy hotelu…",
    power: "Moc (kW)", pricePerKwh: "Cena za kWh", chargerCurrency: "Waluta ładowarki",
    idleHint: "Opłata postojowa za blokowanie gniazda, jeśli ładowarka ją nalicza:",
    idleTrigger: "Liczona od", idleNone: "brak opłaty", sessionStart: "startu sesji", chargeComplete: "końca ładowania",
    idleGrace: "Darmowe minuty", idlePrice: "Opłata za minutę", idleFree: "Godziny bez opłaty",
    plan: "Policz podróż", planning: "Liczę…", share: "Kopiuj link do tej podróży", shared: "Link skopiowany",
    privacy: "Wszystko liczy się w Twojej przeglądarce. Dane pobieramy z publicznych serwisów: OpenStreetMap, Valhalla, Open-Meteo, NBP, PSE i biuletynu paliwowego UE.",
    emptyTitle: "Które auto bardziej się opłaca na tej trasie?",
    emptyText: "Wpisz trasę i pojazdy, a Joulney porówna koszt, czas, postoje na ładowanie i pułapki opłat.",
    f1: "Koszt całkowity: prąd lub paliwo w domu, w trasie i u celu, do tego opłaty drogowe",
    f2: "Pogoda i mróz: zużycie, ładowanie zimnej baterii, ubytek w nocy z Sentry i bez",
    f3: "Gdzie i do ilu procent ładować, żeby nie przepłacać",
    f4: "Wykrywanie opłat postojowych i najlepsze godziny podłączenia",
    comparison: "Porównanie", mapHint: "Mapa pokazuje plan zaznaczony w tabeli. Wybierz inny wiersz, żeby zobaczyć jego trasę i postoje.",
    sources: "Źródła danych", copyText: "Kopiuj jako tekst", downloadJson: "Pobierz JSON", copied: "Skopiowano",
    footer: "Joulney jest darmowy i otwartoźródłowy.",
    name: "Nazwa", startLevel: "Start (%)", homePrice: "Zwykła cena za kWh", arrivalBuffer: "Zapas na przyjazd (%)",
    arrivalHint: "Z iloma procentami baterii najpóźniej dojedziesz do celu i do przystanków po drodze. Więcej = spokojniej, ale dłużej na ładowarkach. Do domu planer dowozi z co najmniej 10% – tam i tak naładujesz.",
    homeTariff: "Ładowanie w domu (Twoja taryfa za prąd)",
    cheapPrice: "Tańsza strefa za kWh", cheapHours: "Godziny tańszej strefy",
    tariffHint: "Dotyczy prądu w domu: z taryfą dwustrefową (np. G12) wpisz tańszą cenę i jej godziny, np. 22:00-06:00 albo 13:00-15:00, 22:00-06:00. Planer naładuje auto przed wyjazdem w tych godzinach i po powrocie doliczy dobicie baterii po tej cenie. Puste = cały czas zwykła cena. Ładujesz z fotowoltaiki? Wpisz w „Zwykła cena” to, ile realnie kosztuje Cię kWh z PV (np. utracona sprzedaż do sieci).",
    scaleHint: "Korekta, gdy Twoje auto zużywa więcej lub mniej niż typowy egzemplarz: 1,10 = o 10% więcej (duże felgi, box dachowy, przyczepka, ciężki bagaż), 0,95 = o 5% mniej. Nie wiesz – zostaw 1,00.", pse: "Cena dynamiczna (PSE RCE + opłaty)",
    onlySc: "Ładuj w trasie tylko na Superchargerach",
    garageStart: "Wyjeżdżam z garażu (cieplejsza bateria i kabina na starcie)",
    fuelType: "Paliwo", fuel_pb95: "Benzyna Pb95", fuel_pb98: "Benzyna Pb98", fuel_diesel: "Diesel (ON)", fuel_lpg: "LPG",
    tank: "Bak (l)", avgCons: "Średnie spalanie w trasie (l/100 km)",
    avgConsHint: "Tyle, ile auto pali w trasie przy ok. 110 km/h. Szybsza jazda, mróz i deszcz podniosą je w obliczeniach.",
    iceName_pb95: "Auto benzynowe", iceName_pb98: "Auto benzynowe (Pb98)", iceName_diesel: "Auto z dieslem", iceName_lpg: "Auto na LPG",
    fuelPrice: "Cena paliwa w domu za litr", fuelPricePh: "puste = średnia krajowa", consumptionScale: "Korekta zużycia (mnożnik)",
    engineLoading: "Ładuję silnik…", engineReady: "Gotowe", engineError: "Silnik się nie załadował",
    stages: { engine: "Ładuję silnik obliczeń (za pierwszym razem ok. 10 MB)…", geocoding: "Szukam adresów…",
      routing: "Wyznaczam trasy…", countries: "Sprawdzam kraje na trasie…",
      weather: "Pobieram pogodę, kursy walut i ceny paliw…",
      chargers: "Szukam ładowarek przy trasie – OpenStreetMap bywa wolne, to może potrwać do 2 minut…",
      simulation: "Symuluję jazdę, ładowanie i noc…", night: "Szukam noclegu z ładowarką po drodze…", stay_hotels: "Szukam hoteli z ładowarką na miejscu…", dest_chargers: "Liczę ładowanie przy celu…" },
    colVehicle: "Pojazd i trasa", colCost: "Koszt", colTolls: "W tym drogi", colTime: "Czas", colStops: "Postoje i przerwy",
    planB: "Plan B", stress: "Czy na pewno dojadę?", subs: "Abonament na ten wyjazd?", alts: "Inne sposoby ładowania", altsHidden: "Schowane, bo zaznaczone jest „Ładuj w trasie tylko na Superchargerach”. Odznacz, żeby porównać inne sieci i warianty.",
    altsHint: "Kliknij wiersz, żeby zobaczyć jego postoje na mapie.",
    colAlt: "Wariant", colAltStops: "Postoje", altNoStops: "bez ładowania w trasie",
    strategy: "Strategia", checklist: "Checklista", infeasible: "nie dojedzie", best: "najtańszy",
    kindEv: "elektryczny", kindIce: "spalinowy",
    routeNames: { fastest: "najszybsza", no_tolls: "bez bramek" },
    needOrigin: "Wpisz, skąd wyjeżdżasz.", needDestination: "Wpisz, dokąd jedziesz.", needDepart: "Podaj datę i godzinę wyjazdu.",
    needVehicle: "Dodaj co najmniej jeden pojazd, żeby było co porównać.", needRoute: "Zaznacz co najmniej jeden wariant trasy.",
    errorPrefix: "Nie udało się policzyć podróży.",
    errorHint: "Sprawdź adresy i spróbuj ponownie za chwilę – publiczne serwery z danymi bywają przeciążone.",
    errorEngine: "Silnik obliczeń się nie załadował. Odśwież stronę; jeśli to nie pomoże, sprawdź połączenie z internetem.",
  },
  en: {
    tagline: "Trip calculator: electric or combustion car",
    skip: "Skip to results", resultsTitle: "Results",
    trip: "Trip", origin: "From", originPh: "e.g. Poznań, Main St 1…", destination: "To",
    destinationPh: "e.g. a hotel, an address or a city…", depart: "Trip start", returnDepart: "Return start (optional)",
    routes: "Route variants", fastest: "Fastest", noTolls: "Avoid toll roads", maxSpeed: "Max speed (km/h)",
    minKw: "En-route chargers from (kW)",
    prices: "Prices in the countries on the way", night: "A night on the way?", stayHotels: "Hotels with a charger where you stay", wind: "Wind on the way",
    dest: "Charging at the destination", useCharger: "Use this charger", phev: "Plug-in hybrid", phevSoc: "Battery at the start (%)", phevCharging: "Where you charge", phevChHome: "At home before leaving", phevChDestAc: "AC during a stay (destination, hotel)", phevChDestDc: "DC at the destination (quick, before leaving)", phevChRouteDc: "DC on the way, if it pays", phevHint: "Joulney also compares other ways to charge, and not charging at all.", kindPhev: "plug-in hybrid", export: "Navigation and sharing", exportPlan: "Plan:", exShare: "Send the plan to passengers", exGpx: "Download GPX",
    exIcs: "Add to calendar (.ics)", exShared: "Copied – paste it into a chat", withNight: "with a night",
    exportHint: "Stops as waypoints. Google Maps opens a whole leg at once; Apple Maps and Waze take no waypoints in a link, so they get a link to each next stop. Load the GPX into OsmAnd, Organic Maps, a Garmin or the car's navigation.",
    apple: "Apple Maps", waze: "Waze", google: "Google Maps",
    nights: "Suggest a night on the way", nightsHint: "When a day's driving takes over 9 h or ends after 22:00. Joulney looks for a hotel with a charger halfway and plans the trip with the night next to the usual plan.",
    breaks: "A break every 2 h of driving (15 min)", breaksHint: "You would stop for coffee or the toilet anyway. A charging or fuel stop counts as a break, so the time comparison is fair.",
    minKwHint: "Slower ones are used only when they clearly pay off. Enter 0 to treat all chargers alike.",
    addStop: "+ Add a stop on the way", stop: "Stop", stopPlace: "Stop on the way",
    stopPh: "e.g. Poznań, hotel…", stopDepart: "Leave the stop", stopCharger: "There is an AC charger (11 kW)",
    stopPrice: "Price per kWh", removeStop: "Remove stop", needStop: "A stop needs a place and a departure time.",
    stopOrder: "Departure times must be in order: start, each stop, return.", stopCharger_name: "Charger – {p}",
    outbound: "Outbound", returnLeg: "Return", legStops: "stops and breaks {m}", legCost: "paid en route {c}", legSpeed: "cruise at most {v} km/h", legEco: "cheapest at {v} km/h (−{c}, +{m})",
    maxSpeedHint: "Your cruising speed on motorways and expressways where the law allows. For an EV we suggest whether slowing down pays off at the day's temperature.", noPay: "nothing to pay en route", noStops: "no stops",
    currency: "Currency", vehicles: "Vehicles", addVehicle: "Add vehicle", stay: "Stay at destination",
    vehicle: "Vehicle", model: "Model", removeVehicle: "Remove vehicle", namePh: "e.g. my Tesla…",
    parking: "Parking", outdoor: "Outdoors", garage: "Underground garage", sentry: "Sentry Mode overnight",
    hasCharger: "There is an AC charger at the destination", chargerName: "Name", chargerNamePh: "e.g. the post by the hotel…",
    power: "Power (kW)", pricePerKwh: "Price per kWh", chargerCurrency: "Charger currency",
    idleHint: "Idle fee for blocking the charger, if it bills one:",
    idleTrigger: "Billed from", idleNone: "no fee", sessionStart: "session start", chargeComplete: "charging complete",
    idleGrace: "Free minutes", idlePrice: "Fee per minute", idleFree: "Hours without fee",
    plan: "Plan the trip", planning: "Planning…", share: "Copy link to this trip", shared: "Link copied",
    privacy: "Everything is computed in your browser. Data comes from public services: OpenStreetMap, Valhalla, Open-Meteo, NBP, PSE and the EU Oil Bulletin.",
    emptyTitle: "Which car is the better deal for this trip?",
    emptyText: "Enter the trip and your vehicles, and Joulney compares cost, time, charging stops and fee traps.",
    f1: "Total cost: energy or fuel at home, en route and at the destination, plus tolls",
    f2: "Weather and frost: consumption, cold-battery charging, overnight drain with and without Sentry",
    f3: "Where and to what percentage to charge so you don't overpay",
    f4: "Idle-fee trap detection and the best plug-in times",
    comparison: "Comparison", mapHint: "The map shows the plan selected in the table. Pick another row to see its route and stops.",
    sources: "Data sources", copyText: "Copy as text", downloadJson: "Download JSON", copied: "Copied",
    footer: "Joulney is free and open source.",
    name: "Name", startLevel: "Start (%)", homePrice: "Standard price per kWh", arrivalBuffer: "Arrival buffer (%)",
    arrivalHint: "The lowest battery level you want when reaching the destination and stops on the way. Higher = calmer, but longer at chargers. Home is reached with at least 10% – you charge there anyway.",
    homeTariff: "Charging at home (your electricity tariff)",
    cheapPrice: "Off-peak price per kWh", cheapHours: "Off-peak hours",
    tariffHint: "This is your home electricity: with a two-rate tariff enter the off-peak price and its hours, e.g. 22:00-06:00 or 13:00-15:00, 22:00-06:00. The planner charges the car before you leave in those hours and prices the top-up after you return at that rate. Empty = standard price all day. Charging from solar? Put what a solar kWh really costs you (e.g. the export price you give up) as the standard price.",
    scaleHint: "A correction when your car uses more or less than a typical one: 1.10 = 10% more (big wheels, roof box, trailer, heavy luggage), 0.95 = 5% less. Not sure – leave 1.00.", pse: "Dynamic price (PSE RCE + fees)",
    onlySc: "Charge en route at Superchargers only",
    garageStart: "Leaving from a garage (warmer battery and cabin at the start)",
    fuelType: "Fuel", fuel_pb95: "Petrol 95", fuel_pb98: "Petrol 98", fuel_diesel: "Diesel", fuel_lpg: "LPG",
    tank: "Tank (l)", avgCons: "Average consumption on trips (l/100 km)",
    avgConsHint: "What the car burns on a trip at about 110 km/h. Faster driving, frost and rain add to it in the calculation.",
    iceName_pb95: "Petrol car", iceName_pb98: "Petrol car (98)", iceName_diesel: "Diesel car", iceName_lpg: "LPG car",
    fuelPrice: "Home fuel price per litre", fuelPricePh: "empty = national average", consumptionScale: "Consumption correction (multiplier)",
    engineLoading: "Loading engine…", engineReady: "Ready", engineError: "Engine failed to load",
    stages: { engine: "Loading the planning engine (about 10 MB the first time)…", geocoding: "Finding addresses…",
      routing: "Routing…", countries: "Checking countries on the route…",
      weather: "Fetching weather, exchange rates and fuel prices…",
      chargers: "Finding chargers along the route – OpenStreetMap can be slow, this may take up to 2 minutes…",
      simulation: "Simulating driving, charging and the night…", night: "Looking for a hotel with a charger on the way…", stay_hotels: "Looking for hotels with a charger where you stay…", dest_chargers: "Trying chargers near the destination…" },
    colVehicle: "Vehicle and route", colCost: "Cost", colTolls: "Incl. tolls", colTime: "Time", colStops: "Stops and breaks",
    planB: "Plan B", stress: "Will I make it?", subs: "A subscription for this trip?", alts: "Other ways to charge", altsHidden: "Hidden because “Charge en route at Superchargers only” is ticked. Untick it to compare other networks and options.",
    altsHint: "Click a row to see its stops on the map.",
    colAlt: "Option", colAltStops: "Stops", altNoStops: "no charging en route",
    strategy: "Strategy", checklist: "Checklist", infeasible: "can't make it", best: "cheapest",
    kindEv: "electric", kindIce: "combustion",
    routeNames: { fastest: "fastest", no_tolls: "no tolls" },
    needOrigin: "Enter where you start.", needDestination: "Enter where you're going.", needDepart: "Enter the departure date and time.",
    needVehicle: "Add at least one vehicle to compare.", needRoute: "Select at least one route variant.",
    errorPrefix: "The trip couldn't be planned.",
    errorHint: "Check the addresses and try again in a moment – the public data servers are sometimes overloaded.",
    errorEngine: "The planning engine didn't load. Reload the page; if that doesn't help, check your internet connection.",
  },
};

let lang = (localStorage.getItem("joulney.lang") || (navigator.language || "pl").slice(0, 2)) === "pl" ? "pl" : "en";
let presets = {};
let enginePromise = null;
const buildInfo = fetch("py/build.json", { cache: "no-cache" }).then((r) => r.json());
let lastResult = null;
let lastForm = null;  // the form the last plan was made from (for the plan link)
let lastExport = null;
let map = null;
let mapLayers = null;
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
// A key missing from the loaded translations (e.g. an older cached app.js with a newer page) shows nothing
// rather than its name; empty hints are hidden by CSS.
const t = (k) => T[lang][k] ?? T.pl[k] ?? T.en[k] ?? "";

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
}

// ---------------------------------------------------------------- i18n
function applyLang() {
  document.documentElement.lang = lang;
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  $$(".lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  setEngine($("#engine").dataset.state);
  if (lastResult) renderResult(lastResult);
}

// ---------------------------------------------------------------- vehicles UI
const FUEL_PRESET = { pb95: "generic-petrol", pb98: "generic-petrol", diesel: "generic-diesel", lpg: "generic-lpg" };

/** Linear interpolation in a speed → consumption table (as the engine does). */
function interpTable(table, x) {
  const ks = Object.keys(table).map(Number).sort((a, b) => a - b);
  if (x <= ks[0]) return table[ks[0]];
  for (let i = 1; i < ks.length; i++) {
    if (x <= ks[i]) return table[ks[i - 1]] + (table[ks[i]] - table[ks[i - 1]]) * (x - ks[i - 1]) / (ks[i] - ks[i - 1]);
  }
  return table[ks[ks.length - 1]];
}

function presetOptions(select, value) {
  select.innerHTML = "";
  for (const [key, p] of Object.entries(presets)) {
    const o = document.createElement("option");
    o.value = key;
    const size = `${p.battery_kwh} kWh`;
    o.textContent = p.type === "ice" ? t(`iceName_${p.fuel}`) : p.type === "phev" ? `${p.name} (PHEV, ${size})`
      : /\d\s*kWh/i.test(p.name) ? p.name : `${p.name}, ${size}`;
    select.append(o);
  }
  select.value = value in presets ? value : Object.keys(presets)[0];
}

function syncVehicleKind(card) {
  const p = presets[$(".preset", card).value];
  const ev = p?.type === "ev";
  const phev = p?.type === "phev";
  card.dataset.kind = ev ? "ev" : phev ? "phev" : "ice";
  $(".kind-icon use", card).setAttribute("href", ev || phev ? "#i-ev" : "#i-ice");
  $(".sc-only", card).hidden = p?.brand !== "tesla";
  $$(".dc-only", card).forEach((el) => { el.hidden = !(phev && p.dc_max_kw > 0); });
  if (!ev && p) {
    const fuel = $(".v-fueltype", card);
    if (!phev && FUEL_PRESET[fuel.value] !== $(".preset", card).value) fuel.value = p.fuel;
    $(".v-avg", card).placeholder = interpTable(p.consumption, 110).toFixed(1);
    $(".v-tank", card).placeholder = p.tank_l;
  }
}

function addVehicle(v = {}) {
  const card = $("#vehicleTpl").content.firstElementChild.cloneNode(true);
  $$("[data-i18n]", card).forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]", card).forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$("[data-i18n-label]", card).forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  const sel = $(".preset", card);
  presetOptions(sel, v.preset || "tesla-model-y-lr");
  $(".v-name", card).value = v.name || "";
  $(".v-level", card).value = v.level ?? 100;
  $(".v-home", card).value = v.home ?? 1.1;
  $(".v-arrival", card).value = v.arrival ?? 15;
  $(".v-cheap", card).value = v.cheap ?? "";
  $(".v-cheap-hours", card).value = v.cheapHours ?? "";
  $(".v-pse", card).checked = Boolean(v.pse);
  $(".v-sc", card).checked = Boolean(v.sc);
  $(".v-garage", card).checked = Boolean(v.garage);
  $(".v-fuel", card).value = v.fuel ?? "";
  $(".v-fueltype", card).value = v.fuelType || presets[sel.value]?.fuel || "pb95";
  $(".v-avg", card).value = v.avg ?? "";
  $(".v-tank", card).value = v.tank ?? "";
  $(".v-fueltype", card).addEventListener("change", (e) => {
    sel.value = FUEL_PRESET[e.target.value];
    syncVehicleKind(card);
    save();
  });
  $(".v-scale", card).value = v.scale ?? 1;
  $(".v-soc", card).value = v.soc ?? 100;
  $(".v-phome", card).value = v.phome ?? 1.1;
  if (v.charging) $$(".v-ch", card).forEach((c) => { c.checked = v.charging.includes(c.value); });
  sel.addEventListener("change", () => { syncVehicleKind(card); save(); });
  $(".remove", card).addEventListener("click", () => {
    const next = card.nextElementSibling || card.previousElementSibling;
    card.remove();
    save();
    ($(".preset", next || document) || $("#addVehicle")).focus();
  });
  card.addEventListener("input", save);
  syncVehicleKind(card);
  $("#vehicles").append(card);
}

function addStop(st = {}) {
  const card = $("#stopTpl").content.firstElementChild.cloneNode(true);
  $$("[data-i18n]", card).forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]", card).forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $$("[data-i18n-label]", card).forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
  $(".s-place", card).value = st.place || "";
  $(".s-depart", card).value = st.depart || nextStopDepart();
  $(".s-charger", card).checked = Boolean(st.charger);
  $(".s-price", card).value = st.price ?? "";
  const sync = () => { $(".s-price-wrap", card).hidden = !$(".s-charger", card).checked; };
  $(".s-charger", card).addEventListener("change", sync);
  $(".remove", card).addEventListener("click", () => { card.remove(); save(); $("#addStop").focus(); });
  card.addEventListener("input", save);
  sync();
  $("#stops").append(card);
  return card;
}

/** A day after the previous departure, at 10:00 – a sensible start for an overnight stop. */
function nextStopDepart() {
  const prev = $$("#stops .s-depart").map((el) => el.value).filter(Boolean).pop() || $("#form").depart.value;
  if (!prev) return "";
  const d = new Date(prev);
  d.setDate(d.getDate() + 1);
  d.setHours(10, 0, 0, 0);
  return localIso(d);
}

function readStops() {
  return $$("#stops .stop").map((c) => ({
    place: $(".s-place", c).value.trim(), depart: $(".s-depart", c).value, charger: $(".s-charger", c).checked,
    price: num($(".s-price", c).value),
  }));
}

function readVehicles() {
  return $$("#vehicles .vehicle").map((c) => ({
    preset: $(".preset", c).value, name: $(".v-name", c).value.trim(), level: num($(".v-level", c).value),
    home: num($(".v-home", c).value), arrival: num($(".v-arrival", c).value), cheap: num($(".v-cheap", c).value),
    cheapHours: $(".v-cheap-hours", c).value.trim(), pse: $(".v-pse", c).checked, sc: $(".v-sc", c).checked, garage: $(".v-garage", c).checked, fuel: num($(".v-fuel", c).value),
    fuelType: $(".v-fueltype", c).value, avg: num($(".v-avg", c).value), tank: num($(".v-tank", c).value),
    scale: num($(".v-scale", c).value),
    soc: num($(".v-soc", c).value), phome: num($(".v-phome", c).value),
    charging: $$(".v-ch", c).filter((x) => x.checked && !x.closest("[hidden]")).map((x) => x.value),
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
  d.breaks = f.breaks.checked;
  d.nights = f.nights.checked;
  d.has_charger = f.has_charger.checked;
  d.vehicles = readVehicles();
  d.stops = readStops();
  return d;
}

function writeForm(d) {
  const f = $("#form");
  for (const [k, v] of Object.entries(d)) {
    const el = f.elements[k];
    if (!el || k === "vehicles" || k === "stops") continue;
    if (el.type === "checkbox") el.checked = Boolean(v);
    else el.value = v;
  }
  $("#chargerFields").hidden = !f.has_charger.checked;
  $("#stops").innerHTML = "";
  (d.stops || []).forEach(addStop);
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
    route_no_tolls: true, max_speed: 130, min_kw: 100, currency: lang === "pl" ? "PLN" : "EUR", parking: "outdoor",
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
      max_speed_kmh: Number(d.max_speed) || 130,
      break_every_h: d.breaks === false ? 0 : 2,
      ...(d.nights === false ? { night_after_h: 0, night_if_arrive_after: "" } : {}),
      min_charger_kw: d.min_kw === "" || d.min_kw == null || Number.isNaN(Number(d.min_kw)) ? 100 : Number(d.min_kw) },
    stay: { parking: d.parking, sentry: d.sentry },
    vehicles: d.vehicles.map((v) => {
      const p = presets[v.preset];
      const out = { preset: v.preset };
      if (v.name) out.name = v.name;
      if (p?.type === "ev" && v.scale && v.scale !== 1) out.consumption_scale = v.scale;
      if (p?.type === "ev") {
        out.start_soc_pct = v.level ?? 100;
        out.arrival_soc_pct = v.arrival ?? 15;
        if (v.sc && p.brand === "tesla") out.charging_networks = ["tesla"];
        if (v.garage) out.start_in_garage = true;
        if (v.pse) out.home_tariff = { source: "pse", adder: 0.45, vat: 0.23 };
        else if (v.cheap !== null && v.cheapHours) {
          out.home_tariff = { price_per_kwh: v.home ?? 1, currency: d.currency,
            windows: v.cheapHours.split(",").map((h) => ({ hours: h.trim(), price: v.cheap })) };
        } else out.home_tariff = { price_per_kwh: v.home ?? 1, currency: d.currency };
      } else if (p?.type === "phev") {
        out.start_fuel_pct = v.level ?? 100;
        out.start_soc_pct = v.soc ?? 100;
        out.home_tariff = { price_per_kwh: v.phome ?? 1.1, currency: d.currency };
        out.charging = v.charging ?? ["home", "dest_ac"];
        if (v.avg) out.avg_consumption_l_100km = v.avg;
        if (v.tank) out.tank_l = v.tank;
        if (v.fuel !== null) out.home_fuel_price = v.fuel;
      } else {
        out.start_fuel_pct = v.level ?? 100;
        out.fuel = v.fuelType || p?.fuel || "pb95";
        if (!v.name) out.name = t(`iceName_${out.fuel}`);
        if (v.avg) out.avg_consumption_l_100km = v.avg;
        if (v.tank) out.tank_l = v.tank;
        if (v.fuel !== null) out.home_fuel_price = v.fuel;
      }
      return out;
    }),
  };
  if (d.return_depart) cfg.trip.return_depart = d.return_depart;
  const stops = (d.stops || []).filter((s) => s.place || s.charger);
  if (stops.length) {
    cfg.trip.stops = stops.map((s) => ({
      location: s.place, depart: s.depart,
      chargers: s.charger ? [{ name: t("stopCharger_name").replace("{p}", s.place), kind: "AC", power_kw: 11,
        price_per_kwh: s.price ?? 0, currency: d.currency }] : [],
    }));
  }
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

// "Booking 12–13.12: https://…" in the report's lines → a link labelled "Booking 12–13.12" (input already escaped)
function linkify(html) {
  return html.replace(/(^|· |\. )([^·:↳]+?): (https?:\/\/[^\s<]+)/g,
    (_, pre, label, url) => `${pre}<a href="${url}" target="_blank" rel="noopener">${label.trim()}</a>`);
}

// ---------------------------------------------------------------- run
async function plan(ev) {
  ev.preventDefault();
  if ($("#planBtn").getAttribute("aria-busy") === "true") return;  // already planning: keep its progress
  const d = readForm();
  save();
  const cfg = toConfig(d);
  $("#error").hidden = true;
  if (!validate(cfg)) return;
  $("#empty").hidden = true;
  $("#output").hidden = true;
  const prog = $("#progress");
  prog.innerHTML = "";
  prog.hidden = false;
  const btn = $("#planBtn");
  if (btn.getAttribute("aria-busy") === "true") return;
  btn.setAttribute("aria-busy", "true");
  btn.textContent = t("planning");
  if (matchMedia("(max-width: 900px)").matches) $("#results").scrollIntoView({ block: "start" });
  try {
    const onStage = (stage) => {
      if (prog.lastElementChild?.dataset.stage === stage) return;
      $$("li", prog).forEach((li) => li.classList.add("done"));
      const li = document.createElement("li");
      li.textContent = T[lang].stages[stage] || stage;
      li.dataset.stage = stage;
      prog.append(li);
    };
    if ($("#engine").dataset.state !== "ready") onStage("engine");
    const { web } = await enginePromise;
    const json = await web.plan_json(JSON.stringify(cfg), onStage, new URL("data/fuel.json", location.href).href,
      new URL("data/eipa.json", location.href).href);
    lastResult = JSON.parse(json);
    lastForm = d;
    prog.hidden = true;
    renderResult(lastResult);
    renderExportPicker(lastResult);
  } catch (err) {
    prog.hidden = true;
    const lines = String(err.message || err).split("\n").filter(Boolean);
    const detail = (lines.at(-1) || "").replace(/^[\w.]*(Error|Exception):\s*/, "");
    showError(t("errorPrefix"), detail, t("errorHint"));
    console.error(err);
  } finally {
    btn.removeAttribute("aria-busy");
    btn.textContent = t("plan");
  }
}

function setFieldError(input, msg) {
  input.setAttribute("aria-invalid", msg ? "true" : "false");
}

function validate(cfg) {
  const f = $("#form");
  const problems = [];
  for (const [el, key] of [[f.origin, "needOrigin"], [f.destination, "needDestination"], [f.depart, "needDepart"]]) {
    const bad = !el.value.trim();
    setFieldError(el, bad);
    if (bad) problems.push([el, t(key)]);
  }
  const stopCards = $$("#stops .stop");
  let prev = f.depart.value;
  for (const c of stopCards) {
    const placeEl = $(".s-place", c), depEl = $(".s-depart", c);
    const missing = !placeEl.value.trim() || !depEl.value;
    setFieldError(placeEl, !placeEl.value.trim());
    setFieldError(depEl, !depEl.value || (prev && depEl.value <= prev));
    if (missing) problems.push([placeEl.value.trim() ? depEl : placeEl, t("needStop")]);
    else if (prev && depEl.value <= prev) problems.push([depEl, t("stopOrder")]);
    prev = depEl.value || prev;
  }
  const badReturn = Boolean(f.return_depart.value && prev && f.return_depart.value <= prev && stopCards.length);
  setFieldError(f.return_depart, badReturn);
  if (badReturn) problems.push([f.return_depart, t("stopOrder")]);
  const routesErr = $("#routesError");
  routesErr.hidden = cfg.trip.routes.length > 0;
  routesErr.textContent = t("needRoute");
  if (!routesErr.hidden) problems.push([f.route_fastest, t("needRoute")]);
  const vehErr = $("#vehiclesError");
  vehErr.hidden = cfg.vehicles.length > 0;
  vehErr.textContent = t("needVehicle");
  if (!vehErr.hidden) problems.push([$("#addVehicle"), t("needVehicle")]);
  if (!problems.length) return true;
  showError(problems.map((p) => p[1]).join(" "));
  problems[0][0].focus();
  return false;
}

function showError(...parts) {
  const el = $("#error");
  el.replaceChildren(...parts.filter(Boolean).map((p) => Object.assign(document.createElement("p"), { textContent: p })));
  el.hidden = false;
}

// ---------------------------------------------------------------- render
const money = (x, cur) => new Intl.NumberFormat(lang === "pl" ? "pl-PL" : "en-GB", { style: "currency", currency: cur }).format(x);
const dur = (m) => { m = Math.round(m); const h = Math.floor(m / 60); return h ? `${h} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`; };

const icon = (kind) => `<svg aria-hidden="true"><use href="#i-${kind === "ice" ? "ice" : "ev"}"></use></svg>`;
const routeName = (p) => t("routeNames")[p.route] || p.route;
const kindText = (p) => `<span class="visually-hidden">(${t(p.kind === "ev" ? "kindEv" : p.kind === "phev" ? "kindPhev" : "kindIce")})</span>`;

function renderResult(r) {
  $("#output").hidden = false;
  $("#empty").hidden = true;
  $("#verdict").textContent = r.verdict;
  $("#routeVerdicts").innerHTML = [...r.route_verdicts, ...(r.break_even_lines || [])]
    .map((v) => `<li>${esc(v)}</li>`).join("");
  const rows = [...r.plans].map((p, i) => ({ p, i })).sort((a, b) => a.p.cost.total - b.p.cost.total);
  const cheapest = rows[0]?.p;
  $("#table").innerHTML = `<thead><tr><th scope="col">${t("colVehicle")}</th><th scope="col" class="num">${t("colCost")}</th>
    <th scope="col" class="num">${t("colTolls")}</th><th scope="col" class="num">${t("colTime")}</th>
    <th scope="col" class="num">${t("colStops")}</th></tr></thead><tbody>${rows.map(({ p, i }) => `
    <tr data-plan="${i}" class="${p.feasible ? "" : "bad"}">
      <th scope="row"><button type="button" class="rowlink ${p.kind}" data-plan="${i}">${icon(p.kind)}
        <span>${esc(p.vehicle)} ${kindText(p)}<span class="route-name">${esc(routeName(p))}</span></span></button>
        ${p === cheapest ? `<span class="best-tag">${t("best")}</span>` : ""}
        ${p.feasible ? "" : `<span class="bad-tag">${t("infeasible")}</span>`}</th>
      <td class="num">${money(p.cost.total, r.currency)}</td><td class="num">${money(p.cost.tolls, r.currency)}</td>
      <td class="num">${dur(p.time_min.total)}</td><td class="num">${dur(p.time_min.stops)}</td></tr>`).join("")}</tbody>`;
  $$("#table tbody tr").forEach((tr) => tr.addEventListener("click", () => selectPlan(Number(tr.dataset.plan))));
  $("#breaksNote").textContent = r.breaks_note || "";
  const nights = r.night_lines || [];
  $("#nightSection").hidden = !nights.length;
  $("#nightLines").innerHTML = nights.map((x) => `<li class="${x.trim().startsWith("↳") ? "sub" : ""}">${linkify(esc(x.trim()))}</li>`).join("");
  $("#nightNote").textContent = r.night_note || "";
  const dc = r.dest_charging;
  $("#destSection").hidden = !dc;
  if (dc) {
    const li = (x, cls = "") => `<li class="${cls}">${esc(x)}</li>`;
    $("#destLines").innerHTML = [
      ...dc.base_lines.map((x) => li(x)),
      ...dc.options.map((o, k) => `<li><strong>${esc(o.head)}</strong>${o.kind === "AC" && o.power_kw <= 50
        ? ` <button type="button" class="quiet use-charger" data-k="${k}">${esc(t("useCharger"))}</button>` : ""}</li>`
        + o.lines.map((x) => li("↳ " + x, "sub")).join("")),
      dc.best ? li("» " + dc.best) : "",
    ].join("");
    $("#destNote").textContent = dc.note || "";
    $$("#destLines .use-charger").forEach((b) => b.addEventListener("click", () => useDestCharger(dc.options[Number(b.dataset.k)])));
  }
  const wind = r.wind_lines || [];
  $("#windSection").hidden = !wind.length;
  $("#windLines").innerHTML = wind.map((x) => `<li>${esc(x)}</li>`).join("");
  $("#windNote").textContent = r.wind_note || "";
  const stayH = r.stay_hotel_lines || [];
  $("#stayHotelSection").hidden = !stayH.length;
  $("#stayHotelLines").innerHTML = stayH.map((x) => `<li class="${x.trim().startsWith("↳") ? "sub" : ""}">${linkify(esc(x.trim()))}</li>`).join("");
  $("#stayHotelNote").textContent = r.stay_hotel_note || "";
  const prices = r.country_price_lines || [];
  $("#pricesSection").hidden = !prices.length;
  $("#countryPrices").innerHTML = prices.map((x) => `<li>${esc(x)}</li>`).join("");
  $("#pricesNote").textContent = r.country_price_note || "";

  $("#plans").innerHTML = rows.map(({ p, i }) => `
    <details class="plan" data-plan="${i}" ${p === cheapest ? "open" : ""}>
      <summary><span class="${p.kind}">${icon(p.kind)}</span>
        <strong>${esc(p.vehicle)}</strong> ${kindText(p)}<span class="route-name">${esc(routeName(p))}</span>
        <span class="sum"><span>${money(p.cost.total, r.currency)}</span><span>${dur(p.time_min.total)}</span></span></summary>
      <div class="body">
        ${legSummary(p, r)}
        <h3>${t("strategy")}</h3>
        <ul class="steps">${p.strategy.map((s) => `<li class="${s.trim().startsWith("↳") ? "sub" : ""} ${s.includes("⚠") ? "trap" : ""}">${esc(s.trim())}</li>`).join("")}</ul>
        ${p.phev ? `<h3>${t("phev")}</h3><ul class="steps">${p.phev.lines.map((s) => `<li class="${s.trim().startsWith("↳") ? "sub" : ""}">${esc(s.trim())}</li>`).join("")}</ul>` : ""}
        ${altTable(p, i, r)}
        ${p.stress_lines?.length ? `<h3>${t("stress")}</h3><p class="hint">${esc(p.stress_lines[0])}</p>
          <ul class="steps stress-${esc(p.stress?.status || "ok")}">${p.stress_lines.slice(1).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
        ${p.subscription_lines?.length ? `<h3>${t("subs")}</h3><ul class="steps">${p.subscription_lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          <p class="hint">${esc(p.subscription_note || "")}</p>` : ""}
        ${Object.keys(p.checklist).length ? `<h3>${t("checklist")}</h3>` : ""}
        ${Object.entries(p.checklist).map(([sec, items]) => `<h4>${esc(sec.charAt(0) + sec.slice(1).toLowerCase())}</h4><ul class="checks">${items.map((it) =>
          `<li><label><input type="checkbox"> <span>${esc(it)}</span></label></li>`).join("")}</ul>`).join("")}
      </div>
    </details>`).join("");
  $$("#plans details").forEach((d) => d.addEventListener("toggle", () => { if (d.open) selectPlan(Number(d.dataset.plan), false); }));
  $$("#plans .alts tbody tr").forEach((tr) => tr.addEventListener("click", () => selectAlt(Number(tr.dataset.plan), Number(tr.dataset.alt))));

  const w = $("#warnings");
  w.hidden = !r.warnings.length;
  w.innerHTML = r.warnings.map((x) => `<p><svg aria-hidden="true"><use href="#i-warn"></use></svg><span>${esc(x)}</span></p>`).join("");
  $("#sources").innerHTML = Object.entries(r.sources).map(([k, v]) => `<li><span translate="no">${esc(k)}</span>: ${esc(v)}</li>`).join("");
  selectPlan(rows[0]?.i ?? 0, false);
}

function altTable(p, i, r) {
  if (p.alternatives_hidden) return `<h3>${t("alts")}</h3><p class="hint">${t("altsHidden")}</p>`;
  const alts = p.alternatives || [];
  if (alts.length < 2) return "";
  const base = alts[0];
  const delta = (x, f) => `${x >= 0 ? "+" : "−"}${f(Math.abs(x))}`;
  return `<h3>${t("alts")}</h3><p class="hint">${t("altsHint")}</p>
    <div class="table-wrap"><table class="alts"><thead><tr><th scope="col">${t("colAlt")}</th>
    <th scope="col" class="num">${t("colCost")}</th><th scope="col" class="num">${t("colTime")}</th>
    <th scope="col" class="num">${t("colAltStops")}</th></tr></thead><tbody>${alts.map((a, k) => `
    <tr data-plan="${i}" data-alt="${k}" class="${k ? "" : "sel"}">
      <th scope="row"><button type="button" class="rowlink" aria-pressed="${!k}">${esc(a.label)}</button>
        <span class="route-name">${a.stops.length ? a.stops.map((s) => `${esc(s.name)} ${s.level_in_pct}→${s.level_out_pct}%`).join(" · ") : t("altNoStops")}</span></th>
      <td class="num">${money(a.cost_total, r.currency)}${k ? `<span class="route-name">${delta(a.cost_total - base.cost_total, (x) => money(x, r.currency))}</span>` : ""}</td>
      <td class="num">${dur(a.time_min)}${k ? `<span class="route-name">${delta(a.time_min - base.time_min, dur)}</span>` : ""}</td>
      <td class="num">${a.stops.length}</td></tr>`).join("")}</tbody></table></div>`;
}

function selectAlt(i, k) {
  const p = lastResult.plans[i];
  $$(`#plans details[data-plan="${i}"] .alts tbody tr`).forEach((tr) => {
    const on = Number(tr.dataset.alt) === k;
    tr.classList.toggle("sel", on);
    $(".rowlink", tr)?.setAttribute("aria-pressed", String(on));
  });
  drawMap(lastResult, p, p.alternatives[k]);
  $("#map")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
}

function legSummary(p, r) {
  const all = p.legs || [p.outbound, p.return].filter(Boolean);
  if (all.length < 2) return "";
  const simple = all.length === 2 && p.return;
  const legs = all.map((l, i) => [simple ? t(i ? "returnLeg" : "outbound") : `${l.from} → ${l.to}`, l, p.speed_advice?.[i]]);
  const fmt = (s, vars) => s.replace(/\{(\w+)\}/g, (_, k) => vars[k]);
  const speed = (a) => (a && a.suggested_kmh < a.limit_kmh ? `<span>${fmt(t("legSpeed"), { v: a.suggested_kmh })}</span>` : "")
    + (a && a.economy_kmh && a.economy_kmh < a.suggested_kmh && a.economy_saving >= 1
      ? `<span>${fmt(t("legEco"), { v: a.economy_kmh, c: money(a.economy_saving, r.currency), m: dur(Math.max(0, a.economy_extra_min)) })}</span>` : "");
  return `<dl class="legs">${legs.map(([k, l, a]) => `<div><dt>${esc(k)}</dt><dd><strong>${dur(l.drive_min + l.stop_min + (l.break_min || 0))}</strong>
    <span>${l.stops.length || l.break_min ? fmt(t("legStops"), { m: dur(l.stop_min + (l.break_min || 0)) }) : t("noStops")}</span>
    <span>${l.stop_cost > 0.005 ? fmt(t("legCost"), { c: money(l.stop_cost, r.currency) }) : t("noPay")}</span>${speed(a)}</dd></div>`).join("")}</dl>`;
}

function selectPlan(i, scroll = true) {
  const r = lastResult;
  const p = r.plans[i];
  $$("#table tbody tr").forEach((tr) => {
    const on = Number(tr.dataset.plan) === i;
    tr.classList.toggle("sel", on);
    $(".rowlink", tr)?.setAttribute("aria-pressed", String(on));
  });
  $$(`#plans details[data-plan="${i}"] .alts tbody tr`).forEach((tr) => {
    const on = tr.dataset.alt === "0";
    tr.classList.toggle("sel", on);
    $(".rowlink", tr)?.setAttribute("aria-pressed", String(on));
  });
  drawMap(r, p);
  if (scroll) {
    const d = $(`#plans details[data-plan="${i}"]`);
    if (d) {
      d.open = true;
      const smooth = !matchMedia("(prefers-reduced-motion: reduce)").matches;
      d.scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "start" });
    }
  }
}

function drawMap(r, p, alt = null) {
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
  const color = p.kind === "ev" ? "#1f4fa3" : p.kind === "phev" ? "#2f7d5b" : "#c27300";
  const geoms = route.geometries || [route.geometry, route.geometry_back].filter(Boolean);
  const back = Boolean(p.return);
  const lines = geoms.map((g, i) => L.polyline(g, back && i === geoms.length - 1 && i > 0
    ? { color, weight: 3, opacity: 0.5, dashArray: "6 6" } : { color, weight: 5, opacity: 0.9 }).addTo(mapLayers));
  const line = L.featureGroup(lines);
  const g = geoms[0];
  L.circleMarker(g[0], { radius: 7, color: "#22262b", weight: 2, fillColor: "#ffffff", fillOpacity: 1 }).addTo(mapLayers);
  geoms.slice(0, back && geoms.length > 1 ? -1 : undefined).forEach((gg) =>
    L.circleMarker(gg[gg.length - 1], { radius: 7, color: "#22262b", weight: 2, fillColor: color, fillOpacity: 1 }).addTo(mapLayers));
  const legs = alt ? [{ stops: alt.stops.map((s) => ({ ...s, kind: "charge" })) }] : p.legs || [p.outbound, p.return].filter(Boolean);
  for (const leg of legs) {
    for (const s of leg.stops) {
      if (s.lat == null) continue;
      const label = s.kind === "charge"
        ? `<strong>${esc(s.name)}</strong><br>${Math.round(s.level_in_pct)}% → ${Math.round(s.level_out_pct)}%${s.power_kw ? `, ${s.power_kw} kW` : ""}<br>${money(s.cost, r.currency)}`
        : `${esc(s.name || t("kindIce"))}<br>${money(s.cost, r.currency)}`;
      L.marker([s.lat, s.lon], { title: s.name, alt: s.name }).bindPopup(label).addTo(mapLayers);
      const b = s.backup;
      if (b && b.lat != null) {
        L.circleMarker([b.lat, b.lon], { radius: 6, color: "#22262b", weight: 2, fillColor: "#9aa3ad", fillOpacity: 1 })
          .bindPopup(`<strong>${esc(t("planB"))}: ${esc(b.name)}</strong><br>${esc(s.name)} ✕ → ${Math.round(b.level_pct)}%, ${b.power_kw} kW<br>${money(b.unit_price, r.currency)}/kWh`)
          .bindTooltip(`${t("planB")}: ${esc(b.name)}`).addTo(mapLayers);
      }
    }
  }
  map.fitBounds(line.getBounds(), { padding: [24, 24] });
  setTimeout(() => map.invalidateSize(), 50);
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------------------------------------------------------------- misc actions
function tripUrl(form) {
  const data = btoa(unescape(encodeURIComponent(JSON.stringify(form))));
  return `${location.origin}${location.pathname}#trip=${data}`;
}

function share() {
  navigator.clipboard?.writeText(tripUrl(readForm()));
  flash($("#shareBtn"), t("shared"));
}

// A charger found near the destination → the form's destination charger, and plan again
function useDestCharger(o) {
  const f = $("#form");
  f.has_charger.checked = true;
  $("#chargerFields").hidden = false;
  f.ch_name.value = o.name;
  f.ch_power.value = Math.min(50, Math.round(o.power_kw * 10) / 10);
  f.ch_price.value = Math.round(o.price_per_kwh * 100) / 100;
  f.ch_currency.value = o.currency;
  save();
  f.requestSubmit();
}

// ---------------------------------------------------------------- export: navigation, GPX, calendar, sharing
function renderExportPicker(r) {
  const opts = [];
  r.plans.forEach((p, i) => {
    const name = r.plans.length > 1 && new Set(r.plans.map((x) => x.route)).size > 1 ? `${p.vehicle} [${p.route}]` : p.vehicle;
    opts.push({ v: `${i}:0`, label: name });
    const night = (r.nights || []).some((o) => o.variant === p.route && o.plans.some((np) => np.vehicle === p.vehicle));
    if (night) opts.push({ v: `${i}:1`, label: `${name} – ${t("withNight")}` });
  });
  $("#exportPlan").innerHTML = opts.map((o) => `<option value="${o.v}">${esc(o.label)}</option>`).join("");
  refreshExport();
}

async function refreshExport() {
  const [i, night] = $("#exportPlan").value.split(":").map(Number);
  const { web } = await enginePromise;
  lastExport = JSON.parse(web.export_json(i, !!night, lastForm ? tripUrl(lastForm) : null));
  const a = (url, label) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
  $("#exportLinks").innerHTML = (lastExport.links || []).map((l) => {
    const g = l.google.map((u, k) => a(u, l.google.length > 1 ? `${t("google")} ${k + 1}/${l.google.length}` : t("google"))).join(" · ");
    const hops = (key) => `${t(key)}: ${l[key].map((h) => a(h.url, h.to)).join(" → ")}`;
    return `<li><strong>${esc(l.from)} → ${esc(l.to)}</strong><br>${g}<br>${hops("apple")}<br>${hops("waze")}</li>`;
  }).join("");
}

function exportName(ext) {
  const label = $("#exportPlan").selectedOptions[0]?.textContent || "plan";
  return `joulney-${label.toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}.${ext}`;
}

function download(text, type, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

async function sharePlan(e) {
  const text = lastExport?.text || "";
  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    try { await navigator.share({ title: "Joulney", text }); return; } catch { /* cancelled: fall back to copying */ }
  }
  await navigator.clipboard?.writeText(text);
  flash(e.target, t("exShared"));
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
    $$("#vehicles .vehicle [data-i18n], #stops .stop [data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
    $$("#vehicles .preset").forEach((sel) => presetOptions(sel, sel.value));
  }));
  $("#form").addEventListener("submit", plan);
  $("#form").addEventListener("input", save);
  $("#hasCharger").addEventListener("change", (e) => { $("#chargerFields").hidden = !e.target.checked; });
  $("#addVehicle").addEventListener("click", () => { addVehicle({ preset: "generic-diesel" }); save(); });
  $("#addStop").addEventListener("click", () => { $(".s-place", addStop()).focus(); save(); });
  $("#shareBtn").addEventListener("click", share);
  $("#exportPlan").addEventListener("change", refreshExport);
  $("#exShare").addEventListener("click", sharePlan);
  $("#exGpx").addEventListener("click", () => download(lastExport?.gpx || "", "application/gpx+xml", exportName("gpx")));
  $("#exIcs").addEventListener("click", () => download(lastExport?.ics || "", "text/calendar", exportName("ics")));
  $("#exLink").addEventListener("click", (e) => { navigator.clipboard?.writeText(tripUrl(lastForm || readForm())); flash(e.target, t("shared")); });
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
    // opened from a shared link: plan it straight away, so a passenger sees the same plan
    if (new URLSearchParams(location.hash.slice(1)).get("trip")) $("#form").requestSubmit();
  } catch (err) {
    console.error(err);
    setEngine("error");
    showError(t("errorEngine"));
  }
  if ("serviceWorker" in navigator && location.protocol === "https:") {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }
}

boot();
